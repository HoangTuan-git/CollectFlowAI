// Kiểu dữ liệu khớp backend/app/schemas/api.py (OpenAPI).
export type Role = "admin" | "manager" | "finance_staff"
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
export interface AuditLog { id: string; actor_id: string | null; action: string; entity: string; entity_id: string | null; before: unknown; after: unknown; at: string; producer?: string | null; category?: AuditCategory | null }
// K22: phần nhật ký theo vai trò — Quản trị: nghiep_vu (+ nguoi_dung, bao_mat hồ sơ); quản trị hệ thống: he_thong/bao_mat/nguoi_dung
export type AuditCategory = "nghiep_vu" | "nguoi_dung" | "bao_mat" | "he_thong"
export interface Dashboard {
  overdue_balance_total: number; open_cases: number; cases_by_status: Record<string, number>; pending_proposals: number; cases_by_recommended: Record<string, number>
}
// K2 — thư giải trình số dư gửi khách (bản nháp do code điền từ dữ liệu tool). Nhân viên đọc + duyệt rồi case-service gửi
// qua email (POST /cases/{id}/emails, 03/12); agent không bao giờ tự gửi.
export interface OutgoingLetter {
  id: string; case_id: string; to: string; cc: string | null; delivered_to: string | null; subject: string; body: string; status: "QUEUED" | "SENDING" | "SENT" | "FAILED"
  approved_by: string; approved_at: string; attempts: number; last_error: string | null; sent_at: string | null; agent_run_id: string | null
  idempotency_key?: string | null
}
export interface ThuGiaiTrinh {
  san_sang: boolean; loai: string | null; tieu_de: string; noi_dung: string
  can_cu: { gia_tri: string; nguon: string }[]; ghi_chu: string[]; tu_dong_gui: false
}

// ---- Cổng xác minh yêu cầu thanh toán, tầng 1 (đặc tả bản nộp P1): POST /api/public/verify {code} — công khai, chỉ đọc.
export type VerifyOutcome = "VALID" | "ALREADY_PAID" | "EXPIRED" | "NOT_FOUND"
export interface PublicVerifyResult {
  ket_qua: VerifyOutcome
  hop_le: boolean; ma_goi_y: string | null; trang_thai: string | null; so_tien: number | null; so_hoa_don: string | null; han: string | null
  doanh_nghiep: string; nguoi_duyet: string | null; phat_hanh_luc: string | null; co_the_thanh_toan: boolean; canh_bao: string[]
}
/** Payment request kèm thông tin xác minh. `verify_code`/`verify_url` CHỈ có trong response PHÁT HÀNH (mã rõ trả một lần;
 *  DB chỉ lưu hash) — liệt kê / xem lại chỉ có `verify_hint` (2 ký tự cuối để đối chiếu khi khách gọi). */
export interface PaymentRequestWithVerify extends PaymentRequest {
  verify_code: string | null; verify_url: string | null; verify_hint: string | null; due_at: string | null
}

// ---- K3 — biên lai khách gửi: trích bằng LLM đọc ảnh (hoặc nhập tay) + đối chiếu với sổ BẰNG CODE. Chỉ là chứng cứ, không đổi số dư.
export type ReceiptVerdict = "KHOP" | "KHONG_KHOP_NGHI_GIA" | "CHO_XAC_MINH" | "CHUA_TRICH_DUOC"
export interface ReceiptFields {
  amount: number | null; txn_ref: string | null; paid_at: string | null; paid_at_text: string | null; amount_in_words: string | null
  provider: string | null; receiver_name: string | null; receiver_account: string | null; status_text: string | null
  is_receipt: boolean | null; anomalies: string[]; problems: string[]
}
export interface ReceiptCheck {
  id: string; case_id: string; evidence_id: string; filename: string; mime: string; size: number; sha256: string
  uploaded_by: string; created_at: string; verdict: ReceiptVerdict; source: "llm" | "manual" | null
  extracted: ReceiptFields | null; llm_extracted: ReceiptFields | null; reasons: string[] | null; flags: string[] | null
  matched_payment: { id: string; provider: string; provider_ref: string; amount: number; status: string; verified_at: string | null; created_at: string } | null
  llm_error: string | null; llm_model: string | null; checked_by: string | null; checked_at: string | null
}
export interface ReceiptManualIn { amount: number; txn_ref?: string | null; paid_at?: string | null; provider?: string | null }

// ---- Thanh toán MoMo MOCK công khai: POST /api/public/pay {code, ket_qua} — chỉ request ISSUED còn hạn, số tiền lấy từ request.
export interface PublicMockPayResult { ma_goi_y: string | null; trang_thai: string; so_tien: number; da_ghi_so: boolean; thong_diep: string }

// ---- Cổng xác minh tầng 2 (đặc tả P2): OTP gửi tới liên hệ ĐÃ LƯU (che bớt); bản demo trả OTP để hiện "Mô phỏng SMS".
export interface PortalOtpOut { gui_toi: string; het_han_sau_giay: number; mo_phong: boolean; otp_mo_phong: string | null }
export interface PortalCaseDetail {
  doanh_nghiep: string
  hoa_don: { so_hoa_don: string | null; so_tien: number | null; han: string | null }
  da_thanh_toan_xac_minh: number | null; con_phai_tra: number | null
  lich_su_thanh_toan: { so_tien: number; ma_giao_dich: string | null; xac_minh_luc: string }[]
  yeu_cau: { so_tien: number; trang_thai: string; han: string | null; ma_goi_y: string | null }
  thu_giai_trinh: { noi_dung: string; duyet_luc?: string | null; tieu_de?: string; cho_ma_xac_minh?: string | null } | null
  ghi_chu: string
}

// ---- K11 — điều tra HÀNG LOẠT (agent-service /agent-batches): chạy NỀN bằng đúng luồng điều tra thường; chỉ tạo/gửi đề xuất.
export type BatchStatus = "queued" | "running" | "done" | "cancelled" | "failed"
export type BatchItemStatus = "queued" | "running" | "done" | "failed" | "skipped" | "rejected" | "cancelled"
export interface BatchItem {
  id: string; ord: number; case_ref: string; case_id: string | null; case_code: string | null; status: BatchItemStatus
  run_id: string | null; error: string | null
  summary: { action: string | null; amount: number | null; proposal_id: string | null; guardrail: string | null; answer: string } | null
  started_at: string | null; finished_at: string | null
}
export interface AgentBatch {
  id: string; user_id: string; mode: "rules" | "llm"; status: BatchStatus; total: number
  done_count: number; failed_count: number; skipped_count: number; finished_count: number
  max_calls: number | null; calls_used: number; stop_reason: string | null; token_exp: string | null
  created_at: string; started_at: string | null; finished_at: string | null
  items?: BatchItem[]; canh_bao?: string; bo_lai?: number
}
export interface AgentBatchIn { case_ids?: string[]; chon?: "cua_toi_moi"; mode: "rules" | "llm"; max_calls?: number }

// ---- K12/P4 — thư giải trình có luồng duyệt (agent-service /cases/{ref}/letters, /letters/{id}). `facts` = số tiền/ngày/mã
// máy chủ dùng để KIỂM bản LLM và bản sửa (lệch ⇒ 422); `evidence` = chip căn cứ (giá trị → nguồn trong dữ liệu tool).
export type LetterStatus = "DRAFT" | "APPROVED" | "REJECTED"
export interface ExplanationLetter {
  id: string; run_id: string | null; case_id: string; case_code: string | null; owner_id: string | null
  status: LetterStatus; loai: string | null; title: string; content: string; template_content: string
  facts: { so_tien: string[]; ngay: string[]; ma: string[]; ten: string[]; duong_dan: string; cho_ma_xac_minh: string }
  evidence: { gia_tri: string; nguon: string }[]; source: "template" | "llm" | "edited"; source_note: string | null
  created_by: string; created_at: string; updated_by: string | null; updated_at: string | null
  decided_by: string | null; decided_at: string | null; decision_note: string | null
}
