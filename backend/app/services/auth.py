"""Đăng nhập + quản lý người dùng."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.security import create_access_token, hash_password, verify_password
from app.services import audit
from app.services.access import require_admin
from app.services.errors import Conflict, Invalid, NotFound, ServiceError

ROLES = ("admin", "finance_staff")


class Unauthorized(ServiceError):
    status_code = 401


def login(db: Session, email: str, password: str) -> tuple[str, User]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.active or not verify_password(password, user.password_hash):
        audit.log(db, user, "login_failed", "user", user.id if user else None, after={"email": email})
        db.commit()
        raise Unauthorized("Email hoặc mật khẩu không đúng.")
    audit.log(db, user, "login", "user", user.id)
    db.commit()
    return create_access_token(user), user


def list_users(db: Session, user: User) -> list[User]:
    require_admin(db, user, "user", "xem danh sách người dùng")
    return list(db.scalars(select(User).order_by(User.email)))


def create_user(db: Session, user: User, email: str, password: str, full_name: str, role: str,
                approval_limit: int = 0) -> User:
    require_admin(db, user, "user", "tạo người dùng")
    if role not in ROLES:
        raise Invalid("Vai trò không hợp lệ.")
    if approval_limit < 0:
        raise Invalid("Hạn mức duyệt không được âm.")
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("Email đã tồn tại.")
    u = User(email=email, password_hash=hash_password(password), full_name=full_name, role=role,
             approval_limit=approval_limit, active=True)
    db.add(u)
    db.flush()
    audit.log(db, user, "create", "user", u.id, after={"email": email, "role": role, "approval_limit": approval_limit})
    db.commit()
    return u


def update_user(db: Session, user: User, user_id: str, **fields) -> User:
    require_admin(db, user, "user", "sửa người dùng")
    u = db.get(User, user_id)
    if u is None:
        raise NotFound("Không tìm thấy người dùng.")
    before = {"full_name": u.full_name, "role": u.role, "approval_limit": u.approval_limit, "active": u.active}
    if fields.get("role") is not None and fields["role"] not in ROLES:
        raise Invalid("Vai trò không hợp lệ.")
    if fields.get("approval_limit") is not None and fields["approval_limit"] < 0:
        raise Invalid("Hạn mức duyệt không được âm.")
    for k in ("full_name", "role", "approval_limit", "active"):
        if fields.get(k) is not None:
            setattr(u, k, fields[k])
    if fields.get("password"):
        u.password_hash = hash_password(fields["password"])
    audit.log(db, user, "update", "user", u.id, before=before,
              after={"full_name": u.full_name, "role": u.role, "approval_limit": u.approval_limit, "active": u.active,
                     "password_changed": bool(fields.get("password"))})
    db.commit()
    return u
