"""Mô hình dữ liệu (hợp đồng §1). id = UUID chuỗi; thời gian = UTC (naive); tiền = số nguyên VND."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def uid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _pk():
    return mapped_column(String(36), primary_key=True, default=uid)


def _fk(target: str, nullable: bool = False):
    return mapped_column(String(36), ForeignKey(target), nullable=nullable)


class User(Base):
    """BẢN SAO chỉ-đọc của người dùng (D15, docs/09 M1): nguồn đúng là identity-service; bản sao được cập nhật bằng sự kiện
    `user.upserted` và từ claim của JWT đã kiểm chữ ký. KHÔNG có mật khẩu. Giữ để tra tên + khoá ngoại owner_id…"""
    __tablename__ = "users"
    id: Mapped[str] = _pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))  # admin | finance_staff
    approval_limit: Mapped[int] = mapped_column(BigInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    contact_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assigned_staff_id: Mapped[str | None] = _fk("users.id", True)


class Contract(Base):
    __tablename__ = "contracts"
    id: Mapped[str] = _pk()
    customer_id: Mapped[str] = _fk("customers.id")
    code: Mapped[str] = mapped_column(String(50), unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(50), nullable=True)


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[str] = _pk()
    contract_id: Mapped[str] = _fk("contracts.id")
    invoice_no: Mapped[str] = mapped_column(String(50), unique=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    due_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="VND")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "provider_ref", name="uq_payments_provider_ref"),)
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = _fk("invoices.id")
    provider: Mapped[str] = mapped_column(String(20))  # bank | momo_mock | manual
    provider_ref: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20))  # SUCCESS | PENDING | FAILED | UNKNOWN
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Adjustment(Base):
    __tablename__ = "adjustments"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = _fk("invoices.id")
    amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str | None] = _fk("users.id", True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Agreement(Base):
    __tablename__ = "agreements"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = _fk("invoices.id")
    type: Mapped[str] = mapped_column(String(20))  # extension | installment | exception
    new_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20))  # requested | approved | rejected
    approved_by: Mapped[str | None] = _fk("users.id", True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Dispute(Base):
    __tablename__ = "disputes"
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = _fk("invoices.id")
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | resolved
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DebtCase(Base):
    __tablename__ = "debt_cases"
    # Tối đa 1 case đang mở mỗi invoice (ràng buộc cả ở DB lẫn service)
    __table_args__ = (
        Index(
            "uq_debt_cases_open_invoice", "invoice_id", unique=True,
            postgresql_where=text("status NOT IN ('RESOLVED','CLOSED')"),
            sqlite_where=text("status NOT IN ('RESOLVED','CLOSED')"),
        ),
    )
    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    invoice_id: Mapped[str] = _fk("invoices.id")
    owner_id: Mapped[str] = _fk("users.id")
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CustomerResponse(Base):
    __tablename__ = "customer_responses"
    id: Mapped[str] = _pk()
    case_id: Mapped[str] = _fk("debt_cases.id")
    text: Mapped[str] = mapped_column(Text)  # dữ liệu KHÔNG đáng tin
    channel: Mapped[str] = mapped_column(String(10))  # email | phone | portal
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Lệch hợp đồng (bổ sung): cờ "khách khai đã trả" do staff/agent đánh dấu, nguồn của customer_claims_paid
    claims_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    # D14 (UC08): ý định rút từ văn bản. None = chưa phân tích. Nguồn: staff | agent | keyword (baseline A).
    # Ý định do staff đặt KHÔNG bị agent/keyword ghi đè. agent/keyword phải kèm trích nguyên văn (intent_quotes).
    intents: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    intent_quotes: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    intent_source: Mapped[str | None] = mapped_column(String(10), nullable=True)
    intent_by: Mapped[str | None] = _fk("users.id", True)
    intent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = _pk()
    case_id: Mapped[str] = _fk("debt_cases.id")
    ref_type: Mapped[str] = mapped_column(String(20))  # payment | contract | document | note
    ref_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Proposal(Base):
    __tablename__ = "proposals"
    id: Mapped[str] = _pk()
    case_id: Mapped[str] = _fk("debt_cases.id")
    type: Mapped[str] = mapped_column(String(30))
    amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    rule_result: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    created_by: Mapped[str] = _fk("users.id")
    agent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = _pk()
    proposal_id: Mapped[str] = _fk("proposals.id")
    decision: Mapped[str] = mapped_column(String(20))  # APPROVED | REJECTED
    approver_id: Mapped[str] = _fk("users.id")
    # D15 M2: phiên bản chính sách nằm ở document-service ⇒ chỉ lưu id (không khoá ngoại); B5 vẫn lưu id + phiên bản
    policy_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    policy_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    policy_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PaymentRequest(Base):
    __tablename__ = "payment_requests"
    # Tối đa 1 request ISSUED/PENDING mỗi invoice (ràng buộc cả ở DB lẫn service)
    __table_args__ = (
        Index(
            "uq_payment_requests_open_invoice", "invoice_id", unique=True,
            postgresql_where=text("status IN ('ISSUED','PENDING')"),
            sqlite_where=text("status IN ('ISSUED','PENDING')"),
        ),
    )
    id: Mapped[str] = _pk()
    invoice_id: Mapped[str] = _fk("invoices.id")
    proposal_id: Mapped[str] = _fk("proposals.id")
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default="ISSUED")
    provider_ref: Mapped[str] = mapped_column(String(100), unique=True)
    issued_by: Mapped[str] = _fk("users.id")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = _pk()
    actor_id: Mapped[str | None] = _fk("users.id", True)
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = _pk()
    case_id: Mapped[str] = _fk("debt_cases.id")
    user_id: Mapped[str] = _fk("users.id")
    mode: Mapped[str] = mapped_column(String(10))  # llm | rules
    status: Mapped[str] = mapped_column(String(10), default="running")  # running | done | failed
    question: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ToolTrace(Base):
    __tablename__ = "tool_traces"
    id: Mapped[str] = _pk()
    run_id: Mapped[str] = _fk("agent_runs.id")
    step: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(50))
    args: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    output: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)  # đã cắt ≤ 4 KB
    ms: Mapped[int] = mapped_column(Integer, default=0)


class LlmTaskLog(Base):
    __tablename__ = "llm_task_logs"
    id: Mapped[str] = _pk()
    run_id: Mapped[str | None] = _fk("agent_runs.id", True)
    model: Mapped[str] = mapped_column(String(100))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------- Graph RAG (docs/07 §8.2, D11–D13)


class GraphOutbox(Base):
    """Hàng đợi đồng bộ Postgres → Neo4j, ghi trong CÙNG giao dịch với thay đổi dữ liệu (§8.3)."""
    __tablename__ = "graph_outbox"
    __table_args__ = (Index("ix_graph_outbox_pending", "processed_at", "created_at"),)
    id: Mapped[str] = _pk()
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(36))
    op: Mapped[str] = mapped_column(String(10))  # upsert | delete
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


# D15 (docs/09 M1): bảng inbox chống lặp cho sự kiện nhận từ service khác (collectflow_common.inbox)
from collectflow_common.inbox import make_inbox_model  # noqa: E402

Inbox = make_inbox_model(Base)


# D15 (docs/09 M2): outbox sự kiện của monolith (graph.*, chunk.source_* của phản hồi khách) → Redis Streams
from collectflow_common.outbox import make_outbox_model  # noqa: E402

Outbox = make_outbox_model(Base)
