"""Bảng của ledger-service (D15, docs/09 M4): hoá đơn, giao dịch, điều chỉnh, thoả thuận, tranh chấp — chuyển từ monolith,
GIỮ id. B2: số dư CHỈ tính ở đây (nghĩa vụ − SUCCESS đã xác minh − điều chỉnh đã duyệt). `contract_id`, `approved_by` là
id ở service khác (không khoá ngoại)."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.inbox import make_inbox_model
from collectflow_common.outbox import make_outbox_model
from collectflow_common.projq import make_pending_model

PRODUCER = "ledger"


class Base(DeclarativeBase):
    pass


def uid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _pk():
    return mapped_column(String(36), primary_key=True, default=uid)


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[str] = _pk()
    contract_id: Mapped[str] = mapped_column(String(36))
    invoice_no: Mapped[str] = mapped_column(String(50), unique=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    due_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="VND")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "provider_ref", name="uq_payments_provider_ref"),)
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    provider: Mapped[str] = mapped_column(String(20))
    provider_ref: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Adjustment(Base):
    __tablename__ = "adjustments"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Agreement(Base):
    __tablename__ = "agreements"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    type: Mapped[str] = mapped_column(String(20))
    new_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Dispute(Base):
    __tablename__ = "disputes"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)
Pending = make_pending_model(Base)
