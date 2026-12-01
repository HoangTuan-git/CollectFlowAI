"""Broker sự kiện (Q15b: Redis Streams). `InMemoryBroker` cùng ngữ nghĩa cho test: consumer group, pending, giao lại."""
from __future__ import annotations

import itertools
import threading
from typing import Protocol

Message = tuple[str, str, dict]   # (stream, message_id, fields)


class Broker(Protocol):
    def publish(self, stream: str, fields: dict) -> str: ...
    def ensure_group(self, stream: str, group: str) -> None: ...
    def read(self, group: str, consumer: str, streams: list[str], count: int = 50, block_ms: int = 1000) -> list[Message]: ...
    def ack(self, stream: str, group: str, message_id: str) -> None: ...
    def claim_stale(self, stream: str, group: str, consumer: str, idle_ms: int, count: int = 50) -> list[Message]: ...


class RedisStreamsBroker:
    def __init__(self, url: str, maxlen: int = 100_000):
        import redis

        self.r = redis.Redis.from_url(url, decode_responses=True)
        self.maxlen = maxlen

    def publish(self, stream: str, fields: dict) -> str:
        return self.r.xadd(stream, fields, maxlen=self.maxlen, approximate=True)

    def ensure_group(self, stream: str, group: str) -> None:
        import redis

        try:
            self.r.xgroup_create(stream, group, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def read(self, group, consumer, streams, count=50, block_ms=1000):
        res = self.r.xreadgroup(group, consumer, {s: ">" for s in streams}, count=count, block=block_ms) or []
        return [(s, mid, f) for s, msgs in res for mid, f in msgs]

    def ack(self, stream, group, message_id):
        self.r.xack(stream, group, message_id)

    def claim_stale(self, stream, group, consumer, idle_ms, count=50):
        res = self.r.xautoclaim(stream, group, consumer, min_idle_time=idle_ms, start_id="0-0", count=count)
        msgs = res[1] if len(res) > 1 else []
        return [(stream, mid, f) for mid, f in msgs if f]


class InMemoryBroker:
    """Cho test: đủ ngữ nghĩa consumer group (mỗi group nhận mỗi tin một lần, tin chưa ack nằm ở pending và được claim lại)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._seq = itertools.count(1)
        self.streams: dict[str, list[tuple[str, dict]]] = {}
        self._cursor: dict[tuple[str, str], int] = {}
        self._pending: dict[tuple[str, str], dict[str, tuple[str, dict]]] = {}

    def publish(self, stream, fields):
        with self._lock:
            mid = f"{next(self._seq)}-0"
            self.streams.setdefault(stream, []).append((mid, dict(fields)))
            return mid

    def ensure_group(self, stream, group):
        with self._lock:
            self.streams.setdefault(stream, [])
            self._cursor.setdefault((stream, group), 0)
            self._pending.setdefault((stream, group), {})

    def read(self, group, consumer, streams, count=50, block_ms=0):
        out: list[Message] = []
        with self._lock:
            for s in streams:
                key = (s, group)
                cur = self._cursor.setdefault(key, 0)
                msgs = self.streams.get(s, [])[cur:cur + count - len(out)]
                for mid, f in msgs:
                    self._pending.setdefault(key, {})[mid] = (consumer, f)
                    out.append((s, mid, f))
                self._cursor[key] = cur + len(msgs)
        return out

    def ack(self, stream, group, message_id):
        with self._lock:
            self._pending.get((stream, group), {}).pop(message_id, None)

    def claim_stale(self, stream, group, consumer, idle_ms, count=50):
        with self._lock:
            pend = self._pending.get((stream, group), {})
            return [(stream, mid, f) for mid, (_c, f) in list(pend.items())[:count]]

    def pending_count(self, stream, group) -> int:
        return len(self._pending.get((stream, group), {}))
