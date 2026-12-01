"""Bảng của document-service (chuyển từ monolith). Không khoá ngoại sang service khác: liên kết hồ sơ/hợp đồng/khách lưu
bằng MÃ (CF-/HD-/KH-, ổn định qua các lần seed lại) kèm id lúc tải; người tải/duyệt lưu id (identity)."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from collectflow_common.ids import new_id
from collectflow_common.outbox import make_outbox_model

PRODUCER = "document"


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PolicyDocument(Base):
    __tablename__ = "policy_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    versions: Mapped[list["PolicyVersion"]] = relationship(back_populates="document",
                                                           order_by="PolicyVersion.effective_from")


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("policy_documents.id"))
    version: Mapped[str] = mapped_column(String(20))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved | revoked
    content: Mapped[str] = mapped_column(Text)
    document: Mapped[PolicyDocument] = relationship(back_populates="versions")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    kind: Mapped[str] = mapped_column(String(20))  # contract_text | appendix | minutes | email | receipt | other
    title: Mapped[str] = mapped_column(String(255))
    case_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    contract_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    customer_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    case_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    contract_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    owners: Mapped[list | None] = mapped_column(JSON, nullable=True)   # staff thấy được (chụp lúc tải/duyệt — docs/09 M2)
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    content: Mapped[str] = mapped_column(Text)
    pages: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft")   # draft | approved | revoked
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    uploaded_by: Mapped[str] = mapped_column(String(36))
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


Outbox = make_outbox_model(Base)
