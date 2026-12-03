"""Bảng của llm-gateway: `llm_task_logs` (chuyển từ monolith; thêm `caller` = service gọi). Không khoá ngoại sang service khác."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class LlmTaskLog(Base):
    __tablename__ = "llm_task_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    caller: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)   # lượt gọi THAY MẶT ai (hạn mức AI)
    model: Mapped[str] = mapped_column(String(100))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    # K19: lượt đi bằng khoá nào (1 = GEMINI_API_KEY, 2 = GEMINI_API_KEY_2). CHỈ số thứ tự — không lưu khoá/ký tự khoá.
    key_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AiQuotaSetting(Base):
    """Hạn mức AI TỔNG của doanh nghiệp (lượt gọi / tháng). Một dòng `id='default'`. 0 ⇒ tính năng tắt."""
    __tablename__ = "ai_quota_settings"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    monthly_total: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AiQuotaAllocation(Base):
    """Phần hạn mức AI quản trị chia cho MỘT nhân viên (lượt gọi / tháng)."""
    __tablename__ = "ai_quota_allocations"
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    monthly_quota: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
