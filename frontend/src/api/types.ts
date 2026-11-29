// Kiểu dữ liệu khớp backend/app/schemas/api.py (OpenAPI).
export type Role = "admin" | "finance_staff"
export type CaseStatus = "NEW" | "INVESTIGATING" | "WAITING_EVIDENCE" | "DISPUTED" | "EXTENDED" | "PROPOSED" | "IN_PAYMENT" | "RESOLVED" | "CLOSED"
export type ActionType = "collect_remaining" | "wait_verification" | "stop_reminder" | "request_evidence" | "escalate_approval"

export interface LoginUser { id: string; full_name: string; role: Role; approval_limit: number }
export interface LoginOut { access_token: string; token_type: string; user: LoginUser }
export interface UserOut { id: string; email: string; full_name: string; role: Role; approval_limit: number; active: boolean }

export interface Evaluation {
  balance: number; paid_verified: number; pending_amount: number; effective_due_date: string; overdue_days: number
  flags: string[]; recommended: ActionType; recommended_amount: number | null; reasons: string[]
}
export interface RuleResult { status: "PASS" | "BLOCK" | "REQUIRE_APPROVAL"; reasons: string[] }

export interface CaseSummary {
  id: string; code: string; status: CaseStatus; priority: string; owner_id: string; owner_name: string | null
  customer_code: string; customer_name: string; invoice_no: string; invoice_amount: number; due_date: string
  balance: number; overdue_days: number; recommended: ActionType; created_at: string; updated_at: string
}
export interface Payment { id: string; invoice_id: string; provider: string; provider_ref: string; amount: number; status: string; verified_at: string | null; created_at: string }
export interface Adjustment { id: string; amount: number; reason: string; approved_by: string | null; approved_at: string | null }
export interface Agreement { id: string; type: string; new_due_date: string | null; status: string; approved_by: string | null; note: string | null }
export interface Dispute { id: string; reason: string; status: string; created_at: string }
export type Intent = "claims_paid" | "disputes_service" | "disputes_amount" | "requests_extension" | "requests_installment" | "promises_to_pay"
export interface CustomerResponse {
  id: string; case_id: string; text: string; channel: string; received_at: string; claims_paid: boolean
  intents?: Intent[] | null; intent_quotes?: { intent: Intent; quote: string }[] | null; intent_source?: "staff" | "agent" | "keyword" | null; intent_at?: string | null
}
export interface DocumentOut {
  id: string; code: string; kind: string; title: string; customer_id: string | null; contract_id: string | null; case_id: string | null
  filename: string; mime: string; size: number; pages: number; status: string; effective_from: string | null; effective_to: string | null
  uploaded_by: string; approved_by: string | null; approved_at: string | null; created_at: string
}
export interface ChunkOut { id: string; ord: number; section: string; page: number | null; text: string; mentions: string[]; active: boolean; embedded: boolean }
export interface DocumentDetail extends DocumentOut { content: string; chunks: ChunkOut[] }
export interface PathStep { label: string; ten: string; rel: string | null }
export interface RetrievalHit {
  chunk_id?: string; source_type?: string; doc_code: string | null; title?: string | null; version?: string | null; section: string
  page?: number | null; text: string; cosine?: number; score?: number; hops?: number | null; path?: PathStep[]; nhan?: string
}
export interface RetrievalOut { results: RetrievalHit[]; ly_do?: string; che_do?: string }
export interface GraphNode { label: string; id: string; [k: string]: unknown }
export interface GraphEdge { from: string; rel: string; to: string; src?: string; [k: string]: unknown }
export interface GraphOut { nodes: GraphNode[]; edges: GraphEdge[]; ly_do?: string; luu_y?: string }
export interface Evidence { id: string; case_id: string; ref_type: string; ref_id: string | null; source: string | null; note: string | null; created_at: string }
export interface Proposal {
  id: string; case_id: string; type: ActionType; amount: number | null; reason: string; evidence_refs: unknown[]
  rule_result: { status?: string; reasons?: string[] }; status: string; created_by: string; agent_run_id: string | null; created_at: string
}
export interface PaymentRequest { id: string; invoice_id: string; proposal_id: string; amount: number; status: string; provider_ref: string; issued_by: string; created_at: string }
export interface TimelineItem { at: string; kind: string; summary: string; ref_id: string | null }
export interface CaseDetail {
  case: { id: string; code: string; invoice_id: string; owner_id: string; status: CaseStatus; priority: string; created_at: string; updated_at: string }
  owner: { id: string; full_name: string; email: string }
  customer: { id: string; code: string; name: string; contact_ref: string | null }
  contract: { id: string; code: string; start_date: string; end_date: string | null; terms_version: string | null }
  invoice: { id: string; invoice_no: string; amount: number; due_date: string; currency: string }
  payments: Payment[]; adjustments: Adjustment[]; agreements: Agreement[]; disputes: Dispute[]
  responses: CustomerResponse[]; evidence: Evidence[]; proposals: Proposal[]; payment_requests: PaymentRequest[]
  evaluation: Evaluation; timeline: TimelineItem[]
}
export interface CallbackOut { provider_ref: string; request_status: string; payment_id: string | null; payment_status: string | null; idempotent: boolean; case_status: string | null; balance: number }
export interface ToolTrace { id: string; run_id: string; step: number; tool: string; args: Record<string, unknown> | null; ok: boolean; error: string | null; output: unknown; ms: number }
export interface AgentResult {
  finding?: string[]; evidence_refs?: { type?: string; id?: string; note?: string; section?: string; page?: number | null }[]; uncertainties?: string[]
  recommended_action?: { type?: string; amount?: number | null; conditions?: string[]; deviation?: { from: string; to: string; docs: string[] } }
  stopped_reason?: string
  guardrail_result?: { status?: string; reasons?: string[] }; proposal_id?: string | null; answer?: string
  [k: string]: unknown
}
export interface AgentRun {
  run: { id: string; case_id: string; user_id: string; mode: string; status: string; question: string | null; result: AgentResult | null; started_at: string; finished_at: string | null }
  tool_traces: ToolTrace[]
}
export interface InvestigateOut { run_id: string; result?: AgentResult; [k: string]: unknown }
export interface PolicyVersion { id: string; document_id: string; version: string; effective_from: string; effective_to: string | null; status: string; content: string }
export interface PolicyDoc { id: string; code: string; title: string; versions: PolicyVersion[] }
export interface PolicyHit { doc_code: string; version: string; section: string; text: string }
export interface PolicySearch { results: PolicyHit[]; ly_do: string | null }
export interface ImportOut { created: number; errors: { row: number; message: string }[] }
export interface AuditLog { id: string; actor_id: string | null; action: string; entity: string; entity_id: string | null; before: unknown; after: unknown; at: string }
export interface Dashboard {
  overdue_balance_total: number; open_cases: number; cases_by_status: Record<string, number>; pending_proposals: number; cases_by_recommended: Record<string, number>
}
