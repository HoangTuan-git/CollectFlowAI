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
  OVERDUE: "Quá hạn",
}

export const ROLE_LABEL: Record<string, string> = { admin: "Quản trị", finance_staff: "Nhân viên tài chính" }
