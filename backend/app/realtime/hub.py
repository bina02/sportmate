"""WebSocket connections of this process, fed from Redis Pub/Sub.

Each user has a Redis channel. A request that has something for a user publishes to
that channel; every API process subscribes to the channels of the users connected to
it and forwards what arrives. So it does not matter which process a user's socket is
on, and processes hold no shared state.
"""

import asyncio
import contextlib
import json
import logging
from collections import defaultdict
from collections.abc import Collection
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

# A channel the listener is always subscribed to, so it has a connection to read from
# before the first user connects.
_IDLE_CHANNEL = "events:idle"


def user_channel(user_id: int) -> str:
    return f"events:user:{user_id}"


class RedisEventPublisher:
    """`EventPublisher` that hands events to whichever processes hold the sockets."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def publish(self, user_ids: Collection[int], event: dict[str, Any]) -> None:
        if not user_ids:
            return
        payload = json.dumps(event, default=str)
        try:
            async with self._redis.pipeline(transaction=False) as pipe:
                for user_id in user_ids:
                    pipe.publish(user_channel(user_id), payload)
                await pipe.execute()
        except RedisError:
            # The change itself is committed; clients catch up on their next fetch.
            logger.warning("could not publish %s event", event.get("type"), exc_info=True)


class ConnectionHub:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._sockets: dict[int, set[WebSocket]] = defaultdict(set)
        self._pubsub: PubSub | None = None
        self._listener: asyncio.Task | None = None

    async def start(self) -> None:
        self._listener = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        if self._listener is not None:
            self._listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._listener
        await self._close_pubsub()

    async def connect(self, user_id: int, socket: WebSocket) -> None:
        first = not self._sockets[user_id]
        self._sockets[user_id].add(socket)
        if first and self._pubsub is not None:
            with contextlib.suppress(RedisError):  # the listener resubscribes on reconnect
                await self._pubsub.subscribe(user_channel(user_id))

    async def disconnect(self, user_id: int, socket: WebSocket) -> None:
        self._sockets[user_id].discard(socket)
        if not self._sockets[user_id]:
            del self._sockets[user_id]
            if self._pubsub is not None:
                with contextlib.suppress(RedisError):
                    await self._pubsub.unsubscribe(user_channel(user_id))

    async def _listen(self) -> None:
        while True:
            try:
                await self._subscribe_all()
                while True:
                    message = await self._pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0
                    )
                    if message is not None:
                        await self._forward(message["channel"], message["data"])
            except RedisError:
                logger.warning("event listener lost Redis, reconnecting", exc_info=True)
                await self._close_pubsub()
                await asyncio.sleep(1)

    async def _subscribe_all(self) -> None:
        """A fresh subscription covering everyone connected right now."""
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(_IDLE_CHANNEL, *(user_channel(uid) for uid in self._sockets))
        self._pubsub = pubsub

    async def _close_pubsub(self) -> None:
        pubsub, self._pubsub = self._pubsub, None
        if pubsub is not None:
            with contextlib.suppress(RedisError):
                await pubsub.aclose()

    async def _forward(self, channel: str, payload: str) -> None:
        try:
            user_id = int(channel.rsplit(":", 1)[1])
        except ValueError:
            return
        for socket in list(self._sockets.get(user_id, ())):
            try:
                await socket.send_text(payload)
            except Exception:
                # The socket is gone; its own handler removes it from the hub.
                logger.debug("dropping event for a closed socket of user %s", user_id)
