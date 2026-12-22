import asyncio
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from knowledge_rpc import schemas
from knowledge_rpc.client import ReplyTimeout

from knowledge_ai_service import main, rpc
from knowledge_ai_service.workers.generation import worker as generation
from knowledge_ai_service.workers.indexing import worker as indexing


def test_independent_workers():
    assert not hasattr(main, "app")
    assert indexing.execute is not generation.execute
    assert len({schemas.CONTROL, *rpc.QUEUES.values()}) == 3


def test_generation_keeps_id_on_reply_timeout(monkeypatch):
    cmd = schemas.Generate(
        user_id=uuid4(),
        request_id=uuid4(),
        request={"topic": "Правила", "parameters": {"mode": "topic"}},
        wait=1,
    )
    save = Mock(return_value=cmd.request_id)
    monkeypatch.setattr(main.db, "create_request", save)
    client = AsyncMock()
    client.call.side_effect = ReplyTimeout
    result = asyncio.run(main.dispatch(client, "create_generation", cmd))
    save.assert_called_once_with(cmd.request_id, cmd.user_id, cmd.request)
    client.call.assert_awaited_once_with(rpc.GENERATE, cmd.request_id, 1)
    assert result.request_id == cmd.request_id and result.result is None
