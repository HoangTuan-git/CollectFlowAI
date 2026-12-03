"""Danh mục client DỊCH VỤ và scope được phép (docs/08 §4.1). Danh mục nằm trong CODE để mọi lần mở quyền đều qua review;
bí mật lấy từ biến môi trường `SVC_SECRET_<TÊN>` (thiếu ⇒ client đó không xin được token).

Luật B1: KHÔNG client nào có scope ghi tiền ngoài payment (ghi giao dịch vào ledger) — agent không có.
"""
from __future__ import annotations

import hmac
import os

CLIENTS: dict[str, tuple[str, ...]] = {
    # D15 M4: monolith tách thành case + ledger + customer (client "monolith" bị gỡ).
    # case: cổng đọc theo phạm vi hồ sơ (B8) — hỏi ledger (số dư/Rule Engine), customer, approval, payment, kg-rag/llm (UC04)
    # K3: llm:extract = trích dữ liệu từ ẢNH biên lai khách gửi (chỉ đọc ảnh; kết quả là chứng cứ, KHÔNG đổi tiền — B1/B2)
    "case": ("identity:users:read", "ledger:read", "customer:read", "approval:read", "payment:read", "kgrag:read",
             "llm:usage", "llm:extract"),
    # ledger: snapshot hỏi ĐỒNG BỘ case (phản hồi gần nhất) + payment (request đang mở); owners của nút hỏi case
    "ledger": ("case:read", "payment:read", "customer:read", "identity:users:read"),
    # customer: owners của nút Customer/Contract hỏi case; email người phụ trách hỏi identity
    "customer": ("case:read", "identity:users:read"),
    "llm-gateway": ("identity:users:read",),
    # M2: document-service tra liên kết/phạm vi hồ sơ ở case-service, đọc đoạn văn ở kg-rag
    "document": ("case:refs", "kgrag:read"),
    # M2: kg-rag embed qua llm-gateway, kiểm quyền hồ sơ ở case + lấy ảnh chụp phép chiếu của mọi service sở hữu nút
    "kg-rag": ("llm:embed", "case:refs", "case:graph", "ledger:graph", "customer:graph", "document:graph", "approval:graph",
               "payment:graph", "agent:graph"),
    # M3: approval gọi Rule Engine (ledger) + chuyển trạng thái hồ sơ (case) + hạn mức tươi + chính sách hiệu lực (KHÔNG ghi tiền)
    "approval": ("case:refs", "rules:check", "cases:write", "identity:users:read", "document:read"),
    # M5: agent gọi LLM qua llm-gateway; demo:reset CHỈ để eval đặt lại dữ liệu (service đích còn kiểm DEMO_RESET_ENABLED).
    # KHÔNG có scope ghi tiền/duyệt — tool agent gọi service khác bằng JWT NGƯỜI DÙNG (B1, B8).
    "agent": ("llm:generate", "llm:usage", "demo:reset"),
    # M3: payment là service DUY NHẤT có scope ghi giao dịch vào sổ (ledger:payments:write) — B1: agent không có
    "payment": ("case:refs", "rules:check", "cases:write", "ledger:payments:write", "identity:users:read",
                "approval:read",
                # đặc tả bản nộp P2 — cổng khách tầng 2: kênh liên lạc đã lưu + ghi phản hồi `portal` (case), lịch sử thanh toán
                # ĐÃ XÁC MINH của hoá đơn (ledger, chỉ đọc). Không thêm quyền ghi tiền nào.
                "case:portal", "ledger:read",
                # K12/P4: thư giải trình ĐÃ DUYỆT của hồ sơ cho cổng tầng 2 (agent-service, CHỈ ĐỌC — không sửa/duyệt thư)
                "agent:letters:read"),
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
