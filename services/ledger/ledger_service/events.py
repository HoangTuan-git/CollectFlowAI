"""Sự kiện + phép chiếu đồ thị của ledger-service.

- Audit = `audit.recorded` (audit-report). `payment.recorded` khi ghi giao dịch (payment-service đặt ledger_ack; case-service
  chuyển hồ sơ RESOLVED nếu hết nợ).
- Nút Invoice/Payment/Agreement/Dispute: KHÔNG số tiền, Payment KHÔNG trạng thái (B10). owners = người phụ trách hồ sơ của
  hoá đơn — HỎI case-service (B8) ⇒ không chiếu trong giao dịch: `before_flush` ghi graph_pending, luồng nền chiếu.
- Nhận: `payment_request.settled` (payment — đường BỀN ghi giao dịch idempotent), `case.scope_changed` (chiếu lại owners)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from collectflow_common.events import Envelope, stream_of
from collectflow_common.outbox import emit_audit
from ledger_service import remote
from ledger_service.models import PRODUCER, Agreement, Dispute, Inbox, Invoice, Outbox, Payment, Pending, uid


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


TRACKED = {Invoice: "invoices", Payment: "payments", Agreement: "agreements", Dispute: "disputes"}
MODELS = {t: m for m, t in TRACKED.items()}
LABELS = {"invoices": "Invoice", "payments": "Payment", "agreements": "Agreement", "disputes": "Dispute"}


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def _clean(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


def _edge(fl, fid, rel, tl, tid, **props) -> dict | None:
    if not fid or not tid:
        return None
    return {"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "to_id": tid, "props": _clean(props)}


def _one(db: Session, table: str, eid: str, owners: dict[str, list[str]]) -> dict:
    o = db.get(MODELS[table], eid)
    base = {"label": LABELS[table], "id": eid, "src": f"{table}:{eid}"}
    if o is None:
        return {**base, "node": None}
    inv_id = o.id if table == "invoices" else o.invoice_id
    scope = {"public": False, "owners": owners.get(inv_id, [])}
    if table == "invoices":
        node = _clean({"id": o.id, "invoice_no": o.invoice_no, "due_date": o.due_date, "currency": o.currency})
        edges = [_edge("Contract", o.contract_id, "HAS_INVOICE", "Invoice", o.id)]
    elif table == "payments":
        node = _clean({"id": o.id, "provider": o.provider, "provider_ref": o.provider_ref, "created_at": o.created_at})
        edges = [_edge("Invoice", o.invoice_id, "PAID_BY", "Payment", o.id, at=o.created_at)]
    elif table == "agreements":
        node = _clean({"id": o.id, "type": o.type, "status": o.status, "new_due_date": o.new_due_date})
        edges = [_edge("Invoice", o.invoice_id, "HAS_AGREEMENT", "Agreement", o.id)]
    else:
        node = _clean({"id": o.id, "status": o.status, "created_at": o.created_at})
        edges = [_edge("Invoice", o.invoice_id, "HAS_DISPUTE", "Dispute", o.id, at=o.created_at)]
    return {**base, "node": {**node, **scope}, "edges": [e for e in edges if e]}


def project(db: Session, items: list[tuple[str, str]] | None) -> list[dict]:
    if items is None:
        items = [(t, i) for t, m in MODELS.items() for i in db.scalars(select(m.id))]
    order = list(MODELS)
    items = sorted(dict.fromkeys(i for i in items if i[0] in MODELS), key=lambda x: order.index(x[0]))
    # hoá đơn chiếu lại ⇒ con của nó (giao dịch/thoả thuận/tranh chấp) cũng đổi owners
    inv_ids = [i for t, i in items if t == "invoices"]
    if inv_ids:
        done = set(items)
        for t in ("payments", "agreements", "disputes"):
            m = MODELS[t]
            items += [(t, i) for i in db.scalars(select(m.id).where(m.invoice_id.in_(inv_ids))) if (t, i) not in done]
    if not items:
        return []
    inv_of: dict[str, str] = {}
    for t, i in items:
        o = db.get(MODELS[t], i)
        if o is not None:
            inv_of[i] = o.id if t == "invoices" else o.invoice_id
    owners = remote.get("case").owners(sorted(set(inv_of.values()))) if inv_of else {}
    return [_one(db, t, i, owners) for t, i in items]


def _before_flush(session: Session, _ctx, _instances) -> None:
    if session.info.get("graph_off"):
        return
    seen: dict[tuple[str, str], None] = {}
    for obj in list(session.new):
        t = TRACKED.get(type(obj))
        if t:
            if getattr(obj, "id", None) is None:
                obj.id = uid()
            seen[(t, obj.id)] = None
    for obj in list(session.dirty):
        t = TRACKED.get(type(obj))
        if t and session.is_modified(obj, include_collections=False):
            seen[(t, obj.id)] = None
    for obj in list(session.deleted):
        t = TRACKED.get(type(obj))
        if t:
            seen[(t, obj.id)] = None
    for t, i in seen:
        session.add(Pending(entity=t, entity_id=i))


_registered = False


def register() -> None:
    global _registered
    if not _registered:
        event.listen(Session, "before_flush", _before_flush)
        _registered = True


register()


# ---------- nhận sự kiện
def on_settled(db: Session, env: Envelope) -> None:
    """Đường BỀN (docs/08 §6.2): request SUCCEEDED ⇒ ghi giao dịch idempotent theo (provider, provider_ref)."""
    from ledger_service import service
    service.record_settled(db, env.data)


def on_scope_changed(db: Session, env: Envelope) -> None:
    inv = (env.data or {}).get("invoice_id")
    if inv:
        db.add(Pending(entity="invoices", entity_id=inv))


HANDLERS = {"payment_request.settled": on_settled, "case.scope_changed": on_scope_changed}
STREAMS = [stream_of("payment"), stream_of("case")]


def make_consumer(session_factory, broker):
    from collectflow_common.inbox import Consumer

    return Consumer(broker, STREAMS, "ledger", session_factory, Inbox, HANDLERS, consumer_name="ledger")
