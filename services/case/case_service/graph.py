"""Phép chiếu đồ thị của case-service (D15 M4) + `owners` cho service khác.

- Nút DebtCase / CustomerResponse / Evidence / Staff (bản sao users): KHÔNG số tiền (B10). owners tính TẠI CHỖ.
- Bắt thay đổi bằng CODE: `before_flush` ghi `graph_pending` cho mọi thêm/sửa/xoá (cùng giao dịch ⇒ không quên); luồng
  nền chiếu thành graph.* (collectflow_common.projq). Hồ sơ mở/đổi người/xoá ⇒ phát `case.scope_changed` (cùng giao dịch)
  để ledger + customer chiếu lại owners của hoá đơn/hợp đồng/khách.
- `owners_for(...)`: người phụ trách các hồ sơ của hoá đơn/hợp đồng/khách — nguồn DUY NHẤT của phạm vi theo hồ sơ (B8)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from collectflow_common.ids import new_id
from collectflow_common.outbox import emit
from case_service.models import PRODUCER, CustomerResponse, DebtCase, Evidence, Outbox, Pending, User

TRACKED = {DebtCase: "debt_cases", CustomerResponse: "customer_responses", Evidence: "evidence", User: "users"}
LABELS = {"debt_cases": "DebtCase", "customer_responses": "CustomerResponse", "evidence": "Evidence", "users": "Staff"}
MODELS = {t: m for m, t in TRACKED.items()}


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def _clean(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


def _edge(fl, fid, rel, tl, tid, **props) -> dict | None:
    if not fid or not tid:
        return None
    return {"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "to_id": tid, "props": _clean(props)}


def _scope(owners: list[str]) -> dict:
    return {"public": False, "owners": owners}


def owners_case(db: Session, case_id: str) -> list[str]:
    c = db.get(DebtCase, case_id)
    return [c.owner_id] if c else []


def owners_for(db: Session, *, invoice_ids=(), contract_ids=(), customer_ids=()) -> dict:
    out: dict[str, dict[str, list[str]]] = {"invoices": {}, "contracts": {}, "customers": {}}
    for key, col, ids in (("invoices", DebtCase.invoice_id, invoice_ids), ("contracts", DebtCase.contract_id, contract_ids),
                          ("customers", DebtCase.customer_id, customer_ids)):
        ids = list(dict.fromkeys(i for i in ids if i))
        for i in ids:
            out[key][i] = []
        if ids:
            for k, owner in db.execute(select(col, DebtCase.owner_id).where(col.in_(ids))):
                if owner not in out[key][k]:
                    out[key][k].append(owner)
            for k in out[key]:
                out[key][k].sort()
    return out


def _project_one(db: Session, table: str, eid: str) -> dict:
    o = db.get(MODELS[table], eid)
    label = LABELS[table]
    base = {"label": label, "id": eid, "src": f"{table}:{eid}"}
    if o is None:
        return {**base, "node": None}
    if table == "debt_cases":
        node = _clean({"id": o.id, "code": o.code, "status": o.status, "priority": o.priority, **_scope([o.owner_id])})
        edges = [_edge("Invoice", o.invoice_id, "HAS_CASE", "DebtCase", o.id, at=o.created_at),
                 _edge("DebtCase", o.id, "ASSIGNED_TO", "Staff", o.owner_id)]
    elif table == "customer_responses":
        node = _clean({"id": o.id, "channel": o.channel, "received_at": o.received_at, "intents": o.intents,
                       "intent_source": o.intent_source, **_scope(owners_case(db, o.case_id))})
        edges = [_edge("DebtCase", o.case_id, "HAS_RESPONSE", "CustomerResponse", o.id, at=o.received_at)]
    elif table == "evidence":
        node = _clean({"id": o.id, "ref_type": o.ref_type, "ref_id": o.ref_id, "source": o.source,
                       **_scope(owners_case(db, o.case_id))})
        edges = [_edge("DebtCase", o.case_id, "SUPPORTED_BY", "Evidence", o.id, at=o.created_at)]
    else:
        node = {"id": o.id, "role": o.role, "full_name": o.full_name, **_scope([o.id])}
        edges = []
    return {**base, "node": node, "edges": [e for e in edges if e]}


def project(db: Session, items: list[tuple[str, str]] | None) -> list[dict]:
    if items is None:
        items = [(t, i) for t, m in MODELS.items() for i in db.scalars(select(m.id))]
    order = list(MODELS)
    items = sorted(dict.fromkeys(i for i in items if i[0] in MODELS), key=lambda x: order.index(x[0]))
    out = [_project_one(db, t, i) for t, i in items]
    # hồ sơ đổi người phụ trách ⇒ phản hồi/chứng cứ của nó đổi owners theo
    case_ids = [i for t, i in items if t == "debt_cases"]
    if case_ids:
        done = set(items)
        for t, m in (("customer_responses", CustomerResponse), ("evidence", Evidence)):
            for i in db.scalars(select(m.id).where(m.case_id.in_(case_ids))):
                if (t, i) not in done:
                    out.append(_project_one(db, t, i))
    return out


def scope_changed(db: Session, c: DebtCase) -> None:
    emit(db, Outbox, PRODUCER, "case.scope_changed", c.id, {"case_id": c.id, "invoice_id": c.invoice_id,
                                                           "contract_id": c.contract_id, "customer_id": c.customer_id})


def _before_flush(session: Session, _ctx, _instances) -> None:
    if session.info.get("graph_off"):
        return
    seen: dict[tuple[str, str], None] = {}
    for obj in list(session.new):
        t = TRACKED.get(type(obj))
        if t:
            if getattr(obj, "id", None) is None:
                obj.id = new_id()
            seen[(t, obj.id)] = None
            if t == "debt_cases":
                scope_changed(session, obj)
    for obj in list(session.dirty):
        t = TRACKED.get(type(obj))
        if t and session.is_modified(obj, include_collections=False):
            seen[(t, obj.id)] = None
            if t == "debt_cases":
                from sqlalchemy import inspect as sa_inspect
                if sa_inspect(obj).attrs.owner_id.history.has_changes():
                    scope_changed(session, obj)
    for obj in list(session.deleted):
        t = TRACKED.get(type(obj))
        if t:
            seen[(t, obj.id)] = None
            if t == "debt_cases":
                scope_changed(session, obj)
    for t, i in seen:
        session.add(Pending(entity=t, entity_id=i))


_registered = False


def register() -> None:
    global _registered
    if not _registered:
        event.listen(Session, "before_flush", _before_flush)
        _registered = True


register()
