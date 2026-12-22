"""Сквозная проверка на отдельном Compose-стенде с предсказуемыми ответами моделей."""

import asyncio
import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import httpx
import psycopg
import pytest
from knowledge_rpc import client as control
from knowledge_rpc import schemas
from psycopg.types.json import Jsonb

from knowledge_ai_service import rpc

TEXT = "Срок возврата товара составляет 14 дней."
USER = str(uuid4())


class Stub(BaseHTTPRequestHandler):
    def respond(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        assert self.path == "/me"
        other = (
            self.headers.get("Authorization") == "Basic " + base64.b64encode(b"other:test").decode()
        )
        self.respond({"id": str(uuid4()) if other else USER})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":
            self.respond({"embeddings": [[1, 0, 0] for _ in body["input"]]})
            return
        assert self.path == "/v1/chat/completions"
        prompt = json.loads(body["messages"][-1]["content"])
        assert TEXT in prompt["materials"]
        draft = {
            "content": "Каков срок возврата?",
            "options": ["14 дней", "7 дней"],
            "answer_key": "14 дней",
            "evidence": TEXT,
        }
        self.respond({"choices": [{"message": {"content": json.dumps(draft)}}]})


def wait(client, job):
    assert job.status_code == 202, job.text
    for _ in range(80):
        response = client.get(job.json()["status_url"])
        response.raise_for_status()
        data = response.json()
        if data.get("status", data.get("index_status")) in {"indexed", "completed", "failed"}:
            return data
        time.sleep(0.25)
    pytest.fail("Воркер не завершил задачу")


@pytest.mark.skipif(os.getenv("KNOWLEDGE_RPC_TEST") != "1", reason="Нужен отдельный Compose-стенд")
def test_workers(monkeypatch):
    monkeypatch.setenv("AMQP_URL", "amqp://knowledge:knowledge_dev@127.0.0.1:52194/")
    with ThreadingHTTPServer(("127.0.0.1", 52197), Stub) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url="http://127.0.0.1:52196", auth=("test", "test")) as api:
                check_flow(api)
        finally:
            server.shutdown()
            thread.join()


def check_flow(api):
    revision = wait(
        api,
        api.post(
            "/documents", files={"file": ("guide.txt", TEXT.encode())}, data={"title": "Возврат"}
        ),
    )
    assert revision["index_status"] == "indexed" and revision["chunk_count"] == 1
    params = {"mode": "document", "revision_id": revision["revision_id"]}
    job = api.post("/generation-requests?wait=4", json={"parameters": params})
    assert job.json()["result"]["generated_count"] == 1
    assert api.get(job.json()["status_url"], auth=("other", "test")).status_code == 404
    result = wait(api, job)
    assert result["status"] == "completed" and result["generated_count"] == 1
    draft = result["drafts"][0]
    assert len(draft["chunk_ids"]) == 1 and draft["content"]["answer_key"] == "14 дней"

    async def replay():
        async with rpc.client() as client:
            assert await client.queue_empty(rpc.INDEX)
            return await asyncio.gather(
                client.call(rpc.INDEX, revision["revision_id"], wait=10),
                client.call(rpc.GENERATE, result["request_id"], wait=10),
            )

    index, generation = asyncio.run(replay())
    assert index == revision
    assert generation["request_id"] == result["request_id"] and generation["generated_count"] == 1
    assert wait(api, job) == result

    async def replay_creation():
        cmd = schemas.Generate(
            user_id=USER,
            request_id=uuid4(),
            wait=4,
            request={"input_text": TEXT, "parameters": {"mode": "text"}},
        )
        async with control.connect() as client:
            first, second = await asyncio.gather(
                client.request("create_generation", cmd), client.request("create_generation", cmd)
            )
            assert first.request_id == second.request_id == cmd.request_id
            assert first.result.generated_count == second.result.generated_count == 1
            other = cmd.model_copy(update={"user_id": uuid4()})
            assert (await client.request("create_generation", other)).error == "not_found"

    asyncio.run(replay_creation())
    upload = api.post(
        "/documents", files={"file": ("new.txt", TEXT.encode())}, data={"title": "Версии"}
    )
    assert upload.status_code == 202
    new = api.post(
        f"/documents/{upload.json()['document_id']}/revisions",
        files={"file": ("update.txt", TEXT.encode())},
    )
    assert new.json()["revision_no"] == 2
    assert wait(api, new)["index_status"] == "indexed"
    assert api.get(f"/revisions/{uuid4()}").status_code == 404
    for payload in [
        {"topic": "Возврат", "parameters": {"mode": "topic"}},
        {"input_text": TEXT, "parameters": {"mode": "text"}},
    ]:
        status = wait(api, api.post("/generation-requests", json=payload))
        assert status["status"] == "completed"
        assert bool(status["drafts"][0]["chunk_ids"]) == ("topic" in payload)
    partial = wait(
        api,
        api.post(
            "/generation-requests",
            json={"input_text": TEXT, "parameters": {"mode": "text", "count": 2}},
        ),
    )
    assert partial["status"] == "completed" and partial["generated_count"] == 1
    failed = wait(
        api, api.post("/documents", files={"file": ("empty.txt", b"  ")}, data={"title": "Empty"})
    )
    assert failed["index_status"] == "failed" and failed["chunk_count"] == 0

    # Имитируем потерю публикации после COMMIT. Сервис сверяет очередь раз в минуту.
    with psycopg.connect("postgresql://knowledge:knowledge_dev@127.0.0.1:52193/knowledge_ai") as db:
        job_id = db.execute(
            """INSERT INTO generation_requests(requested_by,input_text,parameters,created_at)
               VALUES (%s,%s,%s,now()-interval '2 minutes') RETURNING id""",
            (USER, TEXT, Jsonb({"mode": "text"})),
        ).fetchone()[0]
    for _ in range(75):
        status = api.get(f"/generation-requests/{job_id}").json()
        if status["status"] == "completed":
            assert status["generated_count"] == 1
            break
        time.sleep(1)
    else:
        pytest.fail("Задача без публикации не восстановлена")
