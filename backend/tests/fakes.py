"""Bản giả identity-service + llm-gateway cho test monolith (D15, docs/09 M1). Không mạng.

- Người dùng demo mang id tất định `det_id("user", email)` — giống seed của identity.
- `identity_token(email)` ký JWT RS256 bằng khoá test với đúng claim identity phát.
- llm-gateway giả mặc định "không với tới" (như khi chưa cấu hình); test cần LLM thì thay `FakeLlm.handler`.
"""
from __future__ import annotations

from collectflow_common import auth
from collectflow_common.errors import NotFound, Unavailable
from collectflow_common.ids import det_id

PRIV, PUB = auth.generate_keypair()
KID = "test"

USERS = {
    "admin@demo.local": {"full_name": "Quản trị viên (demo)", "role": "admin", "approval_limit": 0},
    "staff@demo.local": {"full_name": "Nhân viên tài chính (demo)", "role": "finance_staff", "approval_limit": 5_000_000},
    "staff2@demo.local": {"full_name": "Nhân viên tài chính 2 (demo)", "role": "finance_staff", "approval_limit": 5_000_000},
}


def user_dict(email: str) -> dict:
    return {"id": det_id("user", email), "email": email, "active": True, **USERS[email]}


class FakeIdentity:
    def __init__(self):
        self.overrides: dict[str, dict] = {}      # id → trường ghi đè (vd hạn mức vừa đổi)
        self.down = False

    def users_by_email(self, emails):
        return [user_dict(e) for e in emails if e in USERS]

    def user(self, user_id):
        if self.down:
            raise Unavailable("Không kết nối được identity: ConnectError.")
        for e in USERS:
            if det_id("user", e) == user_id:
                return {**user_dict(e), **self.overrides.get(user_id, {})}
        raise NotFound("Không tìm thấy người dùng.")


class FakeLlm:
    """handler(path, body) -> dict. Mặc định: llm-gateway không với tới."""

    def __init__(self):
        self.handler = None
        self.calls: list[tuple[str, dict]] = []

    def post(self, path, body, timeout=None):
        self.calls.append((path, body))
        if self.handler is None:
            raise Unavailable("Không kết nối được llm-gateway: ConnectError.")
        return self.handler(path, body)

    def get(self, path):
        self.calls.append((path, {}))
        if self.handler is None:
            raise Unavailable("Không kết nối được llm-gateway: ConnectError.")
        return self.handler(path, {})


IDENTITY = FakeIdentity()
LLM = FakeLlm()


def install_fakes() -> None:
    from app import security
    from app.services import remote

    security.set_verifier(auth.JwtVerifier(public_keys={KID: PUB}))
    remote.set_identity(IDENTITY)
    remote.set_llm(LLM)


def identity_token(email: str) -> str:
    u = user_dict(email)
    return auth.sign(PRIV, KID, {"typ": "user", "sub": u["id"], "role": u["role"], "email": email,
                                 "name": u["full_name"], "approval_limit": u["approval_limit"]}, 60)
