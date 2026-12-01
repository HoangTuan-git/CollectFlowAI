"""Xác thực + gọi service khác cho kg-rag. Test thay `auth.verifier`, `set_case`, `set_document`, `set_llm`."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from kgrag_service.config import settings

auth = Auth(JwtVerifier(settings.identity_jwks_url or None))

_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                       settings.svc_client_secret,
                                       ["llm:embed", "case:refs", "case:graph", "ledger:graph", "customer:graph", "document:graph",
                                        "approval:graph", "payment:graph", "agent:graph"])
    return _tokens.token()


class HttpCase:
    def __init__(self):
        self.h = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=120.0)

    def resolve_case(self, user: Principal, case_ref: str) -> dict:
        """Quyền xem hồ sơ do case-service quyết: 404 + audit nếu staff không phải chủ (B8)."""
        return self.h.as_service().post("/api/internal/refs/resolve", {
            "user_id": user.id, "role": user.role, "case_ref": case_ref, "contract_code": None, "customer_code": None})

    def export_graph(self) -> dict:
        """Ảnh chụp phép chiếu của hồ sơ/phản hồi/chứng cứ/Staff (dựng lại/đối soát)."""
        return self.h.as_service().get("/api/internal/graph/export")


class HttpDocument:
    def __init__(self):
        self.h = ServiceHttp(settings.document_url, "document", service_token=_token, timeout=120.0)

    def export_graph(self) -> dict:
        return self.h.as_service().get("/api/internal/graph/export")


class HttpExport:
    """Ảnh chụp phép chiếu của một service (dựng lại/đối soát đồ thị)."""

    def __init__(self, url: str, name: str):
        self.h = ServiceHttp(url, name, service_token=_token, timeout=120.0)

    def export_graph(self) -> dict:
        return self.h.as_service().get("/api/internal/graph/export")


class HttpLlm:
    def __init__(self):
        self.h = ServiceHttp(settings.llm_gateway_url, "llm-gateway", service_token=_token, timeout=600.0)

    def embed(self, texts: list[str], kind: str, run_id: str | None, max_calls: int | None) -> dict:
        return self.h.as_service().post("/api/v1/embed", {"texts": texts, "kind": kind, "run_id": run_id,
                                                          "max_calls": max_calls})


_impl: dict[str, Any] = {}
_FACTORY = {"case": HttpCase, "ledger": lambda: HttpExport(settings.ledger_url, "ledger"),
            "customer": lambda: HttpExport(settings.customer_url, "customer"), "document": HttpDocument, "llm": HttpLlm,
            "approval": lambda: HttpExport(settings.approval_url, "approval"),
            "payment": lambda: HttpExport(settings.payment_url, "payment"),
            "agent": lambda: HttpExport(settings.agent_url, "agent")}
# Service SỞ HỮU nút đồ thị (D15): case (hồ sơ, phản hồi, chứng cứ, Staff), ledger (hoá đơn, giao dịch, thoả thuận, tranh
# chấp), customer (khách, hợp đồng) — M4; document, approval (Proposal), payment (PaymentRequest), agent (AgentRun — M5)
PRODUCERS = ("customer", "ledger", "case", "document", "approval", "payment", "agent")


def exporters():
    return [(name, _get(name)) for name in PRODUCERS]


def _get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def case():
    return _get("case")


def document():
    return _get("document")


def llm():
    return _get("llm")


def set_case(x: Any) -> None:
    _impl["case"] = x


def set_document(x: Any) -> None:
    _impl["document"] = x


def set_llm(x: Any) -> None:
    _impl["llm"] = x
