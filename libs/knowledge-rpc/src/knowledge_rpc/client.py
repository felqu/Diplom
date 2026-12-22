import asyncio
import json
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import aio_pika

from .schemas import CONTROL, METHODS, Failure


class ReplyTimeout(TimeoutError):
    """Брокер принял запрос, но результат пока не получен."""


class Client:
    def __init__(self, channel, callback):
        self.channel = channel
        self.callback = callback
        self.pending = {}

    @classmethod
    async def create(cls, channel):
        callback = await channel.declare_queue(exclusive=True, auto_delete=True)
        instance = cls(channel, callback)
        await callback.consume(instance.receive)
        return instance

    async def receive(self, message):
        async with message.process():
            future = self.pending.get(message.correlation_id)
            if future and not future.done():
                try:
                    future.set_result(json.loads(message.body))
                except ValueError as exc:
                    future.set_exception(exc)

    async def send(self, queue, method, body, *, wait, persistent=False):
        correlation = str(uuid4())
        if wait:
            self.pending[correlation] = asyncio.get_running_loop().create_future()
        try:
            await self.channel.default_exchange.publish(
                aio_pika.Message(
                    body,
                    delivery_mode=2 if persistent else 1,
                    expiration=None if persistent else wait,
                    type=method,
                    headers={"version": 1},
                    content_type="application/json",
                    reply_to=self.callback.name,
                    correlation_id=correlation,
                ),
                routing_key=queue,
                mandatory=True,
                timeout=5,
            )
            if wait:
                try:
                    return await asyncio.wait_for(self.pending[correlation], wait)
                except TimeoutError as exc:
                    raise ReplyTimeout(method) from exc
        finally:
            self.pending.pop(correlation, None)

    async def request(self, method, params):
        request_model, response_model = METHODS[method]
        body = request_model.model_validate(params).model_dump_json().encode()
        async with asyncio.timeout(18):
            response = await self.send(CONTROL, method, body, wait=12)
        if isinstance(response, dict) and "error" in response:
            return Failure.model_validate(response)
        return response_model.model_validate(response)


@asynccontextmanager
async def connect():
    async with await aio_pika.connect_robust(os.environ["AMQP_URL"], timeout=5) as connection:
        channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
        yield await Client.create(channel)
