"""API CÔNG CỤ cho agent-service (D15, docs/09 M5) — lớp mỏng trên ĐÚNG các hàm service mà tool agent gọi trong tiến
trình trước đây. Gọi bằng JWT NGƯỜI DÙNG (agent chuyển tiếp) ⇒ phạm vi hồ sơ áp như mọi route (B8: staff không phải chủ
⇒ 404 + audit). KHÔNG có route nào ghi tiền (B1): chỉ đọc + ghi ý định khách (D14, kiểm trích nguyên văn bằng code).
Sau M4 các route này chuyển theo dữ liệu (case-service / ledger), đường dẫn giữ nguyên.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.rules import engine
from app.security import get_current_user
from app.services import agreements, cases, payments
from app.services.access import get_invoice_for
from app.services.errors import Invalid

router = APIRouter(prefix="/tools", tags=["agent-tools"])


@router.get("/rules/meta")
def rules_meta(_u: User = Depends(get_current_user)):
    """Hằng số của Rule Engine mà agent cần cho lược đồ tool (KHÔNG chép luật sang agent-service — B3)."""
    return {"actions": list(engine.ACTIONS), "amount_actions": list(engine.AMOUNT_ACTIONS), "intents": list(engine.INTENTS),
            "deviation_ok": list(engine.DEVIATION_OK), "block": engine.BLOCK}


@router.get("/cases/{ref}")
def load_case(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.load_case(db, user, ref)


@router.get("/cases/{ref}/timeline")
def timeline(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.inspect_timeline(db, user, ref)


class RulesIn(BaseModel):
    action: str | None = None
    amount: int | None = None


@router.post("/cases/{ref}/rules")
def check_rules(ref: str, body: RulesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.check_rules(db, user, ref, body.action, body.amount)


@router.get("/cases/{ref}/latest-response")
def latest_response(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.access import get_case_for
    c = get_case_for(db, user, ref)
    r = cases.latest_response(db, c.id)
    return {"response": None if r is None else {"id": r.id, "text": r.text, "intent_source": r.intent_source,
                                                 "intents": r.intents}}


class IntentsIn(BaseModel):
    intents: list[str] = []
    quotes: list[dict] = []
    source: str = "agent"


@router.put("/cases/{ref}/responses/{response_id}/intents")
def set_intents(ref: str, response_id: str, body: IntentsIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db), x_agent_run_id: str | None = Header(default=None)):
    """Ý định do AGENT/từ khoá ghi (bắt buộc trích nguyên văn — kiểm ở `set_response_intents`). Nguồn `staff` đi route
    nhân viên `PUT /cases/{id}/responses/{rid}/intents`, không đi đây."""
    if body.source not in ("agent", "keyword"):
        raise Invalid("Nguồn ý định qua API công cụ chỉ nhận agent/keyword.")
    r = cases.set_response_intents(db, user, ref, response_id, body.intents, body.quotes, body.source, run_id=x_agent_run_id)
    return {"response_id": r.id, "intents": r.intents, "intent_source": r.intent_source}


@router.get("/invoices/{invoice_id}/payments")
def inspect_payments(invoice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payments.inspect_payments(db, user, invoice_id)


@router.get("/invoices/{invoice_id}/agreements")
def inspect_agreements(invoice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return agreements.inspect_agreements(db, user, invoice_id)


@router.get("/cases/{ref}/kg-lite")
def kg_lite(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """KG-lite dựng từ SQL (dự phòng khi kg-rag không dùng được) — chuyển nguyên từ tool query_case_graph."""
    d = cases.get_case_detail(db, user, ref)
    c, inv, con, cus = d["case"], d["invoice"], d["contract"], d["customer"]
    nodes = [{"id": cus.id, "type": "customer", "label": cus.code}, {"id": con.id, "type": "contract", "label": con.code},
             {"id": inv.id, "type": "invoice", "label": inv.invoice_no}, {"id": c.id, "type": "case", "label": c.code}]
    edges = [{"from": cus.id, "to": con.id, "rel": "has_contract"}, {"from": con.id, "to": inv.id, "rel": "has_invoice"},
             {"from": c.id, "to": inv.id, "rel": "collects"}]
    for p in d["payments"]:
        nodes.append({"id": p.id, "type": "payment", "label": f"{p.provider}:{p.status}"})
        edges.append({"from": p.id, "to": inv.id, "rel": "pays"})
    for e in d["evidence"]:
        nodes.append({"id": e.id, "type": "evidence", "label": e.ref_type})
        edges.append({"from": e.id, "to": c.id, "rel": "supports"})
    return {"nodes": nodes, "edges": edges}


_ = get_invoice_for   # (phạm vi hoá đơn kiểm trong payments/agreements services)
