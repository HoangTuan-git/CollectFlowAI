// Ánh xạ dữ liệu agent đã có ⇒ trạng thái Glaux (docs/10 §6.2, §9.3, §9.4).
// Chưa có SSE từ agent-service: trang dựng lại các bước từ tool_traces của lượt chạy rồi phát lại theo thứ tự.
// Khi agent-service phát trường `state` qua SSE (việc còn lại, docs/10 §13), nguồn sự kiện đổi, ánh xạ giữ nguyên.
import type { AgentResult, CaseStatus, ToolTrace } from "@/api/types"
import type { GlauxExpression } from "@/vendor/glaux/glaux-mascot.mjs"

export type AgentEvent =
  | "case_opened" | "retrieval" | "rule_check" | "rule_block" | "evidence_found"
  | "approval_pending" | "limit_exceeded" | "payment_success" | "system_error" | "insufficient_evidence"

// Xưng hô (docs/10 §0, chủ dự án 02/12): agent mang hình Glaux nên ĐÔI KHI tự xưng "Glaux" — ở các khoảnh khắc then chốt
// (bắt đầu, tìm thấy căn cứ, đề xuất, thiếu căn cứ, lỗi). Dòng tiến trình giữ trung tính. Không xưng "mình" (giọng nghiệp vụ).
// Câu về tiền/kết quả kiểm tra giữ đúng nguồn: Rule Engine chặn là Rule Engine, không phải Glaux.
export const EVENT_LINE: Record<AgentEvent, string> = {
  case_opened: "Glaux đang đọc hồ sơ…",
  retrieval: "Đang đối chiếu hợp đồng và chính sách…",
  rule_check: "Rule Engine đang kiểm tra…",
  rule_block: "Rule Engine đã chặn một ghi nhận chưa đủ căn cứ",
  evidence_found: "Glaux tìm thấy căn cứ",
  approval_pending: "Glaux đã đề xuất, chờ bạn duyệt",
  limit_exceeded: "Vượt hạn mức của bạn, cần người duyệt có hạn mức cao hơn",
  payment_success: "Giao dịch đã được xác nhận thành công",
  system_error: "Glaux gặp lỗi hệ thống, hãy thử lại",
  insufficient_evidence: "Glaux chưa đủ căn cứ để đề xuất, cần bổ sung chứng từ",
}

const RETRIEVAL = new Set(["retrieve_policy", "search_case_documents", "query_case_graph", "graph_rag"])
const PROPOSE = new Set(["create_case_proposal", "submit_for_approval"])

function out(t: ToolTrace): Record<string, unknown> {
  return t.output && typeof t.output === "object" ? (t.output as Record<string, unknown>) : {}
}
function hits(o: Record<string, unknown>): number {
  for (const k of ["results", "chunks", "items", "documents", "hits"]) {
    const v = o[k]
    if (Array.isArray(v)) return v.length
  }
  return 0
}

/** Một bước tool ⇒ sự kiện agent. */
export function traceEvent(t: ToolTrace): AgentEvent {
  if (!t.ok) return "system_error"
  const o = out(t)
  if (t.tool === "check_rules") return o.status === "BLOCK" ? "rule_block" : "rule_check"
  if (RETRIEVAL.has(t.tool)) return hits(o) > 0 ? "evidence_found" : "retrieval"
  if (PROPOSE.has(t.tool)) return "approval_pending"
  return "case_opened"
}

/** Trạng thái cuối của một lượt chạy. */
export function resultEvent(r: AgentResult | null | undefined, runStatus: string): AgentEvent {
  if (!r || ["failed", "error"].includes(runStatus)) return "system_error"
  if (r.proposal_id) return r.guardrail_result?.status === "REQUIRE_APPROVAL" ? "limit_exceeded" : "approval_pending"
  if (r.stopped_reason && ["timeout", "error"].includes(r.stopped_reason)) return "system_error"
  if (r.guardrail_result?.status === "BLOCK") return "rule_block"
  return "insufficient_evidence"
}

/*
 * Chủ dự án 02/12: trên trang nghiệp vụ Glaux chỉ dùng 3 trạng thái tiêu biểu — CHỜ, LÀM VIỆC, HOÀN THÀNH.
 * Ý nghĩa chi tiết (chặn, thiếu căn cứ, lỗi…) do dòng chữ trạng thái đảm nhận, không do biểu cảm.
 */
export type GlauxMode = "idle" | "working" | "done"
/** biểu cảm tĩnh tương ứng 3 trạng thái */
export const MODE_EXPR: Record<GlauxMode, GlauxExpression> = { idle: "idle", working: "focus", done: "success" }

/** Kết thúc một lượt chạy ⇒ hoàn thành (có đề xuất/căn cứ) hoặc quay về chờ (lỗi, bị chặn, thiếu căn cứ: chữ sẽ nói rõ). */
export function eventMode(ev: AgentEvent): GlauxMode {
  return ev === "approval_pending" || ev === "limit_exceeded" || ev === "payment_success" || ev === "evidence_found" ? "done" : "idle"
}

/** Icon trạng thái hồ sơ trong danh sách (§9.4, rút còn 3 trạng thái). null = không hiện icon để đỡ rối mắt. */
export function caseFace(s: CaseStatus): GlauxExpression | null {
  switch (s) {
    case "PROPOSED":            // chờ duyệt
    case "WAITING_EVIDENCE":
    case "DISPUTED": return MODE_EXPR.idle
    case "INVESTIGATING":
    case "IN_PAYMENT": return MODE_EXPR.working
    case "RESOLVED":
    case "CLOSED": return MODE_EXPR.done
    default: return null
  }
}

/** Chú thích khi rê chuột vào icon Glaux ở danh sách hồ sơ: MỘT câu ngắn "AI …: <việc>" (chủ dự án 03/12). */
export function caseFaceTip(s: CaseStatus): string {
  switch (s) {
    case "PROPOSED": return "AI đang xử lý: Đề xuất đã gửi, chờ người có thẩm quyền duyệt."
    case "WAITING_EVIDENCE": return "AI đang xử lý: Còn thiếu chứng cứ để kết luận."
    case "DISPUTED": return "AI đang xử lý: Khách đang tranh chấp khoản này, cần rà soát trước khi thu."
    case "INVESTIGATING": return "AI đang xử lý: Đang điều tra hồ sơ."
    case "IN_PAYMENT": return "AI đang xử lý: Đã gửi yêu cầu thanh toán, chờ tiền về."
    case "RESOLVED":
    case "CLOSED": return "AI đã xử lý xong hồ sơ này."
    default: return ""
  }
}
