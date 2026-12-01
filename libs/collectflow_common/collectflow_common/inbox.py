"""Inbox (docs/08 §5.1): bên nhận ghi `event_id` vào bảng `inbox` trong CÙNG giao dịch xử lý ⇒ nhận lặp thì bỏ qua
(đúng một lần về hiệu quả). Ack broker SAU commit. Xử lý lỗi ⇒ rollback, không ack ⇒ tin nằm ở pending và được
claim lại; quá `max_attempts` ⇒ chuyển sang `deadletter.<group>` và ack (không chặn cả dòng sự kiện).

    Inbox = make_inbox_model(Base)
    c = Consumer(broker, ["events.payment"], "ledger", SessionLocal, Inbox,
                 {"payment_request.settled": handle_settled})
    c.start()
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import DateTime, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from collectflow_common.broker import Broker
from collectflow_common.events import Envelope

logger = logging.getLogger(__name__)

Handler = Callable[[Session, Envelope], None]


def make_inbox_model(Base):
    class InboxEvent(Base):
        __tablename__ = "inbox"
        event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
        type: Mapped[str] = mapped_column(String(80))
        received_at: Mapped[datetime] = mapped_column(
            DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    return InboxEvent


class Consumer:
    def __init__(self, broker: Broker, streams: list[str], group: str, session_factory, Inbox,
                 handlers: dict[str, Handler], *, consumer_name: str = "c1", max_attempts: int = 5,
                 stale_ms: int = 30_000):
        self.broker, self.streams, self.group = broker, streams, group
        self.session_factory, self.Inbox, self.handlers = session_factory, Inbox, handlers
        self.name, self.max_attempts, self.stale_ms = consumer_name, max_attempts, stale_ms
        self._attempts: dict[str, int] = {}
        self._stop = threading.Event()
        self._t: threading.Thread | None = None
        for s in streams:
            broker.ensure_group(s, group)

    def _handle(self, stream: str, mid: str, fields: dict) -> bool:
        """True ⇒ đã xong (ack được)."""
        env = Envelope.from_fields(fields)
        handler = self.handlers.get(env.type)
        with self.session_factory() as s:
            try:
                if s.get(self.Inbox, env.event_id) is not None:
                    return True                         # nhận lặp ⇒ bỏ qua
                if handler is not None:
                    handler(s, env)
                s.add(self.Inbox(event_id=env.event_id, type=env.type))
                s.commit()
                self._attempts.pop(env.event_id, None)
                return True
            except Exception as exc:  # noqa: BLE001
                s.rollback()
                n = self._attempts.get(env.event_id, 0) + 1
                self._attempts[env.event_id] = n
                logger.warning("consumer %s: %s (%s) lỗi lần %d: %s", self.group, env.type, env.event_id, n, exc)
                if n >= self.max_attempts:
                    self.broker.publish(f"deadletter.{self.group}",
                                        {**fields, "error": f"{type(exc).__name__}: {exc}"[:500], "stream": stream})
                    self._attempts.pop(env.event_id, None)
                    return True
                return False

    def run_once(self, block_ms: int = 0) -> int:
        """Xử lý một lô (gồm cả tin pending cũ). Trả số tin đã ack."""
        done = 0
        msgs = []
        for s in self.streams:
            msgs += self.broker.claim_stale(s, self.group, self.name, self.stale_ms)
        msgs += self.broker.read(self.group, self.name, self.streams, block_ms=block_ms)
        seen: set[tuple[str, str]] = set()
        for stream, mid, fields in msgs:
            if (stream, mid) in seen:
                continue
            seen.add((stream, mid))
            if self._handle(stream, mid, fields):
                self.broker.ack(stream, self.group, mid)
                done += 1
        return done

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once(block_ms=1000)
            except Exception as exc:  # noqa: BLE001 — broker hỏng: chờ rồi thử lại
                logger.warning("consumer %s lỗi vòng: %s", self.group, exc)
                self._stop.wait(2.0)

    def start(self) -> None:
        self._t = threading.Thread(target=self._loop, name=f"consumer-{self.group}", daemon=True)
        self._t.start()

    def stop(self) -> None:
        self._stop.set()
        if self._t:
            self._t.join(timeout=5)
