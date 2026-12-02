"""types.py — kiểu dữ liệu dùng chung của harness (hợp đồng harness ↔ gói agent ↔ bộ đánh giá)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal


@dataclass
class ToolCall:
    name: str
    arguments: dict
    # Dấu của nhà cung cấp (Gemini `thought_signature`, base64). Harness chỉ mang theo để gửi lại đúng nguyên văn.
    signature: str | None = None


@dataclass
class AssistantTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    # Nhà cung cấp tự chặn nội dung ⇒ lý do; None = không bị chặn.
    blocked: str | None = None


@dataclass
class RunContext:
    """Ngữ cảnh một lượt chạy. Tool gọi services với `db` + `user` (đúng quyền của người đang dùng)."""
    db: Any                     # sqlalchemy Session
    user: Any                   # models.User đã xác thực
    run_id: str | None = None   # agent_runs.id (gắn vào đề xuất, nhật ký LLM)
    case: dict = field(default_factory=dict)       # services.cases.load_case của hồ sơ đang điều tra (phạm vi của lượt chạy)
    traces: list[dict] = field(default_factory=list)   # vết tool (ghi vào tool_traces)
    outputs: dict[str, dict] = field(default_factory=dict)   # kết quả tool OK gần nhất theo tên tool
    proposal_ids: list[str] = field(default_factory=list)    # đề xuất tạo trong lượt này
    call_counts: dict[str, int] = field(default_factory=dict)
    mode: str = "llm"           # llm | rules — tool ghi ý định khách ghi nguồn agent | keyword (D14)
    doc_hits: list[dict] = field(default_factory=list)   # đoạn văn bản hồ sơ đã truy xuất trong lượt (search_case_documents)
    deviation: dict | None = None   # đề xuất khác khuyến nghị (Đợt 5): {from, to, docs}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema (object/properties/required/enum)
    kind: Literal["read", "write"]   # write = tạo/gửi đề xuất (KHÔNG BAO GIỜ đổi tiền); handler gọi thẳng services
    handler: Callable[[dict, RunContext], dict]
    max_per_turn: int | None = None   # write: trần số lần gọi thành công trong MỘT lượt chạy
    # K10: được chạy ĐỒNG THỜI với tool đọc khác trong cùng một bước? None ⇒ mặc định theo `kind == "read"` và không có
    # `max_per_turn`. Tool đọc mà dùng `ctx.db` (Session không an toàn đa luồng) hoặc sửa ctx (ngoài doc_hits) ⇒ đặt False.
    parallel_safe: bool | None = None

    @property
    def can_parallel(self) -> bool:
        if self.parallel_safe is not None:
            return self.parallel_safe and self.kind == "read"
        return self.kind == "read" and self.max_per_turn is None


@dataclass
class AgentPackage:
    name: str
    system_prompt: str
    tools: list[Tool]
    max_steps: int = 12
    # M24: trước khi nhận câu trả lời cuối, gói được kiểm lượt chạy đã xong chưa; trả chuỗi nhắc ⇒ harness nhắc mô hình
    # MỘT lần rồi chạy tiếp (eval E05: mô hình viết "tôi sẽ tạo đề xuất" rồi dừng, không gọi tool).
    before_finish: Callable[["RunContext"], str | None] | None = None


@dataclass
class RunResult:
    text: str
    steps: list[dict]  # mỗi step: {type: llm|tool|guard|skip, name, args, ok, ms, error?}
    stopped_reason: str  # done | max_steps | timeout | error | blocked
