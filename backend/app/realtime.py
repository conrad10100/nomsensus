import asyncio
import logging
from collections import defaultdict

from fastapi import WebSocket
from redis.asyncio import Redis

log = logging.getLogger(__name__)


class RoomHub:
    """Fans room updates out to this instance's WebSockets.

    Every instance subscribes to all room channels in Redis, so an update made
    on any instance reaches clients connected to any other instance.
    """

    def __init__(self, redis: Redis):
        self._redis = redis
        self._sockets: dict[str, set[WebSocket]] = defaultdict(set)
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def add(self, code: str, ws: WebSocket) -> None:
        self._sockets[code].add(ws)

    def remove(self, code: str, ws: WebSocket) -> None:
        sockets = self._sockets.get(code)
        if sockets is not None:
            sockets.discard(ws)
            if not sockets:
                del self._sockets[code]

    async def _run(self) -> None:
        while True:
            try:
                async with self._redis.pubsub() as pubsub:
                    await pubsub.psubscribe("room:*:events")
                    async for msg in pubsub.listen():
                        if msg["type"] == "pmessage":
                            code = msg["channel"].split(":")[1]
                            await self._broadcast(code, msg["data"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("room hub lost its Redis subscription; reconnecting")
                await asyncio.sleep(1)

    async def _broadcast(self, code: str, data: str) -> None:
        sockets = list(self._sockets.get(code, ()))
        outcomes = await asyncio.gather(*(ws.send_text(data) for ws in sockets), return_exceptions=True)
        for ws, outcome in zip(sockets, outcomes):
            if isinstance(outcome, Exception):
                self.remove(code, ws)
