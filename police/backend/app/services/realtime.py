"""Live alerts to the control-room dashboard (WS /ws/alerts). Camera threads publish here."""

import asyncio
import contextlib
import json
import logging

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class Hub:
    def __init__(self) -> None:
        self._sockets: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: set[asyncio.Task] = set()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._sockets.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._sockets.discard(ws)

    async def _send_all(self, text: str) -> None:
        for ws in list(self._sockets):
            try:
                await ws.send_text(text)
            except Exception:
                self.disconnect(ws)

    def publish(self, event: str, data: dict) -> None:
        """Safe from any thread (camera workers, request handlers)."""
        if self._loop is None or not self._sockets:
            return
        text = json.dumps({"event": event, "data": data}, default=str)

        def schedule() -> None:
            task = asyncio.ensure_future(self._send_all(text))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

        with contextlib.suppress(RuntimeError):  # loop closed (shutdown)
            self._loop.call_soon_threadsafe(schedule)


hub = Hub()
