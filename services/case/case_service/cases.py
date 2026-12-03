"""Hồ sơ nợ: danh sách, chi tiết, phản hồi (+ ý định D14), chứng cứ, đổi trạng thái, chạy Rule Engine.
Chuyển từ monolith app/services/cases.py (D15 M4). Tiền/quá hạn/khuyến nghị HỎI ledger (B2, B3); khách + hợp đồng hỏi
customer-service; phạm vi hồ sơ kiểm Ở ĐÂY trước khi hỏi ai (B8)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, Invalid, ServiceError
from collectflow_common.roles import FINANCE_ROLES, sees_all
from case_service import audit, rag_events, remote
from case_service.access import get_case_for, get_case_for_write
from case_service.models import CustomerResponse, DebtCase, Evidence, OutgoingLetter, User, utcnow
from case_service.transitions import InvalidTransition, assert_transition, can_transition

CHANNELS = ("email", "phone", "portal")
EVIDENCE_TYPES = ("payment", "contract", "document", "note")
INTENT_SOURCES = ("staff", "agent", "keyword")


def _d(v):
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def _dt(v):
    return v if isinstance(v, datetime) else datetime.fromisoformat(str(v)[:26])


def _customers(contract_ids: list[str]) -> tuple[dict, dict]:
    """(contracts theo id, customers theo id) từ customer-service."""
    if not contract_ids:
        return {}, {}
    r = remote.customer().lookup(contract_ids=sorted(set(contract_ids)))
    return {c["id"]: c for c in r["contracts"]}, {c["id"]: c for c in r["customers"]}


def _rows(db: Session, cases: list[DebtCase]) -> list[dict]:
    if not cases:
        return []
    ev = remote.ledger().evaluate([c.invoice_id for c in cases])
    cons, cuss = _customers([c.contract_id or ev[c.invoice_id]["invoice"]["contract_id"] for c in cases])
    owners = {u.id: u for u in db.scalars(select(User).where(User.id.in_({c.owner_id for c in cases})))}
    out = []
    for c in cases:
        e = ev[c.invoice_id]
        inv, x = e["invoice"], e["evaluation"]
        con = cons.get(c.contract_id or inv["contract_id"], {})
        cus = cuss.get(con.get("customer_id"), {})
        o = owners.get(c.owner_id)
        out.append({"id": c.id, "code": c.code, "status": c.status, "priority": c.priority, "owner_id": c.owner_id,
                    "owner_name": o.full_name if o else None, "customer_code": cus.get("code"),
                    "customer_name": cus.get("name"), "invoice_no": inv["invoice_no"], "invoice_amount": inv["amount"],
                    "due_date": _d(inv["due_date"]), "balance": x["balance"], "overdue_days": x["overdue_days"],
                    "recommended": x["recommended"], "created_at": c.created_at, "updated_at": c.updated_at})
    return out


def list_cases(db: Session, user: User, status: str | None = None, q: str | None = None,
               owner: str | None = None) -> list[dict]:
    stmt = select(DebtCase).order_by(DebtCase.code)
    if not sees_all(user.role):                     # admin (chỉ đọc) + Kế toán trưởng thấy mọi hồ sơ
        stmt = stmt.where(DebtCase.owner_id == user.id)
    if status:
        stmt = stmt.where(DebtCase.status == status)
    if owner:
        stmt = stmt.where(DebtCase.owner_id == owner)
    rows = _rows(db, list(db.scalars(stmt)))
    if q:
        needle = q.strip().casefold()
        rows = [r for r in rows if any(needle in str(r.get(k) or "").casefold()
                                       for k in ("code", "customer_name", "customer_code", "invoice_no"))]
    return rows


def _remote_proposals(case_id: str) -> dict:
    try:
        return remote.get("approval").by_case(case_id)
    except ServiceError:
        return {"proposals": [], "approvals": []}


def _remote_requests(case_id: str) -> list[dict]:
    try:
        return remote.get("payment").by_case(case_id)
    except ServiceError:
        return []


def get_case_detail(db: Session, user: User, ref: str) -> dict:
    c = get_case_for(db, user, ref)
    led = remote.ledger().detail(c.invoice_id)
    inv = led["invoice"]
    cons, cuss = _customers([c.contract_id or inv["contract_id"]])
    contract = cons[c.contract_id or inv["contract_id"]]
    customer = cuss[contract["customer_id"]]
    responses = list(db.scalars(select(CustomerResponse).where(CustomerResponse.case_id == c.id)
                                .order_by(CustomerResponse.received_at)))
    evidence = list(db.scalars(select(Evidence).where(Evidence.case_id == c.id).order_by(Evidence.created_at)))
    props = _remote_proposals(c.id)
    proposals, approvals = props["proposals"], props["approvals"]
    reqs = _remote_requests(c.id)
    payments = led["payments"]
    timeline = (
        [{"at": r.received_at, "kind": "response", "summary": f"Phản hồi khách ({r.channel}): {r.text}", "ref_id": r.id}
         for r in responses]
        + [{"at": e.created_at, "kind": "evidence", "summary": f"Chứng cứ {e.ref_type}: {e.note or e.ref_id or ''}",
            "ref_id": e.id} for e in evidence]
        + [{"at": _dt(p["created_at"]), "kind": "proposal", "summary": f"Đề xuất {p['type']} ({p['status']})",
            "ref_id": p["id"]} for p in proposals]
        + [{"at": _dt(a["decided_at"]), "kind": "approval", "summary": f"Quyết định {a['decision']}", "ref_id": a["id"]}
           for a in approvals]
        + [{"at": _dt(r["created_at"]), "kind": "payment_request",
            "summary": f"Yêu cầu thanh toán {r['provider_ref']} ({r['status']})", "ref_id": r["id"]} for r in reqs]
        + [{"at": _dt(p["created_at"]), "kind": "payment", "summary": f"Giao dịch {p['provider']} {p['status']}",
            "ref_id": p["id"]} for p in payments]
        + [{"at": x.approved_at, "kind": "letter", "summary": f"Thư gửi khách: {x.subject} ({x.status})", "ref_id": x.id}
           for x in db.scalars(select(OutgoingLetter).where(OutgoingLetter.case_id == c.id))]
    )
    timeline.sort(key=lambda t: t["at"])
    owner = db.get(User, c.owner_id)
    return {
        "case": c, "owner": owner or {"id": c.owner_id, "full_name": "", "email": ""}, "invoice": inv,
        "contract": contract, "customer": customer, "payments": payments, "adjustments": led["adjustments"],
        "agreements": led["agreements"], "disputes": led["disputes"], "responses": responses, "evidence": evidence,
        "proposals": proposals, "payment_requests": reqs, "evaluation": led["evaluation"], "timeline": timeline,
    }


def check_rules(db: Session, user: User, ref: str, action: str | None = None, amount: int | None = None,
                as_of: date | None = None) -> dict:
    """Công cụ cho agent/route: evaluation (+ RuleResult nếu có action) — Rule Engine của ledger (B3)."""
    c = get_case_for(db, user, ref)
    r = remote.ledger().check(c.invoice_id, action, amount, as_of)
    return {"case_id": c.id, "case_code": c.code, "evaluation": r["evaluation"], "rule_result": r.get("rule_result")}


def add_response(db: Session, user: User, ref: str, text: str, channel: str, claims_paid: bool = False) -> CustomerResponse:
    c = get_case_for_write(db, user, ref, "ghi phản hồi khách")
    if not text.strip():
        raise Invalid("Nội dung phản hồi không được rỗng.")
    if channel not in CHANNELS:
        raise Invalid("Kênh phải là email, phone hoặc portal.")
    r = CustomerResponse(case_id=c.id, text=text.strip(), channel=channel, claims_paid=claims_paid, received_at=utcnow())
    db.add(r)
    db.flush()
    rag_events.response_source(db, r)
    audit.log(db, user, "add_response", "debt_case", c.id, after={"response_id": r.id, "claims_paid": claims_paid})
    db.commit()
    return r


def add_portal_response(db: Session, case_id: str, text: str, request_ref: str | None = None) -> dict:
    """Đặc tả bản nộp P2: khách gửi phản hồi từ cổng xác minh tầng 2 (đã qua mã + OTP). Lưu kênh `portal`, KHÔNG BAO GIỜ
    tự đánh dấu "đã trả" (claims_paid=False — lời khách không phải tiền), KHÔNG kích hoạt agent: nhân viên xem rồi mới xử lý.
    Gọi từ payment-service (scope case:portal) sau khi token tầng 2 đã kiểm — không có người dùng nội bộ."""
    c = db.get(DebtCase, case_id)
    if c is None:
        raise Invalid("Không tìm thấy hồ sơ.")
    if not (text or "").strip():
        raise Invalid("Nội dung phản hồi không được rỗng.")
    r = CustomerResponse(case_id=c.id, text=text.strip()[:2000], channel="portal", claims_paid=False, received_at=utcnow())
    db.add(r)
    db.flush()
    rag_events.response_source(db, r)
    audit.log(db, None, "portal_response", "debt_case", c.id, after={"response_id": r.id, "request_ref": request_ref})
    db.commit()
    return {"response_id": r.id, "case_code": c.code, "channel": "portal", "received_at": r.received_at.isoformat()}


def _norm_quote(s: str) -> str:
    return " ".join((s or "").split()).casefold()


def _intents() -> tuple[str, ...]:
    from case_service import rules_meta
    return tuple(rules_meta.get()["intents"])


def set_response_intents(db: Session, user: User, ref: str, response_id: str, intents: list[str],
                         quotes: list[dict] | None, source: str, *, run_id: str | None = None) -> CustomerResponse:
    """D14: ghi ý định khách. Kiểm bằng CODE: ý định thuộc danh mục của Rule Engine; nguồn agent/keyword phải có trích
    NGUYÊN VĂN cho từng ý định; ý định do staff đặt không bị agent/keyword ghi đè. Ý định chỉ là LỜI KHÁCH."""
    c = get_case_for_write(db, user, ref, "ghi ý định phản hồi")
    r = db.get(CustomerResponse, response_id)
    if r is None or r.case_id != c.id:
        raise Invalid("Phản hồi không thuộc hồ sơ này.")
    if source not in INTENT_SOURCES:
        raise Invalid("Nguồn ý định không hợp lệ.")
    valid = _intents()
    clean = list(dict.fromkeys(intents or []))
    bad = [i for i in clean if i not in valid]
    if bad:
        raise Invalid(f"Ý định không hợp lệ: {', '.join(bad)}. Hợp lệ: {', '.join(valid)}.")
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


def latest_for_invoices(db: Session, invoice_ids: list[str]) -> dict[str, dict | None]:
    """Cho snapshot Rule Engine của ledger (D14, docs/08 §3): phản hồi GẦN NHẤT trên mọi hồ sơ của hoá đơn."""
    out: dict[str, dict | None] = {i: None for i in invoice_ids}
    if not invoice_ids:
        return out
    rows = db.execute(select(DebtCase.invoice_id, CustomerResponse).join(DebtCase, DebtCase.id == CustomerResponse.case_id)
                      .where(DebtCase.invoice_id.in_(invoice_ids))
                      .order_by(CustomerResponse.received_at.desc(), CustomerResponse.id.desc())).all()
    for inv_id, r in rows:
        if out.get(inv_id) is None:
            out[inv_id] = {"id": r.id, "received_at": r.received_at.isoformat(), "claims_paid": bool(r.claims_paid),
                           "intents": list(r.intents or [])}
    return out


def add_evidence(db: Session, user: User, ref: str, ref_type: str, ref_id: str | None = None,
                 source: str | None = None, note: str | None = None) -> Evidence:
    c = get_case_for_write(db, user, ref, "ghi chứng cứ")
    if ref_type not in EVIDENCE_TYPES:
        raise Invalid("Loại chứng cứ phải là payment, contract, document hoặc note.")
    e = Evidence(case_id=c.id, ref_type=ref_type, ref_id=ref_id, source=source, note=note)
    db.add(e)
    db.flush()
    audit.log(db, user, "add_evidence", "debt_case", c.id, after={"evidence_id": e.id, "ref_type": ref_type})
    db.commit()
    return e


def set_case_status(db: Session, user, case: DebtCase, new_status: str, action: str = "status_change") -> None:
    """Đổi trạng thái theo §1.1 (KHÔNG commit). Sai ⇒ Conflict (409)."""
    try:
        assert_transition(case.status, new_status)
    except InvalidTransition as e:
        raise Conflict(f"Không thể chuyển hồ sơ {case.code} từ {case.status} sang {new_status}.") from e
    before = case.status
    case.status = new_status
    case.updated_at = utcnow()
    audit.log(db, user, action, "debt_case", case.id, before={"status": before}, after={"status": new_status})


def advance_case(db: Session, user, case: DebtCase, target: str) -> None:
    """Đi tới `target` (PROPOSED/IN_PAYMENT) qua INVESTIGATING nếu cần; không làm gì nếu đã ở/đi quá."""
    if case.status == target:
        return
    if not can_transition(case.status, target):
        if case.status in ("NEW", "WAITING_EVIDENCE", "DISPUTED", "EXTENDED") and target in ("PROPOSED",):
            set_case_status(db, user, case, "INVESTIGATING")
        else:
            return
    set_case_status(db, user, case, target)


def payment_settled(db: Session, case: DebtCase | None) -> None:
    """Giao dịch đã ghi sổ (ledger) ⇒ hồ sơ IN_PAYMENT hết nợ thì RESOLVED. Số dư HỎI ledger (B2). Không commit."""
    if case and case.status == "IN_PAYMENT":
        bal = remote.ledger().evaluate([case.invoice_id])[case.invoice_id]["evaluation"]["balance"]
        if bal == 0:
            set_case_status(db, None, case, "RESOLVED")


def payment_failed(db: Session, case: DebtCase | None) -> None:
    if case and case.status == "IN_PAYMENT":
        set_case_status(db, None, case, "INVESTIGATING")


def change_status(db: Session, user: User, ref: str, new_status: str) -> DebtCase:
    c = get_case_for_write(db, user, ref, "đổi trạng thái hồ sơ")
    set_case_status(db, user, c, new_status)
    db.commit()
    return c


def load_case(db: Session, user: User, ref: str) -> dict:
    c = get_case_for(db, user, ref)
    inv = remote.ledger().evaluate([c.invoice_id])[c.invoice_id]["invoice"]
    cons, cuss = _customers([c.contract_id or inv["contract_id"]])
    cus = cuss.get(cons.get(c.contract_id or inv["contract_id"], {}).get("customer_id"), {})
    owner = db.get(User, c.owner_id)
    return {"case_id": c.id, "code": c.code, "status": c.status, "priority": c.priority,
            "invoice": {"id": inv["id"], "invoice_no": inv["invoice_no"], "amount": inv["amount"],
                        "due_date": str(inv["due_date"])[:10], "currency": inv["currency"]},
            "customer": {"code": cus.get("code"), "name": cus.get("name")},
            "owner": {"id": c.owner_id, "full_name": owner.full_name if owner else ""}}


def inspect_timeline(db: Session, user: User, ref: str) -> dict:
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


# ---------- phân công: chuyển người phụ trách hồ sơ (03/12; K15: CHỈ Kế toán trưởng — phân công là nghiệp vụ)
ASSIGNABLE_ROLES = FINANCE_ROLES            # nhân viên tài chính / Kế toán trưởng; quản trị hệ thống không phụ trách hồ sơ


def reassign_cases(db: Session, user: User, case_ids: list[str], owner_id: str, reason: str | None = None) -> dict:
    """Chuyển MỘT hoặc NHIỀU hồ sơ sang người phụ trách khác. Chỉ Kế toán trưởng (K15). Người nhận phải có trong bản sao users, còn hoạt
    động, vai trò nghiệp vụ. Đổi `owner_id` ⇒ `before_flush` (graph.py) phát `case.scope_changed` cùng giao dịch ⇒ ledger,
    customer, đồ thị cập nhật phạm vi (người cũ hết thấy, người mới thấy). Mỗi hồ sơ một dòng nhật ký (trước/sau + lý do)."""
    from case_service.access import require_roles

    require_roles(db, user, "debt_case", "chuyển người phụ trách hồ sơ", "manager")
    target = db.get(User, owner_id)
    if target is None:
        raise Invalid("Không tìm thấy nhân viên nhận (có thể tài khoản mới chưa đồng bộ — thử lại sau vài giây).")
    if not target.active:
        raise Invalid("Nhân viên nhận đang bị khoá.")
    if target.role not in ASSIGNABLE_ROLES:
        raise Invalid("Chỉ giao hồ sơ cho nhân viên tài chính hoặc Kế toán trưởng.")
    ids = list(dict.fromkeys(i for i in case_ids if i))
    if not ids:
        raise Invalid("Chưa chọn hồ sơ nào.")
    if len(ids) > 500:
        raise Invalid("Mỗi lần chuyển tối đa 500 hồ sơ.")
    rows = list(db.scalars(select(DebtCase).where(DebtCase.id.in_(ids))))
    missing = len(ids) - len(rows)
    if missing:
        raise Invalid(f"Không tìm thấy {missing} hồ sơ trong danh sách.")
    moved: list[str] = []
    for c in rows:
        if c.owner_id == owner_id:
            continue
        before = c.owner_id
        c.owner_id = owner_id
        c.updated_at = utcnow()
        audit.log(db, user, "reassign", "debt_case", c.id, before={"owner_id": before},
                  after={"owner_id": owner_id, "ly_do": (reason or "").strip()[:300] or None})
        moved.append(c.code)
    db.commit()
    return {"moved": moved, "unchanged": len(rows) - len(moved), "owner_id": owner_id, "owner_name": target.full_name}
