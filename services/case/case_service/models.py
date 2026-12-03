"""Bảng của case-service (D15, docs/09 M4): hồ sơ, phản hồi khách (+ ý định D14), chứng cứ — chuyển từ monolith, GIỮ id.

`debt_cases.contract_id/customer_id/invoice_no` = sự thật BẤT BIẾN của hoá đơn chép lúc mở hồ sơ (hoá đơn không đổi hợp
đồng): nhờ vậy case-service trả `owners` theo hoá đơn/hợp đồng/khách (B8) mà không hỏi ai. KHÔNG chép tiền (B2).
`users` = BẢN SAO chỉ-đọc từ identity (tên người phụ trách, nút Staff). Không khoá ngoại sang service khác."""
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.inbox import make_inbox_model
from collectflow_common.outbox import make_outbox_model
from collectflow_common.projq import make_pending_model

PRODUCER = "case"


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    approval_limit: Mapped[int] = mapped_column(BigInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class DebtCase(Base):
    __tablename__ = "debt_cases"
    __table_args__ = (
        Index("uq_debt_cases_open_invoice", "invoice_id", unique=True,
              postgresql_where=text("status NOT IN ('RESOLVED','CLOSED')"),
              sqlite_where=text("status NOT IN ('RESOLVED','CLOSED')")),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    invoice_id: Mapped[str] = mapped_column(String(36))
    invoice_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    contract_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    owner_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CustomerResponse(Base):
    __tablename__ = "customer_responses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("debt_cases.id"))
    text: Mapped[str] = mapped_column(Text)  # dữ liệu KHÔNG đáng tin
    channel: Mapped[str] = mapped_column(String(10))
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    claims_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    intents: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    intent_quotes: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    intent_source: Mapped[str | None] = mapped_column(String(10), nullable=True)
    intent_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    intent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("debt_cases.id"))
    ref_type: Mapped[str] = mapped_column(String(20))
    ref_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ReceiptCheck(Base):
    """K3: ảnh biên lai khách gửi + kết quả trích (LLM đọc ảnh hoặc nhân viên nhập tay) + đối chiếu với sổ (bằng code).
    CHỈ là chứng cứ do khách tự cung cấp — KHÔNG đổi số dư/giao dịch/trạng thái thanh toán (B1/B2). Ảnh lưu trong DB (≤ 4 MB,
    `deferred`: danh sách không tải ảnh). `matched_payment` = ẢNH CHỤP giao dịch của ledger lúc đối chiếu (để hiển thị/kiểm
    toán), không phải bản sao sổ — số dư vẫn chỉ hỏi ledger."""
    __tablename__ = "receipt_checks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("debt_cases.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"))
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(30))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    verdict: Mapped[str] = mapped_column(String(30), default="CHUA_TRICH_DUOC")
    source: Mapped[str | None] = mapped_column(String(10), nullable=True)            # llm | manual
    extracted: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)      # dùng để đối chiếu
    llm_extracted: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)  # bản mô hình đọc (giữ nguyên)
    reasons: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    flags: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    matched_payment: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    llm_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    checked_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OutgoingLetter(Base):
    """Thư gửi khách qua email (chủ dự án 03/12). Nhân viên ĐỌC + DUYỆT rồi mới gửi — agent không bao giờ gửi (không có tool).
    Người nhận = liên hệ ĐÃ LƯU của khách (customer-service `contact_ref`), không phải địa chỉ nhân viên gõ. Gửi ở luồng nền
    (`letters.LetterSender`) — KHÔNG gửi trong giao dịch ghi. `idempotency_key` (do trình duyệt sinh mỗi lần mở bản nháp)
    duy nhất ⇒ bấm hai lần / mạng gửi lại vẫn chỉ MỘT thư. Không có cột tiền: thư không đổi số dư (B1/B2)."""
    __tablename__ = "outgoing_letters"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("debt_cases.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)   # bản nháp lấy từ lượt điều tra nào
    to_addr: Mapped[str] = mapped_column(String(255))                              # khách (liên hệ đã lưu)
    cc_addr: Mapped[str | None] = mapped_column(String(255), nullable=True)        # nhân viên duyệt (CC + Reply-To)
    from_name: Mapped[str | None] = mapped_column(String(255), nullable=True)      # "Tên nhân viên - GlauxFlow"
    delivered_to: Mapped[str | None] = mapped_column(String(255), nullable=True)   # nơi thư THẬT SỰ tới (chế độ thử ⇒ người duyệt)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    body_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), default="QUEUED")                 # QUEUED | SENDING | SENT | FAILED
    approved_by: Mapped[str] = mapped_column(String(36))
    approved_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)
Pending = make_pending_model(Base)
