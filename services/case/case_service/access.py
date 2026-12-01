"""Kiểm quyền dùng chung (B8 — case-service là cổng đọc theo phạm vi hồ sơ): staff chỉ thấy hồ sơ có owner_id = mình
(không thấy ⇒ audit + 404). Chuyển từ monolith app/services/access.py."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from collectflow_common.errors import NotFound
from case_service import audit
from case_service.models import DebtCase


def require_admin(db: Session, user, entity: str, what: str = "") -> None:
    if user.role != "admin":
        audit.deny_and_raise(db, user, entity, None, f"Chỉ quản trị viên được thực hiện{(': ' + what) if what else ''}.")


def get_case_for(db: Session, user, ref: str) -> DebtCase:
    """ref = id hoặc mã CF-/HS-. Staff không phải chủ ⇒ ghi audit rồi NotFound (404)."""
    case = db.scalar(select(DebtCase).where(or_(DebtCase.id == ref, DebtCase.code == ref)))
    if case is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    if user.role != "admin" and case.owner_id != user.id:
        audit.deny(db, user, "debt_case", case.id, "Truy cập hồ sơ của người khác.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy hồ sơ.")
    return case


def get_invoice_case_for(db: Session, user, invoice_id: str) -> None:
    """Staff chỉ truy cập hoá đơn mà mình sở hữu một hồ sơ trên đó (tool inspect_payments/agreements)."""
    if user.role == "admin":
        return                                  # admin thấy mọi hoá đơn (ledger trả 404 nếu không có)
    q = select(DebtCase.id).where(DebtCase.invoice_id == invoice_id)
    if db.scalar(q.limit(1)) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    if db.scalar(q.where(DebtCase.owner_id == user.id).limit(1)) is None:
        audit.deny(db, user, "invoice", invoice_id, "Truy cập hóa đơn của người khác.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy hóa đơn.")
