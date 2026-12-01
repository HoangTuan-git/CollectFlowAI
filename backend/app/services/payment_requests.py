"""Phát hành yêu cầu thanh toán (mock) + callback idempotent. Agent KHÔNG có đường vào module này."""
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Approval, DebtCase, Invoice, Payment, PaymentRequest, Proposal, User, utcnow
from app.rules import engine
from app.rules.transitions import InvalidTransition, assert_transition
from app.services import audit, remote
from app.services.access import get_case_for, get_invoice_for
from app.services.cases import advance_case, set_case_status
from app.services.errors import Conflict, Invalid, NotFound
from app.services.snapshots import build_snapshot

OPEN_STATUSES = ("ISSUED", "PENDING")


def _case_of_invoice(db: Session, invoice_id: str) -> DebtCase | None:
    return db.scalar(select(DebtCase).where(DebtCase.invoice_id == invoice_id)
                     .order_by((DebtCase.status.in_(("RESOLVED", "CLOSED"))).asc(), DebtCase.created_at.desc()).limit(1))


def issue(db: Session, user: User, proposal_id: str) -> PaymentRequest:
    p = db.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Không tìm thấy đề xuất.")
    case = get_case_for(db, user, p.case_id)
    if p.status != "APPROVED":
        raise Conflict(f"Chỉ đề xuất đã duyệt (APPROVED) mới phát hành yêu cầu thanh toán; hiện là {p.status}.")
    if p.type != "collect_remaining":
        raise Conflict("Chỉ đề xuất collect_remaining mới phát hành yêu cầu thanh toán.")
    # Khoá hàng hóa đơn (Postgres) để hai lần phát hành đồng thời tuần tự hóa; SQLite bỏ qua.
    db.execute(select(Invoice.id).where(Invoice.id == case.invoice_id).with_for_update())
    if db.scalar(select(PaymentRequest.id).where(PaymentRequest.invoice_id == case.invoice_id,
                                                 PaymentRequest.status.in_(OPEN_STATUSES)).limit(1)):
        audit.log(db, user, "issue_blocked", "payment_request", None, after={"proposal_id": p.id, "reason": "đã có yêu cầu mở"})
        db.commit()
        raise Conflict("Hóa đơn này đã có yêu cầu thanh toán đang mở (ISSUED/PENDING).")
    # Rule Engine gọi lại lúc phát hành, với đúng người đã duyệt
    approval = db.scalar(select(Approval).where(Approval.proposal_id == p.id, Approval.decision == "APPROVED")
                         .order_by(Approval.decided_at.desc()).limit(1))
    if approval is None:
        raise Conflict("Đề xuất chưa có bản ghi phê duyệt.")
    role, limit = remote.fresh_approver(approval.approver_id)   # vai trò + hạn mức TƯƠI của người đã duyệt (D15)
    rr = engine.check_approval(build_snapshot(db, case.invoice_id), p.type, p.amount, role, limit)
    if rr.status == engine.BLOCK:
        audit.log(db, user, "issue_blocked", "payment_request", None, after={"proposal_id": p.id, **rr.as_dict()})
        db.commit()
        raise Conflict("Rule Engine chặn phát hành: " + " ".join(rr.reasons))
    req = PaymentRequest(invoice_id=case.invoice_id, proposal_id=p.id, amount=int(p.amount), status="ISSUED",
                         provider_ref=f"MOCK-{uuid.uuid4().hex[:8]}", issued_by=user.id)
    db.add(req)
    try:
        db.flush()
    except IntegrityError:  # đua điều kiện: chỉ mục duy nhất từng phần chặn request mở thứ hai
        db.rollback()
        audit.log(db, user, "issue_blocked", "payment_request", None, after={"proposal_id": p.id, "reason": "đua điều kiện"})
        db.commit()
        raise Conflict("Hóa đơn này đã có yêu cầu thanh toán đang mở (ISSUED/PENDING).")
    audit.log(db, user, "issue", "payment_request", req.id, after={"proposal_id": p.id, "amount": req.amount,
                                                                    "provider_ref": req.provider_ref})
    advance_case(db, user, case, "IN_PAYMENT")
    db.commit()
    return req


def list_requests(db: Session, user: User) -> list[PaymentRequest]:
    stmt = select(PaymentRequest).order_by(PaymentRequest.created_at.desc())
    if user.role != "admin":
        stmt = stmt.join(DebtCase, DebtCase.invoice_id == PaymentRequest.invoice_id).where(DebtCase.owner_id == user.id)
    return list(db.scalars(stmt))


def get_request(db: Session, user: User, request_id: str) -> PaymentRequest:
    req = db.get(PaymentRequest, request_id)
    if req is None:
        raise NotFound("Không tìm thấy yêu cầu thanh toán.")
    get_invoice_for(db, user, req.invoice_id)
    return req


def _move(req: PaymentRequest, new: str) -> None:
    try:
        assert_transition("payment_request", req.status, new)
    except InvalidTransition as e:
        raise Conflict(f"Yêu cầu {req.provider_ref} đang ở {req.status}, không thể chuyển sang {new}.") from e
    req.status = new


def _result(db: Session, req: PaymentRequest, payment: Payment | None, idempotent: bool) -> dict:
    case = _case_of_invoice(db, req.invoice_id)
    bal = engine.evaluate(build_snapshot(db, req.invoice_id)).balance
    return {"provider_ref": req.provider_ref, "request_status": req.status, "payment_id": payment.id if payment else None,
            "payment_status": payment.status if payment else None, "idempotent": idempotent,
            "case_status": case.status if case else None, "balance": bal}


def mock_callback(db: Session, user: User, provider_ref: str, result: str) -> dict:
    """Idempotent theo provider_ref (TC-09): SUCCESS lần 2 không tạo payment thứ hai, trả kết quả cũ."""
    if result not in ("SUCCESS", "FAILED", "PENDING"):
        raise Invalid("result phải là SUCCESS, FAILED hoặc PENDING.")
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.provider_ref == provider_ref))
    if req is None:
        raise NotFound("Không tìm thấy yêu cầu thanh toán với provider_ref này.")
    get_invoice_for(db, user, req.invoice_id)
    existing = db.scalar(select(Payment).where(Payment.provider == "momo_mock", Payment.provider_ref == req.provider_ref))

    target = {"SUCCESS": "SUCCEEDED", "FAILED": "FAILED", "PENDING": "PENDING"}[result]
    if req.status == target:  # lặp lại cùng kết quả ⇒ trả kết quả cũ, không đổi gì
        audit.log(db, user, "callback_duplicate", "payment_request", req.id, after={"result": result})
        db.commit()
        return _result(db, req, existing, True)
    if req.status == "SUCCEEDED":  # đã thành công rồi, callback mâu thuẫn ⇒ giữ kết quả cũ
        audit.log(db, user, "callback_ignored", "payment_request", req.id, after={"result": result})
        db.commit()
        return _result(db, req, existing, True)

    before = req.status
    case = _case_of_invoice(db, req.invoice_id)
    payment = existing
    if result == "PENDING":
        _move(req, "PENDING")
    elif result == "FAILED":
        if req.status == "ISSUED":
            _move(req, "PENDING")
        _move(req, "FAILED")
        if case and case.status == "IN_PAYMENT":
            set_case_status(db, user, case, "INVESTIGATING")
    else:
        if req.status == "ISSUED":
            _move(req, "PENDING")
        _move(req, "SUCCEEDED")
        if payment is None:
            payment = Payment(invoice_id=req.invoice_id, provider="momo_mock", provider_ref=req.provider_ref,
                              amount=req.amount, status="SUCCESS", verified_at=utcnow())
            db.add(payment)
            db.flush()
        if case and case.status == "IN_PAYMENT" and engine.evaluate(build_snapshot(db, req.invoice_id)).balance == 0:
            set_case_status(db, user, case, "RESOLVED")
    audit.log(db, user, "callback", "payment_request", req.id, before={"status": before},
              after={"status": req.status, "result": result, "payment_id": payment.id if payment else None})
    db.commit()
    return _result(db, req, payment, False)
