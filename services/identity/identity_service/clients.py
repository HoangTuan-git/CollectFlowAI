"""Danh mục client DỊCH VỤ và scope được phép (docs/08 §4.1). Danh mục nằm trong CODE để mọi lần mở quyền đều qua review;
bí mật lấy từ biến môi trường `SVC_SECRET_<TÊN>` (thiếu ⇒ client đó không xin được token).

Luật B1: KHÔNG client nào có scope ghi tiền ngoài payment (ghi giao dịch vào ledger) — agent không có.
"""
from __future__ import annotations

import hmac
import os

CLIENTS: dict[str, tuple[str, ...]] = {
    # monolith (thu nhỏ dần qua docs/09; cuối M4 thành ledger)
    "monolith": ("identity:users:read", "llm:generate", "llm:embed", "llm:usage", "document:read", "kgrag:read",
                 "document:write", "approval:read", "payment:read"),   # document:write CHỈ để eval nạp tài liệu
    "llm-gateway": ("identity:users:read",),
    # M2: document-service tra liên kết/phạm vi hồ sơ ở monolith, đọc đoạn văn ở kg-rag
    "document": ("monolith:refs", "kgrag:read"),
    # M2: kg-rag embed qua llm-gateway, kiểm quyền hồ sơ + lấy ảnh chụp phép chiếu ở monolith/document
    "kg-rag": ("llm:embed", "monolith:refs", "monolith:graph", "document:graph", "approval:graph", "payment:graph", "agent:graph"),
    # M3: approval gọi Rule Engine + chuyển trạng thái hồ sơ + hạn mức tươi + chính sách hiệu lực (KHÔNG ghi tiền)
    "approval": ("monolith:refs", "rules:check", "cases:write", "identity:users:read", "document:read"),
    # M3: payment là service DUY NHẤT có scope ghi giao dịch vào sổ (ledger:payments:write) — B1: agent không có
    # M5: agent gọi LLM qua llm-gateway; demo:reset CHỈ để eval đặt lại dữ liệu (service đích còn kiểm DEMO_RESET_ENABLED).
    # KHÔNG có scope ghi tiền/duyệt — tool agent gọi service khác bằng JWT NGƯỜI DÙNG (B1, B8).
    "agent": ("llm:generate", "llm:usage", "demo:reset"),
    "payment": ("monolith:refs", "rules:check", "cases:write", "ledger:payments:write", "identity:users:read",
                "approval:read"),
}


def _env_name(client_id: str) -> str:
    return "SVC_SECRET_" + client_id.upper().replace("-", "_")


def check(client_id: str, secret: str, requested: list[str]) -> list[str] | None:
    """Trả danh sách scope được cấp, hoặc None nếu sai client/bí mật hoặc xin scope không được phép."""
    allowed = CLIENTS.get(client_id)
    expected = os.environ.get(_env_name(client_id), "")
    if allowed is None or not expected or not hmac.compare_digest(expected, secret or ""):
        return None
    want = requested or list(allowed)
    if any(s not in allowed for s in want):
        return None
    return want
