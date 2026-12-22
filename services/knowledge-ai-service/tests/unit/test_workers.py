import asyncio
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from docx import Document
from knowledge_rpc.client import ReplyTimeout

from knowledge_ai_service import rag, rpc
from knowledge_ai_service.workers import runner as worker
from knowledge_ai_service.workers.generation import questions as generation
from knowledge_ai_service.workers.indexing import documents


def test_document_formats_and_chunks():
    assert documents.extract(b"\xef\xbb\xbfsample", ".txt") == "sample"
    file = BytesIO()
    doc = Document()
    doc.add_paragraph("Правила")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "14 дней"
    doc.save(file)
    assert documents.extract(file.getvalue(), ".docx") == "Правила\n14 дней"
    chunks = list(documents.chunks("a" * 25, size=12, overlap=2))
    assert chunks == ["a" * 12, "a" * 12, "a" * 5]
    with pytest.raises(ValueError):
        documents.extract(b"\n  ", ".txt")


@pytest.mark.parametrize("vectors", [[], [[0, 0]], [[1]], [[1, float("nan")]]])
def test_invalid_embeddings(monkeypatch, vectors):
    monkeypatch.setenv("EMBEDDING_DIMENSION", "2")
    response = Mock()
    response.json.return_value = {"embeddings": vectors}
    monkeypatch.setattr(rag.httpx, "post", Mock(return_value=response))
    with pytest.raises(ValueError):
        rag.embed(["текст"])


@pytest.mark.parametrize(
    ("kind", "options", "key", "ok"),
    [
        ("single", ["A", "B"], "B", True),
        ("single", ["A", "B"], "C", False),
        ("single", ["A", "a"], "A", False),
        ("multiple", ["A", "B", "C"], ["B", "C"], True),
        ("multiple", ["A", "B"], ["B", "B"], False),
        ("open", [], "Текст", True),
        ("open", ["A"], "A", False),
    ],
)
def test_keys(kind, options, key, ok):
    draft = generation.Draft(content="Вопрос", evidence="Текст", options=options, answer_key=key)
    if ok:
        draft.validate_key(kind)
    else:
        with pytest.raises(ValueError):
            draft.validate_key(kind)


def test_source_and_duplicate():
    client = Mock()
    client.generate.return_value = json.dumps(
        {"content": "Срок?", "options": ["7", "14"], "answer_key": "14", "evidence": "14 дней"}
    )
    req = generation.Request(topic="Правила", parameters={"mode": "topic"})
    sources = [{"id": uuid4(), "content": "Срок — 14 дней."}]
    assert generation.candidate(client, req, sources, [])[1] == sources[0]["id"]
    with pytest.raises(ValueError, match="Повтор"):
        generation.candidate(client, req, sources, ["СРОК?"])
    with pytest.raises(ValueError, match="Цитата"):
        generation.candidate(client, req, [{"content": "7 дней"}], [])


def test_reject_foreign_rpc():
    execute = Mock()
    message = SimpleNamespace(type=rpc.GENERATE, reject=AsyncMock())
    asyncio.run(worker.handle(None, rpc.INDEX, execute, message))
    message.reject.assert_awaited_once_with(requeue=False)
    execute.assert_not_called()


def test_reply_precedes_ack():
    events = []
    job = uuid4()
    execute = Mock(return_value={"revision_id": job})
    msg = SimpleNamespace(
        body=json.dumps({"revision_id": str(job)}).encode(),
        type=rpc.INDEX,
        reply_to="callback",
        correlation_id="abc",
        headers={"version": 1},
        ack=AsyncMock(side_effect=lambda: events.append("ack")),
    )

    async def publish(reply, routing_key, **kwargs):
        assert reply.correlation_id == msg.correlation_id
        assert routing_key == msg.reply_to
        assert json.loads(reply.body) == {"revision_id": str(job)}
        events.append("reply")

    channel = SimpleNamespace(default_exchange=SimpleNamespace(publish=publish))
    asyncio.run(worker.handle(channel, rpc.INDEX, execute, msg))
    assert events == ["reply", "ack"]


@pytest.mark.parametrize("method", [rpc.INDEX, rpc.GENERATE])
def test_rpc_timeout_releases_waiter(method):
    publish = AsyncMock()
    channel = SimpleNamespace(default_exchange=SimpleNamespace(publish=publish))
    client = rpc.Client(channel, SimpleNamespace(name="callback"))
    job_id = uuid4()
    with pytest.raises(ReplyTimeout):
        asyncio.run(client.call(method, job_id, wait=0.01))
    assert not client.pending
    message = publish.call_args.args[0]
    assert rpc.parse_job(message, method) == job_id
    assert publish.call_args.kwargs["routing_key"] == rpc.QUEUES[method]


def test_bounded_retry(monkeypatch):
    execute = Mock(side_effect=worker.LLMError("provider"))
    monkeypatch.setattr(worker.asyncio, "sleep", AsyncMock())
    with pytest.raises(worker.LLMError):
        asyncio.run(worker.run_job(execute, uuid4()))
    assert execute.call_count == 3
    assert execute.call_args.kwargs["last_attempt"]
