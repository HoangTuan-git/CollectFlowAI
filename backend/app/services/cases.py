"""Hồ sơ nợ (DebtCase): danh sách, chi tiết, phản hồi, chứng cứ, đổi trạng thái, chạy Rule Engine."""
from dataclasses import asdict
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (Adjustment, Agreement, Contract, Customer, CustomerResponse, DebtCase, Dispute,
                        Evidence, Invoice, Payment, User, utcnow)
from app.rules import engine
from app.rules.transitions import InvalidTransition, assert_transition, can_transition
from app.services import audit, rag_events
from app.services.access import get_case_for
from app.services.errors import Conflict, Invalid
from app.services.snapshots import build_snapshot

CHANNELS = ("email", "phone", "portal")
EVIDENCE_TYPES = ("payment", "contract", "document", "note")


def _case_row(db: Session, c: DebtCase) -> dict:
    inv = db.get(Invoice, c.invoice_id)
    cust = db.scalar(select(Customer).join(Contract, Contract.customer_id == Customer.id).where(Contract.id == inv.contract_id))
    owner = db.get(User, c.owner_id)
    ev = engine.evaluate(build_snapshot(db, c.invoice_id))
    return {
        "id": c.id, "code": c.code, "status": c.status, "priority": c.priority, "owner_id": c.owner_id,
        "owner_name": owner.full_name if owner else None, "customer_code": cust.code, "customer_name": cust.name,
        "invoice_no": inv.invoice_no, "invoice_amount": inv.amount, "due_date": inv.due_date,
        "balance": ev.balance, "overdue_days": ev.overdue_days, "recommended": ev.recommended,
        "created_at": c.created_at, "updated_at": c.updated_at,
    }


def list_cases(db: Session, user: User, status: str | None = None, q: str | None = None,
               owner: str | None = None) -> list[dict]:
    stmt = (select(DebtCase).join(Invoice, Invoice.id == DebtCase.invoice_id)
            .join(Contract, Contract.id == Invoice.contract_id).join(Customer, Customer.id == Contract.customer_id)
            .order_by(DebtCase.code))
    if user.role != "admin":
        stmt = stmt.where(DebtCase.owner_id == user.id)
    if status:
        stmt = stmt.where(DebtCase.status == status)
    if owner:
        stmt = stmt.where(DebtCase.owner_id == owner)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(DebtCase.code.ilike(like), Customer.name.ilike(like), Customer.code.ilike(like),
                              Invoice.invoice_no.ilike(like)))
    return [_case_row(db, c) for c in db.scalars(stmt)]


def _dt(v):
    from datetime import datetime
    return v if isinstance(v, datetime) else datetime.fromisoformat(str(v)[:26])


def _remote_proposals(case_id: str) -> dict:
    """Đề xuất + phê duyệt của hồ sơ từ approval-service (D15 M3). Không với tới ⇒ rỗng (chi tiết vẫn xem được)."""
    from app.services import remote
    from app.services.errors import ServiceError

    try:
        return remote.approval().by_case(case_id)
    except ServiceError:
        return {"proposals": [], "approvals": []}


def _remote_requests(case_id: str) -> list[dict]:
    from app.services import remote
    from app.services.errors import ServiceError

    try:
        return remote.payment().by_case(case_id)
    except ServiceError:
        return []


def get_case_detail(db: Session, user: User, ref: str) -> dict:
    c = get_case_for(db, user, ref)
    inv = db.get(Invoice, c.invoice_id)
    contract = db.get(Contract, inv.contract_id)
    customer = db.get(Customer, contract.customer_id)
    responses = list(db.scalars(select(CustomerResponse).where(CustomerResponse.case_id == c.id).order_by(CustomerResponse.received_at)))
    evidence = list(db.scalars(select(Evidence).where(Evidence.case_id == c.id).order_by(Evidence.created_at)))
    props = _remote_proposals(c.id)
    proposals, approvals = props["proposals"], props["approvals"]
    payments = list(db.scalars(select(Payment).where(Payment.invoice_id == inv.id).order_by(Payment.created_at)))
    agreements = list(db.scalars(select(Agreement).where(Agreement.invoice_id == inv.id)))
    disputes = list(db.scalars(select(Dispute).where(Dispute.invoice_id == inv.id)))
    reqs = _remote_requests(c.id)
    adjustments = list(db.scalars(select(Adjustment).where(Adjustment.invoice_id == inv.id)))
    ev = engine.evaluate(build_snapshot(db, inv.id))

    timeline = (
        [{"at": r.received_at, "kind": "response", "summary": f"Phản hồi khách ({r.channel}): {r.text}", "ref_id": r.id} for r in responses]
        + [{"at": e.created_at, "kind": "evidence", "summary": f"Chứng cứ {e.ref_type}: {e.note or e.ref_id or ''}", "ref_id": e.id} for e in evidence]
        + [{"at": _dt(p["created_at"]), "kind": "proposal", "summary": f"Đề xuất {p['type']} ({p['status']})", "ref_id": p["id"]}
           for p in proposals]
        + [{"at": _dt(a["decided_at"]), "kind": "approval", "summary": f"Quyết định {a['decision']}", "ref_id": a["id"]}
           for a in approvals]
        + [{"at": _dt(r["created_at"]), "kind": "payment_request", "summary": f"Yêu cầu thanh toán {r['provider_ref']} ({r['status']})",
            "ref_id": r["id"]} for r in reqs]
        + [{"at": p.created_at, "kind": "payment", "summary": f"Giao dịch {p.provider} {p.status}", "ref_id": p.id} for p in payments]
    )
    timeline.sort(key=lambda t: t["at"])
    owner = db.get(User, c.owner_id)
    return {
        "case": c, "owner": owner, "invoice": inv, "contract": contract, "customer": customer,
        "payments": payments, "adjustments": adjustments, "agreements": agreements, "disputes": disputes,
        "responses": responses, "evidence": evidence, "proposals": proposals, "payment_requests": reqs,
        "evaluation": asdict(ev), "timeline": timeline,
    }


def check_rules(db: Session, user: User, ref: str, action: str | None = None, amount: int | None = None,
                as_of: date | None = None) -> dict:
    """Công cụ cho agent/route: evaluation (+ RuleResult nếu có action) của case."""
    c = get_case_for(db, user, ref)
    snap = build_snapshot(db, c.invoice_id, as_of)
    out = {"case_id": c.id, "case_code": c.code, "evaluation": asdict(engine.evaluate(snap)), "rule_result": None}
    if action:
        out["rule_result"] = engine.check_action(snap, action, amount).as_dict()
    return out


def add_response(db: Session, user: User, ref: str, text: str, channel: str, claims_paid: bool = False) -> CustomerResponse:
    c = get_case_for(db, user, ref)
    if not text.strip():
        raise Invalid("Nội dung phản hồi không được rỗng.")
    if channel not in CHANNELS:
        raise Invalid("Kênh phải là email, phone hoặc portal.")
    r = CustomerResponse(case_id=c.id, text=text.strip(), channel=channel, claims_paid=claims_paid, received_at=utcnow())
    db.add(r)
    db.flush()
    rag_events.response_source(db, r)   # Graph RAG §8.2: kg-rag tách đoạn phản hồi (sự kiện, cùng giao dịch — D15 M2)
    audit.log(db, user, "add_response", "debt_case", c.id, after={"response_id": r.id, "claims_paid": claims_paid})
    db.commit()
    return r


INTENT_SOURCES = ("staff", "agent", "keyword")


def _norm_quote(s: str) -> str:
    return " ".join((s or "").split()).casefold()


def set_response_intents(db: Session, user: User, ref: str, response_id: str, intents: list[str],
                         quotes: list[dict] | None, source: str, *, run_id: str | None = None) -> CustomerResponse:
    """D14: ghi ý định khách rút từ phản hồi. Kiểm bằng CODE:
    - ý định thuộc `engine.INTENTS`; phản hồi thuộc hồ sơ (staff chỉ hồ sơ mình — get_case_for);
    - nguồn agent/keyword: MỖI ý định phải có `quote` là đoạn NGUYÊN VĂN có trong phản hồi (chống bịa);
    - ý định do staff đặt không bị agent/keyword ghi đè (người có thẩm quyền đứng trên máy).
    Ý định chỉ là LỜI KHÁCH: Rule Engine dùng để chọn hướng thận trọng, không bao giờ để thu/đổi tiền."""
    from app.rules.engine import INTENTS

    c = get_case_for(db, user, ref)
    r = db.get(CustomerResponse, response_id)
    if r is None or r.case_id != c.id:
        raise Invalid("Phản hồi không thuộc hồ sơ này.")
    if source not in INTENT_SOURCES:
        raise Invalid("Nguồn ý định không hợp lệ.")
    clean = list(dict.fromkeys(intents or []))
    bad = [i for i in clean if i not in INTENTS]
    if bad:
        raise Invalid(f"Ý định không hợp lệ: {', '.join(bad)}. Hợp lệ: {', '.join(INTENTS)}.")
    qs: list[dict] = []
    if source != "staff":
        if r.intent_source == "staff":
            raise Conflict("Ý định của phản hồi này do nhân viên đặt; agent không được ghi đè.")
        by_intent = {q.get("intent"): q.get("quote") for q in (quotes or []) if isinstance(q, dict)}
        body = _norm_quote(r.text)
        for i in clean:
            q = by_intent.get(i)
            if not q or len(_norm_quote(q)) < 3 or _norm_quote(q) not in body:
                raise Invalid(f"Ý định '{i}' thiếu trích dẫn nguyên văn có trong phản hồi.")
            qs.append({"intent": i, "quote": q})
    before = {"intents": r.intents, "source": r.intent_source}
    r.intents, r.intent_quotes, r.intent_source, r.intent_by, r.intent_at = clean, qs or None, source, user.id, utcnow()
    audit.log(db, user, "set_intents", "customer_response", r.id, before=before,
              after={"intents": clean, "source": source, "run_id": run_id})
    db.commit()
    return r


def latest_response(db: Session, case_id: str) -> CustomerResponse | None:
    return db.scalar(select(CustomerResponse).where(CustomerResponse.case_id == case_id)
                     .order_by(CustomerResponse.received_at.desc(), CustomerResponse.id.desc()).limit(1))


def add_evidence(db: Session, user: User, ref: str, ref_type: str, ref_id: str | None = None,
                 source: str | None = None, note: str | None = None) -> Evidence:
    c = get_case_for(db, user, ref)
    if ref_type not in EVIDENCE_TYPES:
        raise Invalid("Loại chứng cứ phải là payment, contract, document hoặc note.")
    e = Evidence(case_id=c.id, ref_type=ref_type, ref_id=ref_id, source=source, note=note)
    db.add(e)
    db.flush()
    audit.log(db, user, "add_evidence", "debt_case", c.id, after={"evidence_id": e.id, "ref_type": ref_type})
    db.commit()
    return e


def set_case_status(db: Session, user: User | None, case: DebtCase, new_status: str, action: str = "status_change") -> None:
    """Đổi trạng thái theo §1.1 (KHÔNG commit; caller commit). Sai ⇒ Conflict (409)."""
    try:
        assert_transition("case", case.status, new_status)
    except InvalidTransition as e:
        raise Conflict(f"Không thể chuyển hồ sơ {case.code} từ {case.status} sang {new_status}.") from e
    before = case.status
    case.status = new_status
    case.updated_at = utcnow()
    audit.log(db, user, action, "debt_case", case.id, before={"status": before}, after={"status": new_status})


def advance_case(db: Session, user: User, case: DebtCase, target: str) -> None:
    """Đi tới `target` (PROPOSED/IN_PAYMENT) qua INVESTIGATING nếu cần; không làm gì nếu đã ở/đi quá."""
    if case.status == target:
        return
    if not can_transition("case", case.status, target):
        if case.status in ("NEW", "WAITING_EVIDENCE", "DISPUTED", "EXTENDED") and target in ("PROPOSED",):
            set_case_status(db, user, case, "INVESTIGATING")
        else:
            return
    set_case_status(db, user, case, target)


def change_status(db: Session, user: User, ref: str, new_status: str) -> DebtCase:
    c = get_case_for(db, user, ref)
    set_case_status(db, user, c, new_status)
    db.commit()
    return c


def load_case(db: Session, user: User, ref: str) -> dict:
    """Tóm tắt cho agent: case, invoice, customer, owner, status (không có dữ liệu ghi)."""
    c = get_case_for(db, user, ref)
    inv = db.get(Invoice, c.invoice_id)
    cust = db.get(Customer, db.get(Contract, inv.contract_id).customer_id)
    owner = db.get(User, c.owner_id)
    return {"case_id": c.id, "code": c.code, "status": c.status, "priority": c.priority,
            "invoice": {"id": inv.id, "invoice_no": inv.invoice_no, "amount": inv.amount, "due_date": inv.due_date.isoformat(),
                        "currency": inv.currency},
            "customer": {"code": cust.code, "name": cust.name},
            "owner": {"id": owner.id, "full_name": owner.full_name}}


def inspect_timeline(db: Session, user: User, ref: str) -> dict:
    """Phản hồi khách (DỮ LIỆU KHÔNG ĐÁNG TIN), chứng cứ, đề xuất cũ."""
    c = get_case_for(db, user, ref)
    rs = db.scalars(select(CustomerResponse).where(CustomerResponse.case_id == c.id).order_by(CustomerResponse.received_at))
    es = db.scalars(select(Evidence).where(Evidence.case_id == c.id).order_by(Evidence.created_at))
    ps = _remote_proposals(c.id)["proposals"]
    return {
        "responses": [{"id": r.id, "text": r.text, "channel": r.channel, "claims_paid": r.claims_paid,
                       "received_at": r.received_at.isoformat(), "intents": r.intents, "intent_source": r.intent_source}
                      for r in rs],
        "evidence": [{"id": e.id, "ref_type": e.ref_type, "ref_id": e.ref_id, "source": e.source, "note": e.note} for e in es],
        "proposals": [{"id": p["id"], "type": p["type"], "amount": p["amount"], "status": p["status"]} for p in ps],
    }
