"""API công khai của case-service — đường dẫn GIỮ NGUYÊN như monolith (frontend + agent không đổi):
/cases*, /dashboard, /admin/cases/open-overdue, /admin/status, /tools/* (API công cụ cho agent-service, M5)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from collectflow_common.errors import Invalid
from case_service import case_opening, cases, dashboard, letters, receipts, remote, rules_meta, system
from case_service.access import get_case_for, get_invoice_case_for
from case_service.db import get_db
from case_service.models import User
from case_service.schemas import (CaseDetail, CaseOut, CaseStatus, CaseSummary, DashboardOut, EvidenceIn, EvidenceOut,
                                  IntentsIn, LetterIn, LetterOut, ReceiptManualIn, ReceiptOut, ResponseIn, ResponseOut, StatusIn)
from case_service.security import get_current_user, require_role

router = APIRouter()
admin_only = require_role("admin")                       # quản trị HỆ THỐNG (trạng thái hệ thống)
data_roles = require_role("admin", "manager")             # tích hợp dữ liệu: mở hồ sơ quá hạn (K15)
manager_only = require_role("manager")                    # phân công hồ sơ = nghiệp vụ (K15)


# ---------- hồ sơ (UC05, UC08)
@router.get("/cases", response_model=list[CaseSummary], tags=["cases"])
def list_cases(status: CaseStatus | None = None, q: str | None = None, owner: str | None = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.list_cases(db, user, status, q, owner)


class ReassignIn(BaseModel):
    case_ids: list[str]
    owner_id: str
    reason: str | None = None


@router.post("/admin/cases/reassign", tags=["admin"])
def reassign(body: ReassignIn, user: User = Depends(manager_only), db: Session = Depends(get_db)):
    """Phân công: chuyển người phụ trách cho một hoặc nhiều hồ sơ (chỉ Kế toán trưởng — K15)."""
    return cases.reassign_cases(db, user, body.case_ids, body.owner_id, body.reason)


@router.get("/cases/{case_id}", response_model=CaseDetail, tags=["cases"])
def get_case(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.get_case_detail(db, user, case_id)


@router.post("/cases/{case_id}/responses", response_model=ResponseOut, status_code=201, tags=["cases"])
def add_response(case_id: str, body: ResponseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.add_response(db, user, case_id, body.text, body.channel, body.claims_paid)


@router.put("/cases/{case_id}/responses/{response_id}/intents", response_model=ResponseOut, tags=["cases"])
def set_intents(case_id: str, response_id: str, body: IntentsIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return cases.set_response_intents(db, user, case_id, response_id, list(body.intents), None, "staff")


@router.post("/cases/{case_id}/evidence", response_model=EvidenceOut, status_code=201, tags=["cases"])
def add_evidence(case_id: str, body: EvidenceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.add_evidence(db, user, case_id, body.ref_type, body.ref_id, body.source, body.note)


# ---------- thư gửi khách (chủ dự án 03/12): NGƯỜI duyệt rồi hệ thống gửi qua email; agent không có tool này.
# Route đồng bộ (threadpool) vì hỏi customer-service lấy email liên hệ đã lưu. Gửi SMTP ở luồng nền (letters.LetterSender).
@router.post("/cases/{case_id}/emails", response_model=LetterOut, status_code=201, tags=["cases"])
def send_letter(case_id: str, body: LetterIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return letters.approve_and_send(db, user, case_id, body.subject, body.body, body.idempotency_key, body.agent_run_id)


@router.get("/cases/{case_id}/emails", response_model=list[LetterOut], tags=["cases"])
def list_letters(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return letters.list_letters(db, user, case_id)


# ---------- K3: biên lai khách gửi — chứng cứ, KHÔNG đổi số dư/giao dịch/trạng thái thanh toán (B1/B2). Phạm vi hồ sơ (B8):
# staff không phải chủ ⇒ audit + 404. Route ĐỒNG BỘ (threadpool) vì gọi llm-gateway + ledger bằng HTTP đồng bộ.
@router.get("/cases/{case_id}/receipts", response_model=list[ReceiptOut], tags=["receipts"])
def list_receipts(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return receipts.list_receipts(db, user, case_id)


@router.post("/cases/{case_id}/receipts", response_model=ReceiptOut, status_code=201, tags=["receipts"])
def upload_receipt(case_id: str, file: UploadFile = File(...), user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    data = file.file.read(receipts.MAX_BYTES + 1)         # đọc tối đa trần + 1 byte: vượt ⇒ 422, không nạp tệp lớn
    return receipts.upload(db, user, case_id, file.filename, data)


@router.post("/cases/{case_id}/receipts/{receipt_id}/manual", response_model=ReceiptOut, tags=["receipts"])
def receipt_manual(case_id: str, receipt_id: str, body: ReceiptManualIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    return receipts.manual(db, user, case_id, receipt_id, body.amount, body.txn_ref, body.paid_at, body.provider)


@router.post("/cases/{case_id}/receipts/{receipt_id}/recheck", response_model=ReceiptOut, tags=["receipts"])
def receipt_recheck(case_id: str, receipt_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return receipts.recheck(db, user, case_id, receipt_id)


@router.get("/cases/{case_id}/receipts/{receipt_id}/image", tags=["receipts"])
def receipt_image(case_id: str, receipt_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data, mime = receipts.get_image(db, user, case_id, receipt_id)
    return Response(content=data, media_type=mime, headers={
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'", "Cache-Control": "private, no-store"})


@router.patch("/cases/{case_id}/status", response_model=CaseOut, tags=["cases"])
def change_status(case_id: str, body: StatusIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.change_status(db, user, case_id, body.status)


@router.get("/dashboard", response_model=DashboardOut, tags=["misc"])
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard.get_dashboard(db, user)


# ---------- admin (UC06, UC04)
@router.post("/admin/cases/open-overdue", tags=["admin"])
def open_overdue(dry_run: bool = True, user: User = Depends(data_roles), db: Session = Depends(get_db)):
    return case_opening.open_overdue_cases(db, user, dry_run)


@router.get("/admin/status", tags=["admin"])
def system_status(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return system.status(db, user)


# ---------- API công cụ cho agent-service (JWT người dùng chuyển tiếp — B8). KHÔNG có đường ghi tiền (B1).
tools = APIRouter(prefix="/tools", tags=["agent-tools"])


@tools.get("/rules/meta")
def tool_rules_meta(_u: User = Depends(get_current_user)):
    """Hằng số Rule Engine (hỏi ledger — B3: không chép luật)."""
    return rules_meta.get()


@tools.get("/cases/{ref}")
def tool_load_case(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.load_case(db, user, ref)


@tools.get("/cases/{ref}/timeline")
def tool_timeline(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.inspect_timeline(db, user, ref)


class RulesIn(BaseModel):
    action: str | None = None
    amount: int | None = None


@tools.post("/cases/{ref}/rules")
def tool_check_rules(ref: str, body: RulesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cases.check_rules(db, user, ref, body.action, body.amount)


@tools.get("/cases/{ref}/latest-response")
def tool_latest_response(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = get_case_for(db, user, ref)
    r = cases.latest_response(db, c.id)
    return {"response": None if r is None else {"id": r.id, "text": r.text, "intent_source": r.intent_source,
                                                 "intents": r.intents}}


class ToolIntentsIn(BaseModel):
    intents: list[str] = []
    quotes: list[dict] = []
    source: str = "agent"


@tools.put("/cases/{ref}/responses/{response_id}/intents")
def tool_set_intents(ref: str, response_id: str, body: ToolIntentsIn, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db), x_agent_run_id: str | None = Header(default=None)):
    if body.source not in ("agent", "keyword"):
        raise Invalid("Nguồn ý định qua API công cụ chỉ nhận agent/keyword.")
    r = cases.set_response_intents(db, user, ref, response_id, body.intents, body.quotes, body.source,
                                   run_id=x_agent_run_id)
    return {"response_id": r.id, "intents": r.intents, "intent_source": r.intent_source}


@tools.get("/invoices/{invoice_id}/payments")
def tool_payments(invoice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_invoice_case_for(db, user, invoice_id)            # B8 trước, rồi mới hỏi ledger bằng token dịch vụ
    return remote.ledger().payments(invoice_id)


@tools.get("/invoices/{invoice_id}/agreements")
def tool_agreements(invoice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_invoice_case_for(db, user, invoice_id)
    return remote.ledger().agreements(invoice_id)


@tools.get("/cases/{ref}/kg-lite")
def tool_kg_lite(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """KG-lite dựng từ dữ liệu quan hệ (dự phòng khi kg-rag không dùng được)."""
    d = cases.get_case_detail(db, user, ref)
    c, inv, con, cus = d["case"], d["invoice"], d["contract"], d["customer"]
    nodes = [{"id": cus["id"], "type": "customer", "label": cus["code"]},
             {"id": con["id"], "type": "contract", "label": con["code"]},
             {"id": inv["id"], "type": "invoice", "label": inv["invoice_no"]}, {"id": c.id, "type": "case", "label": c.code}]
    edges = [{"from": cus["id"], "to": con["id"], "rel": "has_contract"},
             {"from": con["id"], "to": inv["id"], "rel": "has_invoice"}, {"from": c.id, "to": inv["id"], "rel": "collects"}]
    for p in d["payments"]:
        nodes.append({"id": p["id"], "type": "payment", "label": f"{p['provider']}:{p['status']}"})
        edges.append({"from": p["id"], "to": inv["id"], "rel": "pays"})
    for e in d["evidence"]:
        nodes.append({"id": e.id, "type": "evidence", "label": e.ref_type})
        edges.append({"from": e.id, "to": c.id, "rel": "supports"})
    return {"nodes": nodes, "edges": edges}
