"""Xác thực + gọi service khác cho document-service. Test thay `auth.verifier`, `set_monolith`, `set_kgrag`."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from collectflow_common.outbox import emit_audit
from document_service.config import settings
from document_service.models import PRODUCER, Outbox


def _on_deny(p: Principal, detail: str) -> None:
    from document_service.db import SessionLocal

    with SessionLocal() as db:
        emit_audit(db, Outbox, PRODUCER, p.id, "forbidden", "route", None, after={"detail": detail})
        db.commit()


auth = Auth(JwtVerifier(settings.identity_jwks_url or None), on_deny=_on_deny)

_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                       settings.svc_client_secret, ["monolith:refs", "kgrag:read"])
    return _tokens.token()


class HttpMonolith:
    """Liên kết + phạm vi hồ sơ do monolith (sau M4: case-service) quyết — B8: luật phạm vi chỉ nằm một chỗ."""

    def __init__(self):
        self.h = ServiceHttp(settings.monolith_url, "monolith", service_token=_token)

    def resolve(self, user: Principal, case_ref: str | None, contract_code: str | None, customer_code: str | None) -> dict:
        return self.h.as_service().post("/api/internal/refs/resolve", {
            "user_id": user.id, "role": user.role, "case_ref": case_ref, "contract_code": contract_code,
            "customer_code": customer_code})

    def scope(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/scope/{user_id}")


class HttpKgrag:
    def __init__(self):
        self.h = ServiceHttp(settings.kgrag_url, "kg-rag", service_token=_token)

    def chunks(self, source_type: str, source_id: str) -> list[dict]:
        return self.h.as_service().get("/api/internal/chunks", params={"source_type": source_type, "source_id": source_id})


_monolith: Any = None
_kgrag: Any = None


def monolith():
    global _monolith
    if _monolith is None:
        _monolith = HttpMonolith()
    return _monolith


def kgrag():
    global _kgrag
    if _kgrag is None:
        _kgrag = HttpKgrag()
    return _kgrag


def set_monolith(impl: Any) -> None:
    global _monolith
    _monolith = impl


def set_kgrag(impl: Any) -> None:
    global _kgrag
    _kgrag = impl
