"""Xác thực của monolith (D15, docs/09 M1): KHÔNG còn đăng nhập/ký token — identity-service ký JWT RS256, monolith tự kiểm
chữ ký qua JWKS (`collectflow_common.auth.JwtVerifier`), rồi trả bản ghi `users` BẢN SAO (identity phát `user.upserted`).

Bản sao chưa có người này (sự kiện chưa tới) ⇒ tạo tạm từ claim của token đã kiểm chữ ký, để khoá ngoại owner_id… vẫn hợp lệ;
sự kiện tới sau sẽ ghi đè. Người dùng bị khoá (active = false trong bản sao) ⇒ 401.
"""
from functools import lru_cache

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from collectflow_common.auth import JwtVerifier
from collectflow_common.errors import ServiceError

from app.config import settings
from app.db import get_db
from app.models import User
from app.services import audit

_bearer = HTTPBearer(auto_error=False, description="JWT lấy từ POST /api/auth/login (identity-service)")
_override: JwtVerifier | None = None


@lru_cache(maxsize=1)
def _jwks_verifier() -> JwtVerifier:
    return JwtVerifier(settings.identity_jwks_url or None)


def verifier() -> JwtVerifier:
    return _override or _jwks_verifier()


def set_verifier(v: JwtVerifier | None) -> None:
    """Test: kiểm bằng khoá công khai cho sẵn thay vì tải JWKS."""
    global _override
    _override = v


def get_current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=401, detail="Chưa đăng nhập hoặc phiên hết hạn.")
    if cred is None:
        raise unauthorized
    try:
        p = verifier().principal(cred.credentials)
    except ServiceError:
        raise unauthorized
    if p.is_service:
        raise unauthorized
    user = db.get(User, p.id)
    if user is None:
        from sqlalchemy.exc import IntegrityError

        try:
            user = User(id=p.id, email=p.email, full_name=p.full_name or p.email, role=p.role,
                        approval_limit=p.approval_limit, active=True)
            db.add(user)
            db.commit()
        except IntegrityError:      # bộ nhận sự kiện vừa chèn đúng người này (tranh chấp) ⇒ đọc lại bản đã có
            db.rollback()
            user = db.get(User, p.id)
            if user is None:
                raise unauthorized
    if not user.active:
        raise unauthorized
    return user


def require_role(*roles: str):
    """Dependency: sai vai trò ⇒ ghi audit `forbidden` rồi trả 403."""
    def dep(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if user.role not in roles:
            audit.deny(db, user, "route", None, f"Vai trò {user.role} không được phép (cần: {', '.join(roles)}).")
            raise HTTPException(status_code=403, detail="Bạn không có quyền thực hiện thao tác này.")
        return user
    return dep


def require_service_scope(scope: str):
    """Route `/internal/*`: CHỈ token dịch vụ (identity cấp) có `scope`."""
    from collectflow_common.auth import Principal

    def dep(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
        if cred is None:
            raise HTTPException(status_code=401, detail="Thiếu token dịch vụ.")
        try:
            p = verifier().principal(cred.credentials)
        except ServiceError:
            raise HTTPException(status_code=401, detail="Token dịch vụ không hợp lệ.")
        if not p.is_service or scope not in p.scopes:
            raise HTTPException(status_code=403, detail=f"Cần token dịch vụ có scope '{scope}'.")
        return p
    return dep
