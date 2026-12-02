"""Bảng của agent-service (D15, docs/09 M5): lượt chạy + vết tool (chuyển từ monolith; không khoá ngoại sang service khác)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.outbox import make_outbox_model

PRODUCER = "agent"


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(String(36))
    case_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)   # người phụ trách hồ sơ lúc chạy
    user_id: Mapped[str] = mapped_column(String(36))
    mode: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="running")
    question: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ToolTrace(Base):
    __tablename__ = "tool_traces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"))
    step: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(50))
    args: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    output: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    ms: Mapped[int] = mapped_column(Integer, default=0)


Outbox = make_outbox_model(Base)


# ---------- K11: điều tra HÀNG LOẠT (docs/07 §10). Không khoá ngoại sang service khác (case_id chỉ là chuỗi).
class AgentBatch(Base):
    """Một lô điều tra chạy NỀN. `user_token` = JWT gốc của request tạo lô (B8: tool gọi thay đúng người đó, không có
    scope dịch vụ nào đọc hồ sơ thay người dùng) — xoá khi lô kết thúc/huỷ; hết hạn ⇒ lô dừng "phiên hết hạn"."""
    __tablename__ = "agent_batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36))
    mode: Mapped[str] = mapped_column(String(10))                       # rules | llm
    status: Mapped[str] = mapped_column(String(10), default="queued")   # queued|running|done|cancelled|failed
    total: Mapped[int] = mapped_column(Integer, default=0)
    done_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)       # failed + rejected
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)      # skipped + cancelled
    max_calls: Mapped[int | None] = mapped_column(Integer, nullable=True)   # trần lượt LLM cả lô (llm); None ở rules
    calls_used: Mapped[int] = mapped_column(Integer, default=0)
    stop_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_exp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    worker: Mapped[str | None] = mapped_column(String(100), nullable=True)   # replica đang giữ lô (khoá thuê)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AgentBatchItem(Base):
    __tablename__ = "agent_batch_items"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    batch_id: Mapped[str] = mapped_column(ForeignKey("agent_batches.id"))
    ord: Mapped[int] = mapped_column(Integer)
    case_ref: Mapped[str] = mapped_column(String(64))                   # đúng chuỗi người dùng gửi (mục bị từ chối chỉ có cái này)
    case_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    case_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # queued | running | done | failed | skipped | rejected | cancelled
    status: Mapped[str] = mapped_column(String(10), default="queued")
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# ---------- K12/P4: THƯ GIẢI TRÌNH có luồng duyệt (H04 §4, docs/07 §9.3). Không khoá ngoại sang service khác.
class ExplanationLetter(Base):
    """Một bản thư giải trình của hồ sơ. Tạo ở `runs.investigate` CÙNG giao dịch lưu lượt chạy (DRAFT); chủ hồ sơ/admin sửa,
    duyệt, từ chối qua API (agent KHÔNG có tool nào chạm bảng này). `facts` = mọi số tiền/ngày/mã dùng để KIỂM bản LLM và bản
    sửa (letters.check_content). KHÔNG BAO GIỜ chứa mã xác minh rõ (DB payment chỉ có hash) — chỉ có câu giữ chỗ."""
    __tablename__ = "explanation_letters"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    case_id: Mapped[str] = mapped_column(String(36), index=True)
    case_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="DRAFT")       # DRAFT | APPROVED | REJECTED
    loai: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text)                             # văn bản cuối (mẫu | LLM | nhân viên sửa)
    template_content: Mapped[str] = mapped_column(Text)                    # bản mẫu điền bằng code
    facts: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)                           # chip căn cứ [{gia_tri, nguon}]
    source: Mapped[str] = mapped_column(String(10), default="template")    # template | llm | edited
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)   # vì sao không dùng bản LLM (nếu có)
    created_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
