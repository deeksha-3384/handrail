"""In-process Server-Sent Events hub. Handlers publish; GET /v1/events streams to subscribers."""
import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request


class EventHub:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, data: dict[str, Any]) -> None:
        """Call only from the event loop (async handlers)."""
        for queue in list(self._subscribers):
            try:
                queue.put_nowait((event, data))
            except asyncio.QueueFull:
                pass  # slow client: drop rather than block the server

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)


hub = EventHub()


async def event_stream(request: Request, source: EventHub = hub) -> AsyncIterator[dict[str, str]]:
    queue = source.subscribe()
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                event, data = await asyncio.wait_for(queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            yield {"event": event, "data": json.dumps(data)}
    finally:
        source.unsubscribe(queue)