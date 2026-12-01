"""Xác thực của case-service — chuyển từ monolith app/security.py (D15 M1): kiểm JWT RS256 qua JWKS, trả bản ghi `users`
BẢN SAO (tạo tạm từ claim đã kiểm chữ ký nếu sự kiện user.upserted chưa tới). Người dùng bị khoá ⇒ 401."""
from functools import lru_cache

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from collectflow_common.auth import JwtVerifier, Principal
from collectflow_common.errors import ServiceError
from case_service import audit
from case_service.config import settings
from case_service.db import get_db
from case_service.models import User

_bearer = HTTPBearer(auto_error=False, description="JWT lấy từ POST /api/auth/login (identity-service)")
_override: JwtVerifier | None = None


@lru_cache(maxsize=1)
def _jwks_verifier() -> JwtVerifier:
    return JwtVerifier(settings.identity_jwks_url or None)


def verifier() -> JwtVerifier:
    return _override or _jwks_verifier()


def set_verifier(v: JwtVerifier | None) -> None:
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
        try:
            user = User(id=p.id, email=p.email, full_name=p.full_name or p.email, role=p.role,
                        approval_limit=p.approval_limit, active=True)
            db.add(user)
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.get(User, p.id)
            if user is None:
                raise unauthorized
    if not user.active:
        raise unauthorized
    return user


def require_role(*roles: str):
    def dep(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if user.role not in roles:
            audit.deny(db, user, "route", None, f"Vai trò {user.role} không được phép (cần: {', '.join(roles)}).")
            raise HTTPException(status_code=403, detail="Bạn không có quyền thực hiện thao tác này.")
        return user
    return dep


def require_service_scope(scope: str):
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
