"""Один процесс обслуживает только одну очередь."""

import asyncio
import json
import logging
import os

import aio_pika
import httpx
from llm_client import LLMError
from sqlalchemy.exc import InterfaceError, OperationalError
from urllib3.exceptions import HTTPError as StorageError

from .. import rpc

log = logging.getLogger(__name__)
TRANSIENT = (LLMError, httpx.HTTPError, StorageError)


async def run_job(execute, job_id):
    for attempt in range(3):
        try:
            return await asyncio.to_thread(execute, job_id, last_attempt=attempt == 2)
        except (OperationalError, InterfaceError, *TRANSIENT):
            if attempt == 2:
                raise
            await asyncio.sleep(2**attempt)


async def handle(channel, method, execute, message):
    try:
        job_id = rpc.parse_job(message, method)
    except (ValueError, TypeError):
        await message.reject(requeue=False)
        return
    try:
        result = await run_job(execute, job_id)
        log.info("%s %s", method, result)
        reply = aio_pika.Message(
            json.dumps(result, default=str).encode(),
            content_type="application/json",
            headers={"version": 1},
            correlation_id=message.correlation_id,
        )
        try:
            await channel.default_exchange.publish(
                reply,
                routing_key=message.reply_to,
                mandatory=True,
                timeout=5,
            )
        except aio_pika.exceptions.PublishError:
            # Клиент уже отключился. Результат по-прежнему доступен по UUID.
            log.info("Очередь ответа для %s больше не существует", job_id)
    except (OperationalError, InterfaceError) as exc:
        log.error("БД недоступна %s: %s", job_id, type(exc).__name__)
        await message.reject(requeue=False)
        return
    except (aio_pika.exceptions.AMQPException, OSError) as exc:
        log.warning("Повтор %s %s: %s", method, job_id, type(exc).__name__)
        await asyncio.sleep(3)
        if not message.processed:
            await message.reject(requeue=not message.redelivered)
        return
    await message.ack()


async def serve(method, execute):
    async with await aio_pika.connect_robust(os.environ["AMQP_URL"]) as connection:
        channel = await rpc.channel_for(connection)
        await channel.set_qos(prefetch_count=1)
        queue = await rpc.declare(channel, method)
        async with queue.iterator() as messages:
            log.info("Слушаю %s", queue.name)
            async for message in messages:
                await handle(channel, method, execute, message)


def run(method, execute):
    logging.basicConfig(level=logging.INFO)
    asyncio.run(serve(method, execute))
