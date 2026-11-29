"""Kiểm quyền dùng chung: staff chỉ thấy case có owner_id = mình (không thấy ⇒ 404)."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import DebtCase, Invoice, User
from app.services import audit
from app.services.errors import NotFound


def require_admin(db: Session, user: User, entity: str, what: str = "") -> None:
    if user.role != "admin":
        audit.deny_and_raise(db, user, entity, None, f"Chỉ quản trị viên được thực hiện{(': ' + what) if what else ''}.")


def get_case_for(db: Session, user: User, ref: str) -> DebtCase:
    """ref = id hoặc mã CF-xxxx. Staff không phải chủ case ⇒ ghi audit rồi NotFound (404)."""
    case = db.scalar(select(DebtCase).where(or_(DebtCase.id == ref, DebtCase.code == ref)))
    if case is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    if user.role != "admin" and case.owner_id != user.id:
        audit.deny(db, user, "debt_case", case.id, "Truy cập hồ sơ của người khác.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy hồ sơ.")
    return case


def get_invoice_for(db: Session, user: User, invoice_id: str) -> Invoice:
    """Staff chỉ truy cập hóa đơn mà mình sở hữu một case trên đó."""
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    if user.role != "admin":
        owned = db.scalar(select(DebtCase.id).where(DebtCase.invoice_id == invoice_id, DebtCase.owner_id == user.id).limit(1))
        if owned is None:
            audit.deny(db, user, "invoice", invoice_id, "Truy cập hóa đơn của người khác.", action="forbidden_case_access")
            raise NotFound("Không tìm thấy hóa đơn.")
    return inv
