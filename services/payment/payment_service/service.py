"""Phát hành yêu cầu thanh toán (mock) + callback idempotent — chuyển từ monolith app/services/payment_requests.py, giữ
thông điệp. Agent KHÔNG có đường vào service này (B1: không token/tool nào của agent gọi tới đây).

Phát hành (B4): đề xuất APPROVED + collect_remaining (approval-service) · vai trò + hạn mức TƯƠI của người đã duyệt
(identity) · Rule Engine `check_approval` trên snapshot MỚI (monolith/ledger — snapshot hỏi lại chính service này số
request đang mở) · chỉ mục duy nhất chặn request mở thứ hai kể cả khi đua. Service nào không trả lời ⇒ 503, không phát hành.
Callback SUCCESS: ghi request + sự kiện `settled` (cùng giao dịch) ⇒ gọi ĐỒNG BỘ sổ công nợ ghi giao dịch (idempotent);
lỗi ⇒ sự kiện hoàn tất về sau, trong lúc đó request SUCCEEDED-chưa-ack vẫn tính là "đang mở" (không phát hành trùng)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Conflict, Forbidden, Invalid, NotFound, ServiceError
from collectflow_common.roles import is_finance, sees_all
from payment_service import events, remote, verify
from payment_service.models import PaymentRequest

OPEN_STATUSES = ("ISSUED", "PENDING")
TRANSITIONS: dict[str, set[str]] = {   # máy trạng thái request (service này SỞ HỮU trạng thái request)
    "ISSUED": {"PENDING", "CANCELLED"},
    "PENDING": {"SUCCEEDED", "FAILED", "EXPIRED", "CANCELLED"},
    "SUCCEEDED": set(), "FAILED": set(), "EXPIRED": set(), "CANCELLED": set(),
}


def open_query(invoice_id: str):
    """Request đang mở của một hoá đơn: ISSUED/PENDING, CỘNG SUCCEEDED mà sổ chưa xác nhận đã ghi (ledger_ack)."""
    return select(PaymentRequest).where(PaymentRequest.invoice_id == invoice_id, or_(
        PaymentRequest.status.in_(OPEN_STATUSES),
        (PaymentRequest.status == "SUCCEEDED") & (PaymentRequest.ledger_ack.is_(False))))


def _move(r: PaymentRequest, new: str) -> None:
    if new not in TRANSITIONS.get(r.status, set()):
        raise Conflict(f"Yêu cầu {r.provider_ref} đang ở {r.status}, không thể chuyển sang {new}.")
    r.status = new


def fill_verify_info(req: PaymentRequest, user: Principal) -> bool:
    """Điền bù `invoice_no` + `approver_name_masked` (cổng xác minh công khai) cho request THIẾU — request phát hành trước
    khi có hai cột (chuyển từ monolith) hoặc do seed demo tạo. Nguồn y như lúc phát hành: số hoá đơn hỏi case (refs),
    người duyệt = bản ghi phê duyệt của approval ⇒ tên hỏi identity ⇒ CHE. Không đổi tiền/trạng thái. Trả True nếu đổi.
    Lỗi một nguồn ⇒ bỏ qua trường đó (lần sau chạy lại được). Bên gọi commit."""
    changed = False
    if not req.invoice_no:
        try:
            no = remote.get("core").resolve_case(user, req.case_id).get("invoice_no")
        except Exception:  # noqa: BLE001 — case tạm không trả lời: để lần sau
            no = None
        if no:
            req.invoice_no, changed = no, True
    if not req.approver_name_masked:
        try:
            approver = ((remote.get("approval").proposal(req.proposal_id) or {}).get("approved") or {}).get("approver_id")
            name = remote.fresh_approver(approver)[2] if approver else None
        except Exception:  # noqa: BLE001 — đề xuất/người duyệt không còn: để trống (trang xác minh hiện "—")
            name = None
        if name:
            req.approver_name_masked, changed = verify.mask_name(name), True
    return changed


def _require_finance(db: Session, user: Principal, role: str, what: str) -> None:
    """K15 tách biệt nhiệm vụ: quản trị HỆ THỐNG không phát hành yêu cầu thanh toán / không báo kết quả thanh toán."""
    if not is_finance(role):
        detail = f"Quản trị hệ thống không có quyền nghiệp vụ tài chính: {what}."
        events.audit(db, user.id, "forbidden", "payment_request", None, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)


def issue(db: Session, user: Principal, proposal_id: str) -> PaymentRequest:
    _require_finance(db, user, user.role, "phát hành yêu cầu thanh toán")
    _require_finance(db, user, remote.fresh_approver(user.id)[0], "phát hành yêu cầu thanh toán")   # vai trò TƯƠI
    p = remote.get("approval").proposal(proposal_id)                    # 404 nếu không có
    case = remote.get("core").resolve_case(user, p["case_id"])     # staff không phải chủ ⇒ 404 + audit
    if p["status"] != "APPROVED":
        raise Conflict(f"Chỉ đề xuất đã duyệt (APPROVED) mới phát hành yêu cầu thanh toán; hiện là {p['status']}.")
    if p["type"] != "collect_remaining":
        raise Conflict("Chỉ đề xuất collect_remaining mới phát hành yêu cầu thanh toán.")
    inv = p["invoice_id"]
    if db.scalar(open_query(inv).limit(1)):
        events.audit(db, user.id, "issue_blocked", "payment_request", None, after={"proposal_id": p["id"], "reason": "đã có yêu cầu mở"})
        db.commit()
        raise Conflict("Hóa đơn này đã có yêu cầu thanh toán đang mở (ISSUED/PENDING).")
    approved = p.get("approved") or {}
    if not approved.get("approver_id"):
        raise Conflict("Đề xuất chưa có bản ghi phê duyệt.")
    role, limit, approver_name = remote.fresh_approver(approved["approver_id"])   # vai trò + hạn mức TƯƠI của người đã duyệt
    rr = remote.get("core").check_approval(inv, p["type"], p["amount"], role, limit)   # Rule Engine lúc phát hành
    if rr["status"] == "BLOCK":
        events.audit(db, user.id, "issue_blocked", "payment_request", None, after={"proposal_id": p["id"], **rr})
        db.commit()
        raise Conflict("Rule Engine chặn phát hành: " + " ".join(rr["reasons"]))
    req = PaymentRequest(invoice_id=inv, case_id=p["case_id"], owner_id=(case.get("owners") or [None])[0],
                         proposal_id=p["id"], amount=int(p["amount"]), status="ISSUED",
                         provider_ref=f"MOCK-{uuid.uuid4().hex[:8]}", issued_by=user.id,
                         verify_code=verify.unique_code(db), approver_name_masked=verify.mask_name(approver_name),
                         invoice_no=p.get("invoice_no"))   # approval chưa trả invoice_no ⇒ null (xem cổng xác minh)
    db.add(req)
    try:
        db.flush()
    except IntegrityError:          # đua điều kiện: chỉ mục duy nhất từng phần chặn request mở thứ hai
        db.rollback()
        events.audit(db, user.id, "issue_blocked", "payment_request", None, after={"proposal_id": p["id"], "reason": "đua điều kiện"})
        db.commit()
        raise Conflict("Hóa đơn này đã có yêu cầu thanh toán đang mở (ISSUED/PENDING).")
    events.project(db, req)
    events.audit(db, user.id, "issue", "payment_request", req.id, after={"proposal_id": p["id"], "amount": req.amount,
                                                                        "provider_ref": req.provider_ref})
    db.commit()
    try:
        remote.get("core").advance_case(req.case_id, "IN_PAYMENT", user)
    except ServiceError:
        pass   # hồ sơ chuyển IN_PAYMENT là phụ; request đã phát hành hợp lệ (ghi nhận, không làm hỏng)
    return req


def list_requests(db: Session, user: Principal) -> list[PaymentRequest]:
    stmt = select(PaymentRequest).order_by(PaymentRequest.created_at.desc())
    if not sees_all(user.role):                                  # admin (chỉ đọc) + Kế toán trưởng xem tất cả
        stmt = stmt.where(PaymentRequest.case_id.in_(remote.get("core").scope(user.id).get("case_ids", [])))
    return list(db.scalars(stmt))


def get_request(db: Session, user: Principal, request_id: str) -> PaymentRequest:
    req = db.get(PaymentRequest, request_id)
    if req is None:
        raise NotFound("Không tìm thấy yêu cầu thanh toán.")
    remote.get("core").resolve_case(user, req.case_id)
    return req


def _record(db: Session, req: PaymentRequest, body: dict) -> dict | None:
    """Gọi sổ công nợ ghi giao dịch (đồng bộ, idempotent). Thành công ⇒ ledger_ack."""
    try:
        out = remote.get("core").record_payment(body)
    except ServiceError:
        return None
    req.ledger_ack, req.payment_id = True, out.get("payment_id")
    db.commit()
    return out


def mock_callback(db: Session, user: Principal, provider_ref: str, result: str) -> dict:
    """Idempotent theo provider_ref (TC-09): SUCCESS lần 2 không tạo giao dịch thứ hai, trả kết quả cũ."""
    _require_finance(db, user, user.role, "báo kết quả thanh toán (mock)")
    if result not in ("SUCCESS", "FAILED", "PENDING"):
        raise Invalid("result phải là SUCCESS, FAILED hoặc PENDING.")
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.provider_ref == provider_ref))
    if req is None:
        raise NotFound("Không tìm thấy yêu cầu thanh toán với provider_ref này.")
    remote.get("core").resolve_case(user, req.case_id)
    return apply_result(db, req, result, user.id)


def apply_result(db: Session, req: PaymentRequest, result: str, actor_id: str | None, channel: str = "callback") -> dict:
    """MỘT hiện thực xử lý kết quả MoMo Mock (callback của nhân viên VÀ trang thanh toán mock công khai): máy trạng thái,
    sự kiện settled/failed cùng giao dịch, ghi sổ ĐỒNG BỘ idempotent theo provider_ref (ledger_ack), báo case. Bên gọi
    đã kiểm quyền/phạm vi. `channel` chỉ để ghi audit (callback | public_mock_pay)."""
    if result not in ("SUCCESS", "FAILED", "PENDING"):
        raise Invalid("result phải là SUCCESS, FAILED hoặc PENDING.")
    target = {"SUCCESS": "SUCCEEDED", "FAILED": "FAILED", "PENDING": "PENDING"}[result]
    if req.status == target or req.status == "SUCCEEDED":
        events.audit(db, actor_id, "callback_duplicate" if req.status == target else "callback_ignored",
                     "payment_request", req.id, after={"result": result, "kenh": channel})
        db.commit()
        out = None
        if req.status == "SUCCEEDED" and not req.ledger_ack:     # lần trước chưa ghi được sổ ⇒ thử lại (idempotent)
            out = _record(db, req, {"request_id": req.id, "invoice_id": req.invoice_id, "case_id": req.case_id,
                                    "provider": "momo_mock", "provider_ref": req.provider_ref, "amount": req.amount,
                                    "verified_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()})
        return _result(req, out, True)
    before = req.status
    out = None
    if result == "PENDING":
        _move(req, "PENDING")
    elif result == "FAILED":
        if req.status == "ISSUED":
            _move(req, "PENDING")
        _move(req, "FAILED")
        body = events.failed(db, req)
    else:
        if req.status == "ISSUED":
            _move(req, "PENDING")
        _move(req, "SUCCEEDED")
        body = events.settled(db, req, datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
    events.audit(db, actor_id, "callback", "payment_request", req.id, before={"status": before},
                 after={"status": req.status, "result": result, "kenh": channel})
    events.project(db, req)
    db.commit()
    if result == "SUCCESS":
        out = _record(db, req, body)
    elif result == "FAILED":
        try:
            out = remote.get("core").request_failed(body)
        except ServiceError:
            out = None
    return _result(req, out, False)


def _result(req: PaymentRequest, ledger: dict | None, idempotent: bool) -> dict:
    ledger = ledger or {}
    return {"provider_ref": req.provider_ref, "request_status": req.status,
            "payment_id": ledger.get("payment_id", req.payment_id),
            "payment_status": "SUCCESS" if req.status == "SUCCEEDED" and req.ledger_ack else ledger.get("payment_status"),
            "idempotent": idempotent, "case_status": ledger.get("case_status"), "balance": ledger.get("balance"),
            "ledger_ack": req.ledger_ack}


def on_payment_recorded(db: Session, provider_ref: str, payment_id: str | None) -> None:
    """Sự kiện `payment.recorded` từ sổ công nợ ⇒ đánh dấu request đã được ghi (ledger_ack)."""
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.provider_ref == provider_ref))
    if req is not None and not req.ledger_ack:
        req.ledger_ack, req.payment_id = True, payment_id or req.payment_id
