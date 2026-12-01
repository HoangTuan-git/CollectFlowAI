"""Client HTTP tới các service đã tách (D15, docs/09 M1). Monolith gọi bằng token DỊCH VỤ `monolith` (identity cấp).
Test thay bằng bản giả qua `set_identity` / `set_llm` (không cần mạng)."""
from __future__ import annotations

from typing import Any, Protocol

from collectflow_common.auth import ServiceTokenProvider
from collectflow_common.http import ServiceHttp

from app.config import settings

SCOPES = ["identity:users:read", "llm:generate", "llm:embed", "llm:usage"]


class IdentityApi(Protocol):
    def users_by_email(self, emails: list[str]) -> list[dict]: ...
    def user(self, user_id: str) -> dict: ...


class LlmApi(Protocol):
    def post(self, path: str, body: dict, timeout: float | None = None) -> dict: ...
    def get(self, path: str) -> dict: ...


_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        if not settings.identity_url or not settings.svc_client_secret:
            raise RuntimeError("Chưa cấu hình IDENTITY_URL / SVC_CLIENT_SECRET cho monolith.")
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token",
                                       settings.svc_client_id, settings.svc_client_secret, SCOPES)
    return _tokens.token()


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token)

    def users_by_email(self, emails: list[str]) -> list[dict]:
        return self.h.as_service().get("/api/internal/users", params={"emails": ",".join(emails)})

    def user(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/users/{user_id}")


class HttpLlm:
    def __init__(self):
        self.h = ServiceHttp(settings.llm_gateway_url, "llm-gateway", service_token=_token, timeout=120.0)

    def post(self, path: str, body: dict, timeout: float | None = None) -> dict:
        return self.h.as_service().post(path, body, timeout=timeout)

    def get(self, path: str) -> dict:
        return self.h.as_service().get(path)


_identity: Any = None
_llm: Any = None


def identity() -> IdentityApi:
    global _identity
    if _identity is None:
        _identity = HttpIdentity()
    return _identity


def llm() -> LlmApi:
    global _llm
    if _llm is None:
        _llm = HttpLlm()
    return _llm


def set_identity(impl: Any) -> None:
    global _identity
    _identity = impl


def set_llm(impl: Any) -> None:
    global _llm
    _llm = impl


def fresh_approver(user_id: str) -> tuple[str, int]:
    """(vai trò, hạn mức duyệt) TƯƠI từ identity — gọi ngay lúc duyệt/phát hành (B3/B5, docs/08 §4.2). Hạn mức có thể vừa
    đổi sau khi token được phát. identity không trả lời ⇒ `Unavailable` (503) ⇒ KHÔNG duyệt (không dùng giá trị cũ)."""
    u = identity().user(user_id)
    if not u.get("active", True):
        from collectflow_common.errors import Forbidden

        raise Forbidden("Người duyệt đã bị khoá.")
    return str(u["role"]), int(u.get("approval_limit") or 0)
