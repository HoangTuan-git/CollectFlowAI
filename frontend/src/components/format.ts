import type { ActionType, CaseStatus } from "@/api/types"

export const vnd = (n: number | null | undefined) => (n == null ? "-" : `${n.toLocaleString("vi-VN")} đ`)

export function fmtDate(s: string | null | undefined): string {
  if (!s) return "-"
  const d = new Date(s)
  if (isNaN(d.getTime())) return s
  // Ngày thuần (YYYY-MM-DD) không kèm giờ.
  return s.length <= 10 ? d.toLocaleDateString("vi-VN", { timeZone: "UTC" }) : d.toLocaleString("vi-VN")
}

export const CASE_STATUS_LABEL: Record<CaseStatus, string> = {
  NEW: "Mới",
  INVESTIGATING: "Đang điều tra",
  WAITING_EVIDENCE: "Chờ chứng cứ",
  DISPUTED: "Tranh chấp",
  EXTENDED: "Đã gia hạn",
  PROPOSED: "Đã đề xuất",
  IN_PAYMENT: "Đang thanh toán",
  RESOLVED: "Đã giải quyết",
  CLOSED: "Đã đóng",
}

export const ACTION_LABEL: Record<ActionType, string> = {
  collect_remaining: "Thu phần còn lại",
  wait_verification: "Chờ xác minh thanh toán",
  stop_reminder: "Dừng nhắc nợ",
  request_evidence: "Yêu cầu chứng cứ",
  escalate_approval: "Chuyển cấp duyệt",
}

export const PROPOSAL_STATUS_LABEL: Record<string, string> = {
  DRAFT: "Nháp",
  PENDING_APPROVAL: "Chờ duyệt",
  APPROVED: "Đã duyệt",
  REJECTED: "Đã từ chối",
}

export const PAYMENT_STATUS_LABEL: Record<string, string> = {
  SUCCESS: "Thành công (đã xác minh)",
  PENDING: "Đang chờ xác minh",
  FAILED: "Thất bại",
  UNKNOWN: "Không rõ",
}

export const REQUEST_STATUS_LABEL: Record<string, string> = {
  ISSUED: "Đã phát hành (CHƯA thu tiền)",
  PENDING: "Đang chờ kết quả (CHƯA thu tiền)",
  SUCCEEDED: "Đã thu tiền",
  FAILED: "Thất bại (chưa thu)",
  EXPIRED: "Hết hạn (chưa thu)",
  CANCELLED: "Đã huỷ",
}

export const FLAG_LABEL: Record<string, string> = {
  PAID_IN_FULL: "Đã trả đủ",
  PARTIAL_PAID: "Đã trả một phần",
  PENDING_PAYMENT: "Có khoản đang chờ xác minh",
  ACTIVE_EXTENSION: "Đang được gia hạn",
  OPEN_DISPUTE: "Có tranh chấp mở",
  OPEN_PAYMENT_REQUEST: "Có yêu cầu thanh toán đang mở",
  INSTALLMENT_REQUESTED: "Khách xin chia đợt",
  CUSTOMER_CLAIMS_PAID: "Khách khai đã trả (chưa xác minh)",
  CUSTOMER_DISPUTES: "Khách phản đối dịch vụ/số tiền (lời khách)",
  CUSTOMER_REQUESTS_TERMS: "Khách xin gia hạn/chia đợt (lời khách)",
  OVERDUE: "Quá hạn",
}

export const ROLE_LABEL: Record<string, string> = { admin: "Quản trị hệ thống", manager: "Kế toán trưởng", finance_staff: "Nhân viên tài chính" }

export const INTENT_LABEL: Record<string, string> = {
  claims_paid: "Khách khai đã trả", disputes_service: "Phàn nàn dịch vụ", disputes_amount: "Không đồng ý số tiền",
  requests_extension: "Xin lùi hạn", requests_installment: "Xin chia đợt", promises_to_pay: "Hứa sẽ trả",
}
// Hai chế độ của agent — MỘT nguồn tên + lời giải thích ngắn (tooltip) cho mọi màn hình. Mã nội bộ vẫn là "rules" | "llm".
export const MODE_LABEL: Record<string, string> = { rules: "Quy tắc", llm: "AI" }
export const MODE_TIP: Record<string, string> = {
  rules: "Quy tắc: đối chiếu hồ sơ với các quy tắc thu hồi cài sẵn. Nhanh, kết quả cố định, không tốn lượt AI.",
  llm: "AI: đọc hợp đồng, phụ lục, phản hồi của khách và chính sách để phân tích sâu hơn. Chậm hơn, tốn lượt AI.",
}
export const INTENT_SOURCE_LABEL: Record<string, string> = { staff: "nhân viên đặt", agent: "AI Agent rút", keyword: "từ khoá (quy tắc)" }
export const DOC_KIND_LABEL: Record<string, string> = {
  contract_text: "Hợp đồng", appendix: "Phụ lục", minutes: "Biên bản", email: "Email", receipt: "Chứng từ", other: "Khác",
}
export const NODE_LABEL: Record<string, string> = {
  DebtCase: "Hồ sơ", Invoice: "Hóa đơn", Contract: "Hợp đồng", Customer: "Khách hàng", Payment: "Giao dịch",
  PaymentRequest: "Yêu cầu TT", Agreement: "Thỏa thuận", Dispute: "Tranh chấp", CustomerResponse: "Phản hồi",
  Evidence: "Chứng cứ", Document: "Tài liệu", PolicyDocument: "Chính sách", PolicyVersion: "Phiên bản CS",
  Chunk: "Đoạn", AgentRun: "Lượt Agent", Proposal: "Đề xuất", Staff: "Nhân viên",
}
export const REL_LABEL: Record<string, string> = {
  HAS_CONTRACT: "có hợp đồng", HAS_INVOICE: "có hóa đơn", PAID_BY: "thanh toán bởi", HAS_CASE: "có hồ sơ",
  HAS_RESPONSE: "có phản hồi", GOVERNED_BY: "áp dụng", SUPPORTED_BY: "có chứng cứ", INVESTIGATED_IN: "được điều tra",
  HAS_PAYMENT_REQUEST: "có yêu cầu TT", HAS_AGREEMENT: "có thỏa thuận", HAS_DISPUTE: "có tranh chấp", ASSIGNED_TO: "giao cho",
  HAS_PROPOSAL: "có đề xuất", ATTACHED_TO: "đính kèm", HAS_VERSION: "phiên bản", SUPERSEDES: "thay thế", HAS_CHUNK: "đoạn",
  MENTIONS: "nhắc tới",
}
export const RETRIEVAL_MODE_LABEL: Record<string, string> = {
  graph_rag: "Graph RAG (đồ thị + ngữ nghĩa)", tu_khoa: "Từ khoá (chế độ quy tắc)", tu_khoa_du_phong: "Từ khoá (dự phòng: đồ thị không dùng được)",
}

// Tên hiển thị: bỏ phần trong ngoặc (vd "Quản trị viên (demo)" ⇒ "Quản trị viên").
export function displayName(full?: string | null): string {
  return (full ?? "").replace(/\([^)]*\)/g, "").replace(/\s+/g, " ").trim()
}

/** Tên khách / người để HIỂN THỊ: bỏ đúng nhãn "(giả lập)" và "(demo)" mà bộ dữ liệu gắn vào tên (chủ dự án 03/12:
 *  chân trang đã cảnh báo "Dữ liệu trong hệ thống chỉ là giả lập", gắn nhãn ở từng dòng làm hệ thống trông giả).
 *  CHỈ bỏ hai nhãn này — ngoặc khác là một phần của tên thật (vd "(Việt Nam)"). Dữ liệu gốc KHÔNG đổi. */
export function tenHienThi(name?: string | null): string {
  return (name ?? "").replace(/\s*\((giả lập|demo)\)/gi, "").replace(/\s+/g, " ").trim()
}
