"""Контракт двух методов RPC и клиент с одной очередью ответов на соединение."""

import argparse
import asyncio
import json
import os
from contextlib import asynccontextmanager
from uuid import UUID

import aio_pika
from knowledge_rpc.client import Client as Transport
from knowledge_rpc.schemas import CONTROL
from pydantic import BaseModel, ConfigDict

INDEX = "index_revision"
GENERATE = "generate_questions"
FIELDS = {INDEX: "revision_id", GENERATE: "request_id"}
QUEUES = {INDEX: "knowledge.index", GENERATE: "knowledge.generate"}
DEAD = "knowledge.dead"


async def channel_for(connection):
    channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
    await channel.declare_queue(DEAD, durable=True)
    return channel


async def declare(channel, method):
    return await channel.declare_queue(
        QUEUES[method],
        durable=True,
        arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": DEAD},
    )


class IndexJob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision_id: UUID


class GenerateJob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


def parse_job(message, method):
    if message.type != method or not message.correlation_id or not message.reply_to:
        raise ValueError("Некорректные свойства RPC")
    if message.reply_to in {*QUEUES.values(), DEAD, CONTROL}:
        raise ValueError("Недопустимая очередь ответов")
    if message.headers.get("version") != 1:
        raise ValueError("Неизвестная версия контракта")
    model = IndexJob if method == INDEX else GenerateJob
    return getattr(model.model_validate_json(message.body), FIELDS[method])


class Client(Transport):
    async def queue_empty(self, method):
        queue = await self.channel.declare_queue(QUEUES[method], passive=True, robust=False)
        return queue.declaration_result.message_count == 0

    async def call(self, method, job_id, wait=0):
        body = json.dumps({FIELDS[method]: str(job_id)}).encode()
        return await self.send(QUEUES[method], method, body, wait=wait, persistent=True)


@asynccontextmanager
async def transport():
    async with await aio_pika.connect_robust(os.environ["AMQP_URL"], timeout=5) as connection:
        channel = await channel_for(connection)
        for method in QUEUES:
            await declare(channel, method)
        yield connection, await Client.create(channel)


@asynccontextmanager
async def client():
    async with transport() as (_, instance):
        yield instance


async def main():
    parser = argparse.ArgumentParser(description="Выполнить задачу по UUID из knowledge_ai")
    parser.add_argument("method", choices=QUEUES)
    parser.add_argument("id", type=UUID)
    parser.add_argument("--timeout", type=float, default=1800)
    args = parser.parse_args()
    async with client() as rpc:
        result = await rpc.call(args.method, args.id, wait=args.timeout)
        print(json.dumps(result, ensure_ascii=False))
        if result.get("error") or "failed" in (result.get("status"), result.get("index_status")):
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
