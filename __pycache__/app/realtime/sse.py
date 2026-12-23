import asyncio
import json
from typing import AsyncIterator


class TrackingBroadcaster:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[str]]] = {}

    def subscribe(self, order_id: str) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=50)
        self._subscribers.setdefault(order_id, set()).add(queue)
        return queue

    def unsubscribe(self, order_id: str, queue: asyncio.Queue[str]) -> None:
        queues = self._subscribers.get(order_id)
        if not queues:
            return
        queues.discard(queue)
        if not queues:
            self._subscribers.pop(order_id, None)

    async def publish(self, order_id: str, event: str, data: dict) -> None:
        queues = list(self._subscribers.get(order_id, ()))
        if not queues:
            return
        payload = f"event: {event}\ndata: {json.dumps(data)}\n\n"
        for queue in queues:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await queue.put(payload)


broadcaster = TrackingBroadcaster()


async def order_event_stream(order_id: str, poll_timeout_sec: float = 15.0) -> AsyncIterator[str]:
    queue = broadcaster.subscribe(order_id)
    try:
        yield f"event: connected\ndata: {json.dumps({'order_id': order_id})}\n\n"
        while True:
            try:
                chunk = await asyncio.wait_for(queue.get(), timeout=poll_timeout_sec)
                yield chunk
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        broadcaster.unsubscribe(order_id, queue)