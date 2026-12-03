"""Schema API của case-service — CHÉP NGUYÊN từ monolith app/schemas/api.py (frontend không phải đổi)."""
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field




class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


CaseStatus = Literal["NEW", "INVESTIGATING", "WAITING_EVIDENCE", "DISPUTED", "EXTENDED", "PROPOSED", "IN_PAYMENT", "RESOLVED", "CLOSED"]
ActionType = Literal["collect_remaining", "wait_verification", "stop_reminder", "request_evidence", "escalate_approval"]
Role = Literal["admin", "manager", "finance_staff"]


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


class PaymentRequestOut(ORM):
    id: str
    invoice_id: str
    proposal_id: str
    amount: int
    status: str
    provider_ref: str
    issued_by: str
    created_at: datetime


class LetterIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)
    idempotency_key: str = Field(min_length=8, max_length=64)
    agent_run_id: str | None = Field(default=None, max_length=36)


class LetterOut(BaseModel):
    id: str
    idempotency_key: str | None = None
    case_id: str
    to: str
    cc: str | None = None
    delivered_to: str | None = None
    subject: str
    body: str
    status: str
    approved_by: str
    approved_at: datetime
    attempts: int
    last_error: str | None = None
    sent_at: datetime | None = None
    agent_run_id: str | None = None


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


class DashboardOut(BaseModel):
    overdue_balance_total: int
    open_cases: int
    cases_by_status: dict[str, int]
    pending_proposals: int
    cases_by_recommended: dict[str, int]


# ---------- K3: biên lai khách gửi (chứng cứ do khách tự cung cấp — không đổi số dư)
ReceiptVerdict = Literal["KHOP", "KHONG_KHOP_NGHI_GIA", "CHO_XAC_MINH", "CHUA_TRICH_DUOC"]


class ReceiptOut(ORM):
    id: str
    case_id: str
    evidence_id: str
    filename: str
    mime: str
    size: int
    sha256: str
    uploaded_by: str
    created_at: datetime
    verdict: ReceiptVerdict
    source: Literal["llm", "manual"] | None = None
    extracted: dict[str, Any] | None = None
    llm_extracted: dict[str, Any] | None = None
    reasons: list[str] | None = None
    flags: list[str] | None = None
    matched_payment: dict[str, Any] | None = None
    llm_error: str | None = None
    llm_model: str | None = None
    checked_by: str | None = None
    checked_at: datetime | None = None


class ReceiptManualIn(BaseModel):
    """Nhân viên nhập tay khi mô hình không trích được / trích sai (0 lượt Gemini)."""
    amount: int = Field(gt=0, le=10 ** 13)
    txn_ref: str | None = Field(default=None, max_length=64)
    paid_at: str | None = Field(default=None, max_length=40)
    provider: str | None = Field(default=None, max_length=200)
