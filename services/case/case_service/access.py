"""Kiểm quyền dùng chung (B8 — case-service là cổng đọc theo phạm vi hồ sơ): staff chỉ thấy hồ sơ có owner_id = mình
(không thấy ⇒ audit + 404). Chuyển từ monolith app/services/access.py.

K15 — tách biệt nhiệm vụ: Kế toán trưởng (manager) + quản trị hệ thống (admin) THẤY mọi hồ sơ; admin CHỈ ĐỌC — mọi thao tác
GHI nghiệp vụ trên hồ sơ (phản hồi, ý định, chứng cứ, biên lai, trạng thái) đi qua `get_case_for_write` ⇒ admin 403 + audit."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from collectflow_common.errors import NotFound
from collectflow_common.roles import is_finance, sees_all
from case_service import audit
from case_service.models import DebtCase

_ROLE_NAMES = {"admin": "quản trị hệ thống", "manager": "Kế toán trưởng", "finance_staff": "nhân viên tài chính"}


def require_roles(db: Session, user, entity: str, what: str, *roles: str) -> None:
    if user.role not in roles:
        who = " hoặc ".join(_ROLE_NAMES.get(r, r) for r in roles)
        audit.deny_and_raise(db, user, entity, None, f"Chỉ {who} được thực hiện{(': ' + what) if what else ''}.")


def require_admin(db: Session, user, entity: str, what: str = "") -> None:
    """Quản trị HỆ THỐNG (trạng thái hệ thống, cấu hình)."""
    require_roles(db, user, entity, what, "admin")


def require_finance(db: Session, user, entity: str, what: str, entity_id: str | None = None) -> None:
    """Nghiệp vụ tài chính: chỉ nhân viên tài chính / Kế toán trưởng — quản trị hệ thống bị chặn (403 + audit)."""
    if not is_finance(user.role):
        audit.deny_and_raise(db, user, entity, entity_id,
                             f"Quản trị hệ thống không có quyền nghiệp vụ tài chính: {what}.")


def get_case_for_write(db: Session, user, ref: str, what: str) -> DebtCase:
    """Như get_case_for nhưng cho thao tác GHI nghiệp vụ: admin ⇒ 403 + audit (trước cả khi tra hồ sơ)."""
    require_finance(db, user, "debt_case", what)
    return get_case_for(db, user, ref)


def get_case_for(db: Session, user, ref: str) -> DebtCase:
    """ref = id hoặc mã CF-/HS-. Staff không phải chủ ⇒ ghi audit rồi NotFound (404)."""
    case = db.scalar(select(DebtCase).where(or_(DebtCase.id == ref, DebtCase.code == ref)))
    if case is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    if not sees_all(user.role) and case.owner_id != user.id:
        audit.deny(db, user, "debt_case", case.id, "Truy cập hồ sơ của người khác.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy hồ sơ.")
    return case


def get_invoice_case_for(db: Session, user, invoice_id: str) -> None:
    """Staff chỉ truy cập hoá đơn mà mình sở hữu một hồ sơ trên đó (tool inspect_payments/agreements)."""
    if sees_all(user.role):
        return                                  # admin/manager thấy mọi hoá đơn (ledger trả 404 nếu không có)
    q = select(DebtCase.id).where(DebtCase.invoice_id == invoice_id)
    if db.scalar(q.limit(1)) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    if db.scalar(q.where(DebtCase.owner_id == user.id).limit(1)) is None:
        audit.deny(db, user, "invoice", invoice_id, "Truy cập hóa đơn của người khác.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy hóa đơn.")
