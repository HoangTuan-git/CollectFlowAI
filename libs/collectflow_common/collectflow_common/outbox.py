"""Outbox (docs/08 §5.1): sự kiện ghi vào bảng `outbox` của CHÍNH service trong CÙNG giao dịch với thay đổi dữ liệu;
luồng chuyển tiếp đẩy lên broker (ít nhất một lần). Mở rộng cơ chế `graph_outbox` + `before_flush` đã chạy ở monolith.

Dùng:
    Outbox = make_outbox_model(Base)
    emit(session, Outbox, "ledger", "payment.recorded", payment.id, {...}, actor_id=...)
    track_entities(Outbox, "ledger", {Invoice: ("invoice", to_dict)})   # tự phát <entity>.upserted/deleted
    OutboxRelay(SessionLocal, Outbox, broker, "ledger").start()
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import JSON, DateTime, Integer, String, Text, event, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from collectflow_common.broker import Broker
from collectflow_common.events import Envelope, stream_of
from collectflow_common.ids import new_id

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make_outbox_model(Base):
    class OutboxEvent(Base):
        __tablename__ = "outbox"
        seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        event_id: Mapped[str] = mapped_column(String(36), unique=True)
        type: Mapped[str] = mapped_column(String(80))
        aggregate_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
        envelope: Mapped[dict] = mapped_column(JSON)
        created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
        published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
        attempts: Mapped[int] = mapped_column(Integer, default=0)
        last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    return OutboxEvent


def emit(session: Session, Outbox, producer: str, type: str, aggregate_id: str | None, data: dict,
         actor_id: str | None = None, event_id: str | None = None) -> Envelope:
    """Ghi một sự kiện vào outbox — KHÔNG commit (bên gọi commit cùng thay đổi dữ liệu). `event_id` cho trước khi
    bên gọi cần khớp id với bản ghi cục bộ (vd. dòng audit tại chỗ = dòng audit tập trung ⇒ chép lịch sử không trùng)."""
    env = Envelope(type=type, producer=producer, aggregate_id=aggregate_id, data=data, actor_id=actor_id,
                   **({"event_id": event_id} if event_id else {}))
    session.add(Outbox(event_id=env.event_id, type=type, aggregate_id=aggregate_id,
                       envelope=json.loads(env.to_fields()["event"])))
    return env


def emit_audit(session: Session, Outbox, producer: str, actor_id: str | None, action: str, entity: str,
               entity_id: str | None = None, before: Any = None, after: Any = None,
               event_id: str | None = None) -> Envelope:
    """Audit = sự kiện `audit.recorded` (audit-report-service lưu). Cùng giao dịch ⇒ không mất, không ghi thừa."""
    return emit(session, Outbox, producer, "audit.recorded", entity_id,
                {"action": action, "entity": entity, "entity_id": entity_id, "before": before, "after": after},
                actor_id=actor_id, event_id=event_id)


def track_entities(Outbox, producer: str, mapping: dict[type, tuple[str, Callable[[Any], dict]]],
                   session_cls=Session) -> None:
    """Tự phát `<entity>.upserted` / `<entity>.deleted` cho mọi thêm/sửa/xoá qua ORM (before_flush). Lệnh hàng loạt
    (`session.execute(delete(...))`) không qua ORM ⇒ bên gọi phải tự phát sự kiện. `session.info["events_off"]` để tắt."""

    def _before_flush(session: Session, _ctx, _instances) -> None:
        if session.info.get("events_off"):
            return
        out: dict[tuple[str, str], tuple[str, Any]] = {}
        for obj in list(session.new):
            spec = mapping.get(type(obj))
            if spec:
                if getattr(obj, "id", None) is None:
                    obj.id = new_id()
                out[(spec[0], obj.id)] = ("upserted", obj)
        for obj in list(session.dirty):
            spec = mapping.get(type(obj))
            if spec and session.is_modified(obj, include_collections=False):
                out.setdefault((spec[0], obj.id), ("upserted", obj))
        for obj in list(session.deleted):
            spec = mapping.get(type(obj))
            if spec:
                out[(spec[0], obj.id)] = ("deleted", obj)
        for (entity, eid), (op, obj) in out.items():
            ser = mapping[type(obj)][1]
            data = ser(obj) if op == "upserted" else {"id": eid}
            emit(session, Outbox, producer, f"{entity}.{op}", eid, data)

    event.listen(session_cls, "before_flush", _before_flush)


def publish_pending(session_factory, Outbox, broker: Broker, producer: str, batch: int = 100) -> int:
    """Đẩy các sự kiện chưa phát lên `events.<producer>` theo thứ tự `seq`. Trả số đã phát."""
    stream = stream_of(producer)
    n = 0
    with session_factory() as s:
        rows = list(s.scalars(select(Outbox).where(Outbox.published_at.is_(None)).order_by(Outbox.seq).limit(batch)))
        for row in rows:
            try:
                broker.publish(stream, {"event": json.dumps(row.envelope, ensure_ascii=False)})
                row.published_at = _now()
                n += 1
            except Exception as exc:  # noqa: BLE001 — broker hỏng: dừng lô, giữ thứ tự, thử lại vòng sau
                row.attempts = (row.attempts or 0) + 1
                row.last_error = f"{type(exc).__name__}: {exc}"[:500]
                logger.warning("outbox %s: không phát được %s: %s", producer, row.event_id, exc)
                break
        s.commit()
    return n


class OutboxRelay:
    """Luồng nền chuyển tiếp outbox → broker."""

    def __init__(self, session_factory, Outbox, broker: Broker, producer: str, interval_s: float = 0.5):
        self.args = (session_factory, Outbox, broker, producer)
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._t: threading.Thread | None = None

    def run_once(self) -> int:
        return publish_pending(*self.args)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                n = self.run_once()
            except Exception as exc:  # noqa: BLE001
                logger.warning("outbox relay lỗi: %s", exc)
                n = 0
            if n == 0:
                self._stop.wait(self.interval_s)

    def start(self) -> None:
        self._t = threading.Thread(target=self._loop, name=f"outbox-{self.args[3]}", daemon=True)
        self._t.start()

    def stop(self) -> None:
        self._stop.set()
        if self._t:
            self._t.join(timeout=5)
