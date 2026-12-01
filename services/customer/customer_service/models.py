"""Bảng của customer-service (D15, docs/09 M4): khách + hợp đồng (chuyển từ monolith, GIỮ id). `assigned_staff_id` là id
người dùng ở identity (không khoá ngoại sang service khác)."""
from datetime import date

from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.inbox import make_inbox_model
from collectflow_common.outbox import make_outbox_model
from collectflow_common.projq import make_pending_model

PRODUCER = "customer"


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    contact_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assigned_staff_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class Contract(Base):
    __tablename__ = "contracts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    code: Mapped[str] = mapped_column(String(50), unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(50), nullable=True)


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)
Pending = make_pending_model(Base)
