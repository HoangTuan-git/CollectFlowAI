"""Xác thực dùng chung (docs/08 §4.1).

- identity-service ký JWT RS256 (`sign`), công bố JWKS (`jwks_document`).
- Mọi service TỰ kiểm chữ ký + hạn qua `JwtVerifier` (không tin header gateway gắn).
- Token NGƯỜI DÙNG: claim `typ="user"`, `sub`, `role`, `email`, `name`, `approval_limit` (chỉ để hiển thị — lúc duyệt vẫn hỏi identity).
- Token DỊCH VỤ: claim `typ="service"`, `sub="svc:<tên>"`, `scope` (chuỗi cách nhau dấu cách). Route `/internal/*` chỉ nhận loại này.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.algorithms import RSAAlgorithm

from collectflow_common.errors import Forbidden, Unauthorized

ALG = "RS256"
ISSUER = "collectflow-identity"


@dataclass(frozen=True)
class Principal:
    """Người (hoặc service) đang gọi. Thay cho ORM `User` trong mọi service trừ identity."""
    id: str
    role: str                      # admin | staff | service
    email: str = ""
    full_name: str = ""
    approval_limit: int = 0        # CHỈ để hiển thị; quyết định duyệt phải hỏi identity
    scopes: frozenset[str] = field(default_factory=frozenset)
    token: str = ""                # JWT gốc — để chuyển tiếp khi gọi thay người dùng

    @property
    def is_service(self) -> bool:
        return self.role == "service"

    @property
    def active(self) -> bool:      # tương thích mã cũ dùng user.active
        return True


# ---------- ký (chỉ identity-service dùng) ----------
def sign(private_key_pem: str, kid: str, claims: dict, expires_min: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"iss": ISSUER, "iat": now, "exp": now + timedelta(minutes=expires_min), **claims}
    return jwt.encode(payload, private_key_pem, algorithm=ALG, headers={"kid": kid})


def jwks_document(public_key_pem: str, kid: str) -> dict:
    jwk = json.loads(RSAAlgorithm.to_jwk(RSAAlgorithm(RSAAlgorithm.SHA256).prepare_key(public_key_pem)))
    jwk.update({"kid": kid, "alg": ALG, "use": "sig"})
    return {"keys": [jwk]}


def generate_keypair() -> tuple[str, str]:
    """(private_pem, public_pem) — cho test và cho lần đầu chạy identity (khoá thật đặt qua biến môi trường)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return priv, pub


# ---------- kiểm (mọi service) ----------
class JwtVerifier:
    """Kiểm JWT bằng JWKS (tải qua HTTP, cache `ttl_s`) hoặc bằng khoá công khai cho sẵn (test)."""

    def __init__(self, jwks_url: str | None = None, *, public_keys: dict[str, str] | None = None, ttl_s: int = 300,
                 http_get: Callable[[str], dict] | None = None):
        self.jwks_url = jwks_url
        self.ttl_s = ttl_s
        self._static = {kid: RSAAlgorithm(RSAAlgorithm.SHA256).prepare_key(pem) for kid, pem in (public_keys or {}).items()}
        self._keys: dict[str, Any] = {}
        self._fetched = 0.0
        self._lock = threading.Lock()
        self._http_get = http_get or (lambda url: httpx.get(url, timeout=5.0).json())

    def _refresh(self) -> None:
        doc = self._http_get(self.jwks_url)
        self._keys = {k["kid"]: RSAAlgorithm.from_jwk(json.dumps(k)) for k in doc.get("keys", [])}
        self._fetched = time.monotonic()

    def _key(self, kid: str):
        if kid in self._static:
            return self._static[kid]
        if not self.jwks_url:
            return None
        with self._lock:
            stale = time.monotonic() - self._fetched > self.ttl_s
            if stale or kid not in self._keys:
                try:
                    self._refresh()
                except Exception:  # noqa: BLE001 — identity không với tới: dùng cache cũ nếu còn
                    pass
            return self._keys.get(kid)

    def decode(self, token: str) -> dict:
        try:
            kid = jwt.get_unverified_header(token).get("kid", "")
        except jwt.PyJWTError:
            raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
        key = self._key(kid)
        if key is None:
            raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
        try:
            return jwt.decode(token, key, algorithms=[ALG], issuer=ISSUER)
        except jwt.PyJWTError:
            raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")

    def principal(self, token: str) -> Principal:
        c = self.decode(token)
        if c.get("typ") == "service":
            return Principal(id=str(c["sub"]), role="service", scopes=frozenset(str(c.get("scope", "")).split()),
                             token=token)
        return Principal(id=str(c["sub"]), role=str(c.get("role", "")), email=str(c.get("email", "")),
                         full_name=str(c.get("name", "")), approval_limit=int(c.get("approval_limit") or 0), token=token)


_bearer = HTTPBearer(auto_error=False, description="JWT lấy từ POST /api/auth/login")


class Auth:
    """Bộ dependency FastAPI cho một service. `on_deny(principal, detail)` (tuỳ chọn) ghi audit lần bị từ chối."""

    def __init__(self, verifier: JwtVerifier, on_deny: Callable[[Principal, str], None] | None = None):
        self.verifier = verifier
        self.on_deny = on_deny

    def current(self, cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
        if cred is None:
            raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
        return self.verifier.principal(cred.credentials)

    def user(self):
        """Chỉ token NGƯỜI DÙNG (route công khai)."""
        def dep(p: Principal = Depends(self.current)) -> Principal:
            if p.is_service:
                raise Forbidden("Route này dành cho người dùng.")
            return p
        return dep

    def require_role(self, *roles: str):
        def dep(p: Principal = Depends(self.current)) -> Principal:
            if p.is_service or p.role not in roles:
                detail = f"Vai trò {p.role} không được phép (cần: {', '.join(roles)})."
                if self.on_deny:
                    self.on_deny(p, detail)
                raise Forbidden("Bạn không có quyền thực hiện thao tác này.")
            return p
        return dep

    def require_scope(self, scope: str):
        """Route `/internal/*`: chỉ token dịch vụ có `scope`."""
        def dep(p: Principal = Depends(self.current)) -> Principal:
            if not p.is_service or scope not in p.scopes:
                raise Forbidden(f"Cần token dịch vụ có scope '{scope}'.")
            return p
        return dep


# ---------- token dịch vụ (bên gọi) ----------
class ServiceTokenProvider:
    """Xin token dịch vụ từ identity (`POST /internal/token`, client credentials) và cache tới gần hết hạn."""

    def __init__(self, token_url: str, client_id: str, client_secret: str, scopes: list[str],
                 http_post: Callable[[str, dict], dict] | None = None):
        self.token_url, self.client_id, self.client_secret, self.scopes = token_url, client_id, client_secret, scopes
        self._token, self._exp = "", 0.0
        self._lock = threading.Lock()
        self._http_post = http_post or (lambda url, body: httpx.post(url, json=body, timeout=5.0).raise_for_status().json())

    def token(self) -> str:
        with self._lock:
            if not self._token or time.time() > self._exp - 30:
                r = self._http_post(self.token_url, {"client_id": self.client_id, "client_secret": self.client_secret,
                                                     "scope": " ".join(self.scopes)})
                self._token, self._exp = r["access_token"], time.time() + int(r.get("expires_in", 300))
            return self._token
