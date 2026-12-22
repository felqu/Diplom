from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from knowledge_rpc import schemas

from api_gateway.knowledge import current_user
from api_gateway.main import app


def test_invalid_api_requests(monkeypatch):
    client = TestClient(app)
    assert client.get(f"/revisions/{uuid4()}").status_code == 401
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: uuid4())
    for params in [
        {"mode": "document"},
        {"mode": "text"},
        {"mode": "topic", "count": 13},
        {"mode": "topic", "chunk_ids": [str(uuid4())]},
    ]:
        response = client.post("/generation-requests", json={"topic": "X", "parameters": params})
        assert response.status_code == 422


@pytest.mark.parametrize(
    ("error", "status"),
    [
        ("not_found", 404),
        ("not_indexed", 409),
        ("invalid", 422),
        ("unavailable", 503),
        ("publish_unconfirmed", 503),
        ("timeout", 504),
    ],
)
def test_knowledge_errors(monkeypatch, error, status):
    user_id = uuid4()
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: user_id)
    with TestClient(app) as api:
        rpc = AsyncMock()
        app.state.knowledge = rpc
        if error == "timeout":
            rpc.request.side_effect = TimeoutError
        else:
            rpc.request.return_value = schemas.Failure(error=error)
        result = api.post(
            "/generation-requests", json={"topic": "Тема", "parameters": {"mode": "topic"}}
        )
        assert result.status_code == status
        method, cmd = rpc.request.call_args.args
        assert method == "create_generation" and cmd.user_id == user_id
        if error in {"publish_unconfirmed", "timeout"}:
            assert result.json()["detail"]["request_id"] == str(cmd.request_id)
            assert result.json()["detail"]["status_url"] == f"/generation-requests/{cmd.request_id}"


def test_gateway_rejects_forged_author(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, current_user, uuid4)
    with TestClient(app) as api:
        rpc = AsyncMock()
        app.state.knowledge = rpc
        result = api.post(
            "/generation-requests",
            json={"user_id": str(uuid4()), "topic": "Тема", "parameters": {"mode": "topic"}},
        )
        assert result.status_code == 422
        rpc.request.assert_not_awaited()
