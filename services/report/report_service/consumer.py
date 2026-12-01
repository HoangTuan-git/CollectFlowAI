"""Nhận `audit.recorded` của MỌI service (stream events.<service>) ⇒ audit_logs. Chỉ ghi thêm; id = event_id."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from collectflow_common.events import Envelope, stream_of
from report_service.models import AuditLog, Inbox

PRODUCERS = ("case", "ledger", "customer", "identity", "document", "approval", "payment", "agent", "kg-rag",
             "llm-gateway")   # D15 M4: monolith tách thành case + ledger + customer
STREAMS = [stream_of(p) for p in PRODUCERS]


def on_audit(db: Session, env: Envelope) -> None:
    if db.get(AuditLog, env.event_id) is not None:
        return
    d = env.data or {}
    try:
        at = datetime.fromisoformat(env.occurred_at.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        at = None
    row = AuditLog(id=env.event_id, producer=env.producer, actor_id=env.actor_id, action=str(d.get("action", "?"))[:50],
                   entity=str(d.get("entity", "?"))[:50], entity_id=d.get("entity_id"), before=d.get("before"),
                   after=d.get("after"))
    if at is not None:
        row.at = at
    db.add(row)


def make_consumer(session_factory, broker):
    from collectflow_common.inbox import Consumer

    return Consumer(broker, STREAMS, "audit-report", session_factory, Inbox, {"audit.recorded": on_audit},
                    consumer_name="report")
