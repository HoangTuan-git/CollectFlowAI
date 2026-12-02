"""Bảng của approval-service (D15, docs/09 M3): đề xuất + phê duyệt (chuyển từ monolith). Không khoá ngoại sang service khác.
B5: phê duyệt lưu người duyệt (id + vai trò + hạn mức lúc duyệt), thời điểm, chính sách (id + mã + phiên bản), trạng thái
trước/sau, căn cứ (kết quả Rule Engine lúc duyệt)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.outbox import make_outbox_model

PRODUCER = "approval"


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Proposal(Base):
    __tablename__ = "proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(String(36))
    case_code: Mapped[str] = mapped_column(String(20))
    invoice_id: Mapped[str] = mapped_column(String(36))
    # số hoá đơn (nghiệp vụ, hiển thị cho khách ở cổng xác minh của payment) — chép từ case `/internal/refs/resolve` lúc
    # tạo; thiếu (case chưa trả / đề xuất cũ) ⇒ điền bù ở lần resolve sau (gửi duyệt, duyệt). ap_0002.
    invoice_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)      # người phụ trách hồ sơ lúc tạo (lọc danh sách)
    type: Mapped[str] = mapped_column(String(30))
    amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    rule_result: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    created_by: Mapped[str] = mapped_column(String(36))
    agent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposals.id"))
    decision: Mapped[str] = mapped_column(String(20))           # APPROVED | REJECTED
    approver_id: Mapped[str] = mapped_column(String(36))
    approver_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    approver_limit: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    policy_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    policy_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    policy_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    before_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    after_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    rule_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


Outbox = make_outbox_model(Base)
