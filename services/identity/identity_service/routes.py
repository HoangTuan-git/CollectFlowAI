"""API identity-service. Đường dẫn công khai giữ NGUYÊN như monolith (frontend không đổi):
POST /api/auth/login · GET /api/me · GET/POST/PATCH /api/admin/users.
Nội bộ: GET /.well-known/jwks.json · POST /api/internal/token · GET /api/internal/users[/{id}]."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Auth, JwtVerifier, Principal
from collectflow_common.errors import Forbidden, NotFound, Unauthorized
from identity_service import clients, service
from identity_service.config import settings
from identity_service.db import get_db
from identity_service.keys import jwks, keypair
from identity_service.models import User, user_public

Role = Literal["admin", "manager", "finance_staff"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORM):
    id: str
    email: str
    full_name: str
    role: Role
    approval_limit: int
    active: bool


class LoginUser(ORM):
    id: str
    full_name: str
    role: Role
    approval_limit: int


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: LoginUser


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=6)
    full_name: str
    role: Role
    approval_limit: int = 0


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: Role | None = None
    approval_limit: int | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=6)


class TokenIn(BaseModel):
    client_id: str
    client_secret: str
    scope: str = ""


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@lru_cache(maxsize=1)
def _auth() -> Auth:
    return Auth(JwtVerifier(public_keys={settings.jwt_kid: keypair()[1]}))


_bearer = HTTPBearer(auto_error=False, description="JWT lấy từ POST /api/auth/login")


def _current(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if cred is None:
        raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
    return _auth().verifier.principal(cred.credentials)


def _user(p: Principal = Depends(_current), db: Session = Depends(get_db)) -> Principal:
    if p.is_service:
        raise Unauthorized("Route này dành cho người dùng.")
    service.get_active(db, p.id)          # bị khoá sau khi phát token ⇒ không dùng tiếp được
    return p


def _admin(p: Principal = Depends(_user), db: Session = Depends(get_db)) -> Principal:
    if p.role != "admin":
        service.deny(db, p, f"Vai trò {p.role} không được phép (cần: admin).")
        raise Forbidden("Bạn không có quyền thực hiện thao tác này.")
    return p


def _svc_users_read(p: Principal = Depends(_current)) -> Principal:
    if not p.is_service or "identity:users:read" not in p.scopes:
        raise Forbidden("Cần token dịch vụ có scope 'identity:users:read'.")
    return p


public = APIRouter(tags=["identity"])
root = APIRouter(tags=["identity"])


@root.get("/.well-known/jwks.json")
def well_known_jwks():
    return jwks()


@public.post("/auth/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    token, user = service.login(db, body.email, body.password)
    return {"access_token": token, "token_type": "bearer", "user": user}


@public.get("/me", response_model=UserOut)
def me(p: Principal = Depends(_user), db: Session = Depends(get_db)):
    return service.get_active(db, p.id)


def _admin_or_manager(p: Principal = Depends(_user), db: Session = Depends(get_db)) -> Principal:
    if p.role not in ("admin", "manager"):
        service.deny(db, p, f"Vai trò {p.role} không được phép (cần: admin, manager).")
        raise Forbidden("Bạn không có quyền thực hiện thao tác này.")
    return p


@public.get("/admin/users", response_model=list[UserOut])
def list_users(p: Principal = Depends(_admin_or_manager), db: Session = Depends(get_db)):
    """XEM danh bạ người dùng: admin + Kế toán trưởng (cần để phân công hồ sơ — K15). Tạo/sửa: CHỈ admin."""
    return service.list_users(db, p)


@public.post("/admin/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, p: Principal = Depends(_admin), db: Session = Depends(get_db)):
    return service.create_user(db, p, body.email, body.password, body.full_name, body.role, body.approval_limit)


@public.patch("/admin/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, p: Principal = Depends(_admin), db: Session = Depends(get_db)):
    return service.update_user(db, p, user_id, **body.model_dump(exclude_unset=True))


@public.post("/internal/token", response_model=TokenOut)
def internal_token(body: TokenIn):
    scopes = clients.check(body.client_id, body.client_secret, body.scope.split())
    if scopes is None:
        raise Unauthorized("Client dịch vụ không hợp lệ hoặc xin scope không được phép.")
    return {"access_token": service.service_token(body.client_id, scopes),
            "expires_in": settings.service_token_expires_min * 60}


@public.get("/internal/users/{user_id}")
def internal_user(user_id: str, _p: Principal = Depends(_svc_users_read), db: Session = Depends(get_db)):
    """Hạn mức duyệt TƯƠI lúc duyệt/phát hành (B3/B5) + tên hiển thị. Không có password_hash."""
    u = db.get(User, user_id)
    if u is None:
        raise NotFound("Không tìm thấy người dùng.")
    return user_public(u)


@public.get("/internal/users")
def internal_users(ids: str = Query("", description="id cách nhau dấu phẩy"),
                   emails: str = Query("", description="email cách nhau dấu phẩy"),
                   _p: Principal = Depends(_svc_users_read), db: Session = Depends(get_db)):
    q = select(User)
    id_list = [x for x in ids.split(",") if x]
    email_list = [x.strip().lower() for x in emails.split(",") if x.strip()]
    if id_list:
        q = q.where(User.id.in_(id_list))
    elif email_list:
        q = q.where(User.email.in_(email_list))
    return [user_public(u) for u in db.scalars(q.order_by(User.email))]
