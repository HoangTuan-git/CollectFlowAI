"""Bảng của payment-service (D15, docs/09 M3): yêu cầu thanh toán (chuyển từ monolith). B4: tối đa MỘT request đang mở
(ISSUED/PENDING) mỗi hoá đơn — chỉ mục duy nhất từng phần. `ledger_ack`: sổ công nợ (monolith → ledger) đã ghi giao dịch
SUCCESS của request này chưa; SUCCEEDED mà chưa ack vẫn tính là "đang mở" (docs/08 §6.2 bước 3)."""
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Index, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.inbox import make_inbox_model
from collectflow_common.outbox import make_outbox_model

PRODUCER = "payment"


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PaymentRequest(Base):
    __tablename__ = "payment_requests"
    __table_args__ = (
        Index("uq_payment_requests_open_invoice", "invoice_id", unique=True,
              postgresql_where=text("status IN ('ISSUED','PENDING')"),
              sqlite_where=text("status IN ('ISSUED','PENDING')")),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(String(36))
    case_id: Mapped[str] = mapped_column(String(36))
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    proposal_id: Mapped[str] = mapped_column(String(36))
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default="ISSUED")
    provider_ref: Mapped[str] = mapped_column(String(100), unique=True)
    issued_by: Mapped[str] = mapped_column(String(36))
    ledger_ack: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)   # giao dịch ledger ghi cho request này
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Cổng xác minh công khai (pay_0002): mã 8 ký tự duy nhất; tên người duyệt ĐÃ CHE + số hoá đơn lưu sẵn lúc phát hành
    # để tra mã không phải gọi service khác (không lộ dữ liệu khách, không phụ thuộc identity khi khách đang kiểm tra).
    verify_code: Mapped[str] = mapped_column(String(8), unique=True, index=True, default=lambda: _new_verify_code())
    approver_name_masked: Mapped[str | None] = mapped_column(String(120), nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(50), nullable=True)


def _new_verify_code() -> str:
    from payment_service.verify import new_code     # tránh import vòng (verify → events → models)
    return new_code()


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)
