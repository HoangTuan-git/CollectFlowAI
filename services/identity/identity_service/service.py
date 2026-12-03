"""Nghiệp vụ identity: đăng nhập, quản lý người dùng (chuyển từ monolith app/services/auth.py, giữ thông điệp)."""
from __future__ import annotations

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal, sign
from collectflow_common.errors import Conflict, Forbidden, Invalid, NotFound, Unauthorized
from collectflow_common.outbox import emit_audit
from collectflow_common.roles import ROLES  # admin | manager | finance_staff (K15 — tách biệt nhiệm vụ)
from identity_service.config import settings
from identity_service.keys import keypair
from identity_service.models import PRODUCER, Outbox, User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.bcrypt_rounds)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


def deny(db: Session, p: Principal, detail: str, entity: str = "route") -> None:
    """Ghi lần bị từ chối quyền và COMMIT ngay (như monolith audit.deny)."""
    audit(db, p.id, "forbidden", entity, None, after={"detail": detail})
    db.commit()


def user_token(u: User) -> str:
    priv, _ = keypair()
    return sign(priv, settings.jwt_kid, {"typ": "user", "sub": u.id, "role": u.role, "email": u.email,
                                         "name": u.full_name, "approval_limit": int(u.approval_limit or 0)},
                settings.jwt_expires_min)


def service_token(client_id: str, scopes: list[str]) -> str:
    priv, _ = keypair()
    return sign(priv, settings.jwt_kid, {"typ": "service", "sub": f"svc:{client_id}", "scope": " ".join(scopes)},
                settings.service_token_expires_min)


def login(db: Session, email: str, password: str) -> tuple[str, User]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.active or not verify_password(password, user.password_hash):
        audit(db, user.id if user else None, "login_failed", "user", user.id if user else None, after={"email": email})
        db.commit()
        raise Unauthorized("Email hoặc mật khẩu không đúng.")
    audit(db, user.id, "login", "user", user.id)
    db.commit()
    return user_token(user), user


def _require_admin(db: Session, p: Principal, what: str) -> None:
    if p.role != "admin":
        detail = f"Chỉ quản trị hệ thống được thực hiện: {what}."
        audit(db, p.id, "forbidden", "user", None, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)


def get_active(db: Session, user_id: str) -> User:
    u = db.get(User, user_id)
    if u is None or not u.active:
        raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
    return u


def list_users(db: Session, p: Principal) -> list[User]:
    if p.role != "manager":                  # Kế toán trưởng XEM danh bạ để phân công (K15); sửa vẫn chỉ admin
        _require_admin(db, p, "xem danh sách người dùng")
    return list(db.scalars(select(User).order_by(User.email)))


MIN_PASSWORD = 8


def _check_password(pw: str | None) -> None:
    if not pw or len(pw) < MIN_PASSWORD:
        raise Invalid(f"Mật khẩu tối thiểu {MIN_PASSWORD} ký tự.")


def create_user(db: Session, p: Principal, email: str, password: str, full_name: str, role: str,
                approval_limit: int = 0) -> User:
    _require_admin(db, p, "tạo người dùng")
    if role not in ROLES:
        raise Invalid("Vai trò không hợp lệ.")
    if approval_limit < 0:
        raise Invalid("Hạn mức duyệt không được âm.")
    _check_password(password)
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("Email đã tồn tại.")
    u = User(email=email, password_hash=hash_password(password), full_name=full_name, role=role,
             approval_limit=approval_limit, active=True)
    db.add(u)
    db.flush()
    audit(db, p.id, "create", "user", u.id, after={"email": email, "role": role, "approval_limit": approval_limit})
    db.commit()
    return u


def update_user(db: Session, p: Principal, user_id: str, **fields) -> User:
    _require_admin(db, p, "sửa người dùng")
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
        _check_password(fields["password"])
        u.password_hash = hash_password(fields["password"])
    audit(db, p.id, "update", "user", u.id, before=before,
          after={"full_name": u.full_name, "role": u.role, "approval_limit": u.approval_limit, "active": u.active,
                 "password_changed": bool(fields.get("password"))})
    db.commit()
    return u


def upsert_seed_user(db: Session, user_id: str, email: str, password: str, full_name: str, role: str,
                     approval_limit: int) -> User:
    """Seed demo: tạo/đặt lại tài khoản demo (giữ id cũ nếu email đã có — dữ liệu chuyển từ monolith giữ id gốc)."""
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        u = User(id=user_id, email=email)
        db.add(u)
    u.password_hash, u.full_name, u.role, u.approval_limit, u.active = (
        hash_password(password), full_name, role, approval_limit, True)
    return u
