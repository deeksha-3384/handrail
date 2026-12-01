"""Short snippets for taint chips, and a RAM-only body cache.
Full email bodies are never written to the database. The cache keeps a read body in memory for a short time
only so a snippet can be cut around a span; after the TTL (or a restart) snippets are simply None."""
import time
from collections import OrderedDict
from collections.abc import Callable

SNIPPET_MAX_CHARS = 200
SNIPPET_CONTEXT_CHARS = 60


def make_snippet(body: str, span: tuple[int, int] | list[int] | None,
                 max_chars: int = SNIPPET_MAX_CHARS, context: int = SNIPPET_CONTEXT_CHARS) -> str | None:
    if not body or not span or len(span) != 2:
        return None
    start, end = int(span[0]), int(span[1])
    if start < 0 or end <= start or start >= len(body):
        return None
    end = min(end, len(body))
    a, b = max(0, start - context), min(len(body), end + context)
    core = " ".join(body[a:b].split())
    if a > 0:
        core = "..." + core
    if b < len(body):
        core = core + "..."
    if len(core) > max_chars:
        core = core[: max_chars - 3] + "..."
    return core


class BodyCache:
    def __init__(self, ttl_seconds: float = 1800, max_items: int = 200,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._max = max_items
        self._clock = clock
        self._items: OrderedDict[str, tuple[float, str]] = OrderedDict()

    def put(self, source_id: str, body: str) -> None:
        self._items[source_id] = (self._clock(), body)
        self._items.move_to_end(source_id)
        while len(self._items) > self._max:
            self._items.popitem(last=False)

    def get(self, source_id: str | None) -> str | None:
        if not source_id or source_id not in self._items:
            return None
        stored_at, body = self._items[source_id]
        if self._clock() - stored_at > self._ttl:
            del self._items[source_id]
            return None
        return body

    def __len__(self) -> int:
        return len(self._items)