"""Client HTTP tới các service đã tách (D15, docs/09 M1). Monolith gọi bằng token DỊCH VỤ `monolith` (identity cấp).
Test thay bằng bản giả qua `set_identity` / `set_llm` (không cần mạng)."""
from __future__ import annotations

from typing import Any, Protocol

from collectflow_common.auth import ServiceTokenProvider
from collectflow_common.http import ServiceHttp

from app.config import settings

SCOPES = ["identity:users:read", "llm:generate", "llm:embed", "llm:usage", "document:read", "document:write", "kgrag:read"]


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


class HttpKgrag:
    """kg-rag: truy xuất neo đồ thị + hàng xóm hồ sơ gọi THAY NGƯỜI DÙNG (chuyển tiếp JWT — B8); trạng thái bằng token dịch vụ."""

    def __init__(self):
        self.h = ServiceHttp(settings.kgrag_url, "kg-rag", service_token=_token, timeout=60.0)

    def retrieve(self, user_token: str, body: dict) -> dict:
        return self.h.as_user(user_token).post("/api/rag/retrieve", body)

    def case_graph(self, user_token: str, case_ref: str, depth: int = 2) -> dict:
        return self.h.as_user(user_token).get(f"/api/cases/{case_ref}/graph", params={"depth": depth})

    def status(self) -> dict:
        return self.h.as_service().get("/api/internal/status")


class HttpDocument:
    """document-service: tìm chính sách từ khoá (baseline A + dự phòng), phiên bản hiệu lực (B5), tải tài liệu cho eval."""

    def __init__(self):
        self.h = ServiceHttp(settings.document_url, "document", service_token=_token, timeout=30.0)

    def search(self, query: str, as_of=None) -> dict:
        params = {"q": query}
        if as_of:
            params["as_of"] = str(as_of)
        return self.h.as_service().get("/api/policies/search", params=params)

    def effective(self, code: str, as_of=None) -> dict | None:
        params = {"code": code}
        if as_of:
            params["as_of"] = str(as_of)
        return self.h.as_service().get("/api/internal/policies/effective", params=params).get("policy")

    def upload_as(self, user_id: str, role: str, *, filename: str, data: bytes, kind: str, title: str, code: str,
                  case_ref: str | None = None, contract_code: str | None = None, approve: bool = True) -> dict:
        """CHỈ cho eval/seed (scope document:write): tải tài liệu thay một người dùng — document-service vẫn áp đủ luật."""
        form = {"as_user_id": user_id, "as_role": role, "kind": kind, "title": title, "code": code,
                "approve": "true" if approve else "false"}
        if case_ref:
            form["case"] = case_ref
        if contract_code:
            form["contract"] = contract_code
        return self.h.as_service().post("/api/internal/documents", None, files={"file": (filename, data)}, data=form)


_identity: Any = None
_llm: Any = None
_kgrag: Any = None
_document: Any = None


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


def kgrag() -> HttpKgrag:
    global _kgrag
    if _kgrag is None:
        _kgrag = HttpKgrag()
    return _kgrag


def document() -> HttpDocument:
    global _document
    if _document is None:
        _document = HttpDocument()
    return _document


def kgrag_available() -> bool:
    """Có Knowledge Graph để rà văn bản (M18 chỉ bắt rà khi có): đã cấu hình KGRAG_URL hoặc test đã cài bản giả."""
    if _kgrag is not None:
        return bool(getattr(_kgrag, "available", True))
    return bool(settings.kgrag_url)


def set_kgrag(impl: Any) -> None:
    global _kgrag
    _kgrag = impl


def set_document(impl: Any) -> None:
    global _document
    _document = impl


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
