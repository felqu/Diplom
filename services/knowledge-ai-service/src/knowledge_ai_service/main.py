"""RPC-потребитель коротких запросов и восстановление пропущенных публикаций."""

import asyncio
import logging

import aio_pika
from knowledge_rpc import schemas
from knowledge_rpc.client import ReplyTimeout
from pydantic import ValidationError

from . import db, rpc, storage

log = logging.getLogger(__name__)


async def recover(client):
    """Исправить пропущенную публикацию между COMMIT и подтверждением брокера."""
    while True:
        await asyncio.sleep(60)
        try:
            for method, job_ids in (await asyncio.to_thread(db.stale_jobs)).items():
                if job_ids and await client.queue_empty(method):
                    for job_id in job_ids:
                        await client.call(method, job_id)
        except Exception as exc:  # noqa: BLE001 — пробуем снова при следующей сверке
            logging.getLogger(__name__).warning("Сверка очередей: %s", type(exc).__name__)


def register(cmd):
    client, bucket = storage.storage()
    size = client.stat_object(bucket, cmd.key).size
    if not 0 < size <= schemas.MAX_BYTES:
        raise ValueError("Недопустимый размер файла")
    return db.create_revision(cmd.revision_id, cmd.title, cmd.section, cmd.key, cmd.document_id)


def read_revision(revision_id):
    with db.sessions().begin() as session:
        return db.revision_status(session, revision_id)


async def submit(client, method, job_id, wait):
    try:
        return await client.call(method, job_id, wait)
    except ReplyTimeout:
        return None


async def dispatch(client, method, cmd):
    if method == "prepare_upload":
        await asyncio.to_thread(db.check_document, cmd.document_id)
        return schemas.UploadLink(url=await asyncio.to_thread(storage.upload_url, cmd.key))
    if method == "revision_status":
        result = await asyncio.to_thread(read_revision, cmd.revision_id)
        if not result:
            raise LookupError("revision")
        return schemas.RevisionStatus.model_validate(result)
    if method == "generation_status":
        result = await asyncio.to_thread(db.results, cmd.user_id, cmd.request_id)
        if not result:
            raise LookupError("generation")
        return schemas.Results.model_validate(result)
    if method == "create_revision":
        revision = await asyncio.to_thread(register, cmd)
        job_id = revision.pop("id")
        result = await submit(client, rpc.INDEX, job_id, cmd.wait)
        return schemas.RevisionAccepted(revision_id=job_id, result=result, **revision)
    if method == "create_generation":
        job_id = await asyncio.to_thread(
            db.create_request, cmd.request_id, cmd.user_id, cmd.request
        )
        result = await submit(client, rpc.GENERATE, job_id, cmd.wait)
        return schemas.GenerationAccepted(request_id=job_id, result=result)
    raise ValueError("Неизвестный метод")


async def handle(client, message):
    method = message.type
    if (
        method not in schemas.METHODS
        or message.headers.get("version") != 1
        or not message.correlation_id
        or not message.reply_to
        or message.reply_to in {schemas.CONTROL, rpc.DEAD, *rpc.QUEUES.values()}
    ):
        await message.reject(requeue=False)
        return
    async with message.process(requeue=not message.redelivered):
        try:
            cmd = schemas.METHODS[method][0].model_validate_json(message.body)
            response = await dispatch(client, method, cmd)
        except ValidationError:
            response = schemas.Failure(error="invalid")
        except LookupError:
            response = schemas.Failure(error="not_found")
        except ValueError:
            response = schemas.Failure(
                error="not_indexed" if method == "create_generation" else "invalid"
            )
        except (aio_pika.exceptions.AMQPException, TimeoutError):
            response = schemas.Failure(error="publish_unconfirmed")
        except Exception as exc:  # noqa: BLE001 — не передаём детали драйвера и ключи в RPC
            log.error("%s: %s", method, type(exc).__name__)
            response = schemas.Failure(error="unavailable")
        try:
            await client.channel.default_exchange.publish(
                aio_pika.Message(
                    response.model_dump_json(exclude_none=True).encode(),
                    correlation_id=message.correlation_id,
                    headers={"version": 1},
                    content_type="application/json",
                ),
                routing_key=message.reply_to,
                mandatory=True,
                timeout=5,
            )
        except aio_pika.exceptions.PublishError:
            log.info("Клиент завершил ожидание %s", message.correlation_id)


async def serve():
    async with rpc.transport() as (connection, client):
        # Отдельный канал для входящих команд, чтобы они не задерживали ответы воркеров.
        channel = await rpc.channel_for(connection)
        await channel.set_qos(prefetch_count=16)
        queue = await channel.declare_queue(
            schemas.CONTROL,
            durable=True,
            arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": rpc.DEAD},
        )

        async def consume(message):
            await handle(client, message)

        await queue.consume(consume)
        log.info("Слушаю %s", queue.name)
        await recover(client)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(serve())
