"""Pydantic request/response (OpenAPI sinh từ đây — H02 đọc)."""
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


CaseStatus = Literal["NEW", "INVESTIGATING", "WAITING_EVIDENCE", "DISPUTED", "EXTENDED", "PROPOSED", "IN_PAYMENT", "RESOLVED", "CLOSED"]
ActionType = Literal["collect_remaining", "wait_verification", "stop_reminder", "request_evidence", "escalate_approval"]
Role = Literal["admin", "finance_staff"]


# ---- auth / users
class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORM):
    id: str
    email: str
    full_name: str
    role: Role
    approval_limit: int
    active: bool


class LoginUser(ORM):
    id: str
    full_name: str
    role: Role
    approval_limit: int


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: LoginUser


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=6)
    full_name: str
    role: Role
    approval_limit: int = 0


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: Role | None = None
    approval_limit: int | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=6)


# ---- case
class EvaluationOut(BaseModel):
    balance: int
    paid_verified: int
    pending_amount: int
    effective_due_date: date
    overdue_days: int
    flags: list[str]
    recommended: ActionType
    recommended_amount: int | None = None
    reasons: list[str]


class RuleResultOut(BaseModel):
    status: Literal["PASS", "BLOCK", "REQUIRE_APPROVAL"]
    reasons: list[str]


class CaseSummary(BaseModel):
    id: str
    code: str
    status: CaseStatus
    priority: str
    owner_id: str
    owner_name: str | None
    customer_code: str
    customer_name: str
    invoice_no: str
    invoice_amount: int
    due_date: date
    balance: int
    overdue_days: int
    recommended: ActionType
    created_at: datetime
    updated_at: datetime


class CaseOut(ORM):
    id: str
    code: str
    invoice_id: str
    owner_id: str
    status: CaseStatus
    priority: str
    created_at: datetime
    updated_at: datetime


class OwnerOut(ORM):
    id: str
    full_name: str
    email: str


class CustomerOut(ORM):
    id: str
    code: str
    name: str
    contact_ref: str | None = None


class ContractOut(ORM):
    id: str
    code: str
    start_date: date
    end_date: date | None = None
    terms_version: str | None = None


class InvoiceOut(ORM):
    id: str
    invoice_no: str
    amount: int
    due_date: date
    currency: str


class PaymentOut(ORM):
    id: str
    invoice_id: str
    provider: str
    provider_ref: str
    amount: int
    status: str
    verified_at: datetime | None = None
    created_at: datetime


class AdjustmentOut(ORM):
    id: str
    amount: int
    reason: str
    approved_by: str | None = None
    approved_at: datetime | None = None


class AgreementOut(ORM):
    id: str
    type: str
    new_due_date: date | None = None
    status: str
    approved_by: str | None = None
    note: str | None = None


class DisputeOut(ORM):
    id: str
    reason: str
    status: str
    created_at: datetime


class ResponseIn(BaseModel):
    text: str
    channel: Literal["email", "phone", "portal"]
    claims_paid: bool = False


class ResponseOut(ORM):
    id: str
    case_id: str
    text: str
    channel: str
    received_at: datetime
    claims_paid: bool
    intents: list[str] | None = None
    intent_quotes: list[dict] | None = None
    intent_source: str | None = None
    intent_at: datetime | None = None


class IntentsIn(BaseModel):
    """Staff đặt/sửa ý định của một phản hồi (D14). Ghi đè ý định do agent/từ khoá rút; agent không ghi đè lại."""
    intents: list[Literal["claims_paid", "disputes_service", "disputes_amount", "requests_extension",
                          "requests_installment", "promises_to_pay"]]


class EvidenceIn(BaseModel):
    ref_type: Literal["payment", "contract", "document", "note"]
    ref_id: str | None = None
    source: str | None = None
    note: str | None = None


class EvidenceOut(ORM):
    id: str
    case_id: str
    ref_type: str
    ref_id: str | None = None
    source: str | None = None
    note: str | None = None
    created_at: datetime


class StatusIn(BaseModel):
    status: CaseStatus


class ProposalCreate(BaseModel):
    case_id: str
    type: ActionType
    amount: int | None = None
    reason: str
    evidence_refs: list[Any] = []


class ProposalDecision(BaseModel):
    note: str | None = None


class ProposalOut(ORM):
    id: str
    case_id: str
    type: str
    amount: int | None = None
    reason: str
    evidence_refs: list[Any]
    rule_result: dict[str, Any]
    status: str
    created_by: str
    agent_run_id: str | None = None
    created_at: datetime


class PaymentRequestCreate(BaseModel):
    proposal_id: str


class PaymentRequestOut(ORM):
    id: str
    invoice_id: str
    proposal_id: str
    amount: int
    status: str
    provider_ref: str
    issued_by: str
    created_at: datetime


class CallbackIn(BaseModel):
    provider_ref: str
    result: Literal["SUCCESS", "FAILED", "PENDING"]


class CallbackOut(BaseModel):
    provider_ref: str
    request_status: str
    payment_id: str | None = None
    payment_status: str | None = None
    idempotent: bool
    case_status: str | None = None
    balance: int


class TimelineItem(BaseModel):
    at: datetime
    kind: str
    summary: str
    ref_id: str | None = None


class CaseDetail(BaseModel):
    case: CaseOut
    owner: OwnerOut
    customer: CustomerOut
    contract: ContractOut
    invoice: InvoiceOut
    payments: list[PaymentOut]
    adjustments: list[AdjustmentOut]
    agreements: list[AgreementOut]
    disputes: list[DisputeOut]
    responses: list[ResponseOut]
    evidence: list[EvidenceOut]
    proposals: list[ProposalOut]
    payment_requests: list[PaymentRequestOut]
    evaluation: EvaluationOut
    timeline: list[TimelineItem]


class InvestigateIn(BaseModel):
    question: str | None = None
    mode: Literal["llm", "rules"] | None = None


# ---- agent runs
class ToolTraceOut(ORM):
    id: str
    run_id: str
    step: int
    tool: str
    args: dict[str, Any] | None = None
    ok: bool
    error: str | None = None
    output: Any = None
    ms: int


class AgentRunBase(ORM):
    id: str
    case_id: str
    user_id: str
    mode: str
    status: str
    question: str | None = None
    result: dict[str, Any] | None = None
    started_at: datetime
    finished_at: datetime | None = None


class AgentRunOut(BaseModel):
    run: AgentRunBase
    tool_traces: list[ToolTraceOut]


# ---- policies
class PolicyDocCreate(BaseModel):
    code: str
    title: str


class PolicyVersionCreate(BaseModel):
    version: str
    effective_from: date
    effective_to: date | None = None
    content: str


class PolicyVersionOut(ORM):
    id: str
    document_id: str
    version: str
    effective_from: date
    effective_to: date | None = None
    status: str
    content: str


class PolicyDocOut(ORM):
    id: str
    code: str
    title: str
    versions: list[PolicyVersionOut] = []


class PolicyHit(BaseModel):
    doc_code: str
    version: str
    section: str
    text: str


class PolicySearchOut(BaseModel):
    results: list[PolicyHit]
    ly_do: str | None = None


# ---- admin / dashboard
class ImportError_(BaseModel):
    row: int
    message: str


class ImportOut(BaseModel):
    created: int
    errors: list[ImportError_]


class AuditOut(ORM):
    id: str
    actor_id: str | None = None
    action: str
    entity: str
    entity_id: str | None = None
    before: Any = None
    after: Any = None
    at: datetime


class DashboardOut(BaseModel):
    overdue_balance_total: int
    open_cases: int
    cases_by_status: dict[str, int]
    pending_proposals: int
    cases_by_recommended: dict[str, int]


# ---------- Tài liệu (Graph RAG §8.5)
class DocumentOut(ORM):
    id: str
    code: str
    kind: str
    title: str
    customer_id: str | None = None
    contract_id: str | None = None
    case_id: str | None = None
    filename: str
    mime: str
    size: int
    pages: int
    status: str
    effective_from: date | None = None
    effective_to: date | None = None
    uploaded_by: str
    approved_by: str | None = None
    approved_at: datetime | None = None
    created_at: datetime


class ChunkOut(ORM):
    id: str
    ord: int
    section: str
    page: int | None = None
    text: str
    mentions: list[str] = []
    active: bool
    embedded: bool = False


class DocumentDetail(DocumentOut):
    content: str
    chunks: list[ChunkOut] = []
