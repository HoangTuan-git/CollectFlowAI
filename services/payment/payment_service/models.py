"""Bảng của payment-service (D15, docs/09 M3): yêu cầu thanh toán (chuyển từ monolith). B4: tối đa MỘT request đang mở
(ISSUED/PENDING) mỗi hoá đơn — chỉ mục duy nhất từng phần. `ledger_ack`: sổ công nợ (monolith → ledger) đã ghi giao dịch
SUCCESS của request này chưa; SUCCEEDED mà chưa ack vẫn tính là "đang mở" (docs/08 §6.2 bước 3)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, String, event, text
from sqlalchemy.ext.hybrid import Comparator, hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from payment_service import codes
from payment_service.config import settings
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
    # Cổng xác minh công khai. pay_0003 (đặc tả P1): DB CHỈ lưu HMAC của mã (`verify_code_hash`) + 2 ký tự cuối (`hint`);
    # mã rõ chỉ trả về một lần lúc phát hành. Tên người duyệt ĐÃ CHE + số hoá đơn lưu sẵn lúc phát hành để tra mã không phải
    # gọi service khác (không lộ dữ liệu khách, không phụ thuộc identity khi khách đang kiểm tra).
    verify_code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    verify_code_hint: Mapped[str | None] = mapped_column(String(2), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)              # hạn thanh toán của yêu cầu
    verify_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)   # mặc định due_at + 7 ngày
    verify_failed_attempts: Mapped[int] = mapped_column(Integer, default=0)                # sai OTP (tầng 2, P2)
    verify_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    # OTP tầng 2 (pay_0004): CHỈ lưu HMAC của OTP + hạn; dùng một lần (xoá khi xác nhận đúng).
    otp_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approver_name_masked: Mapped[str | None] = mapped_column(String(120), nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # `verify_code`: thuộc tính ẢO (không có cột). Gán mã rõ ⇒ lưu hash + hint, giữ mã rõ CHỈ trên đối tượng trong bộ nhớ
    # (để response phát hành trả về một lần). So sánh trong truy vấn (`PaymentRequest.verify_code == "..."`) ⇒ so theo hash.
    @hybrid_property
    def verify_code(self) -> str | None:
        return self.__dict__.get("_verify_plain")

    @verify_code.inplace.setter
    def _verify_code_set(self, value: str | None) -> None:
        code = codes.normalize(value)
        self.__dict__["_verify_plain"] = code or None
        self.verify_code_hash = codes.hash_code(code)
        self.verify_code_hint = codes.hint(code)

    @verify_code.inplace.comparator
    @classmethod
    def _verify_code_cmp(cls) -> "_CodeComparator":
        return _CodeComparator(cls.verify_code_hash)


class _CodeComparator(Comparator[str]):
    def __eq__(self, other):  # type: ignore[override]
        return self.__clause_element__() == codes.hash_code(codes.normalize(other))


@event.listens_for(PaymentRequest, "before_insert")
def _fill_verify(_mapper, _conn, req: PaymentRequest) -> None:
    """Mọi đường tạo request (phát hành, seed, test) đều có mã + hạn, kể cả khi không truyền mã."""
    if not req.verify_code_hash:
        req.verify_code = codes.new_code()
    created = req.created_at or utcnow()
    if req.due_at is None:
        req.due_at = created + timedelta(days=settings.payment_window_days)
    if req.verify_expires_at is None:
        req.verify_expires_at = req.due_at + timedelta(days=settings.verify_grace_days)
    if req.verify_failed_attempts is None:
        req.verify_failed_attempts = 0
    if req.verify_locked is None:
        req.verify_locked = False


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)
