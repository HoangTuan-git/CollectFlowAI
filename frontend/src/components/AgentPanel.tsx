// Bảng agent có Glaux (docs/10 §9.2–9.3): Glaux 56px + dòng trạng thái aria-live + nhật ký từng bước.
// Chưa có SSE: khi lượt chạy xong, nhật ký dựng từ tool_traces và phát lại theo thứ tự (mỗi bước giữ ≥ 600 ms
// như agent-bridge.js); trong lúc chờ, dòng trạng thái chỉ nói agent đang chạy. Phát lại xong ⇒ thu gọn danh sách bước (bấm để mở lại).
import { useEffect, useState } from "react"
import type { AgentRun, ToolTrace } from "@/api/types"
import Glaux from "./Glaux"
import { EVENT_LINE, eventMode, resultEvent, traceEvent, type AgentEvent, type GlauxMode } from "./glauxAgent"

// Tên bước bằng lời thường — KHÔNG hiện tên hàm tool cho người dùng (chủ dự án 03/12). Tool mới chưa có tên ⇒ "Bước phân tích".
const TOOL_LABEL: Record<string, string> = {
  load_case: "Đọc hồ sơ công nợ",
  inspect_payments: "Kiểm tra giao dịch thanh toán",
  inspect_agreements: "Kiểm tra thoả thuận và tranh chấp",
  inspect_timeline: "Đọc phản hồi của khách và lịch sử hồ sơ",
  inspect_receipts: "Đối chiếu biên lai khách gửi",
  check_rules: "Kiểm tra theo quy tắc thu hồi",
  retrieve_policy: "Truy xuất chính sách",
  search_case_documents: "Tìm trong văn bản hồ sơ",
  query_case_graph: "Tra cứu quan hệ trong hồ sơ",
  graph_rag: "Tra cứu chính sách và văn bản liên quan",
  record_response_intent: "Ghi nhận ý định trong phản hồi của khách",
  create_case_proposal: "Tạo đề xuất",
  submit_for_approval: "Gửi đề xuất đi duyệt",
}
const MARK: Record<AgentEvent, { c: string; s: string }> = {
  case_opened: { c: "bg-emerald-50 text-emerald-700", s: "✓" },
  retrieval: { c: "bg-emerald-50 text-emerald-700", s: "✓" },
  rule_check: { c: "bg-emerald-50 text-emerald-700", s: "✓" },
  evidence_found: { c: "bg-amber-50 text-amber-800", s: "★" },
  rule_block: { c: "bg-amber-50 text-amber-800", s: "!" },
  approval_pending: { c: "bg-amber-50 text-amber-800", s: "!" },
  limit_exceeded: { c: "bg-amber-50 text-amber-800", s: "!" },
  payment_success: { c: "bg-emerald-50 text-emerald-700", s: "✓" },
  insufficient_evidence: { c: "bg-slate-100 text-slate-600", s: "–" },
  system_error: { c: "bg-rose-50 text-rose-700", s: "✕" },
}
const RULE_STATUS: Record<string, string> = { PASS: "đạt", BLOCK: "bị chặn", REQUIRE_APPROVAL: "cần phê duyệt" }
function stepText(t: ToolTrace, ev: AgentEvent): string {
  const base = TOOL_LABEL[t.tool] ?? "Bước phân tích"
  if (!t.ok) return `${base}: chưa thực hiện được`
  const o = (t.output && typeof t.output === "object" ? t.output : {}) as Record<string, unknown>
  if (t.tool === "check_rules" && typeof o.status === "string") return `${base}: ${RULE_STATUS[o.status] ?? o.status}`
  if (ev === "evidence_found") return `${base}: tìm thấy căn cứ`
  return base
}

interface Props { running: boolean; run: AgentRun | null; error: string | null }

export default function AgentPanel({ running, run, error }: Props) {
  const [shown, setShown] = useState(0)
  const [open, setOpen] = useState(true)
  const traces = run?.tool_traces ?? []
  // phát lại các bước của lượt chạy vừa xong
  useEffect(() => {
    setShown(0); setOpen(true)
    if (!run) return
    let i = 0
    const id = window.setInterval(() => { i += 1; setShown(i); if (i > run.tool_traces.length) { window.clearInterval(id); setOpen(false) } }, 650)
    return () => window.clearInterval(id)
  }, [run])

  // 3 trạng thái (chủ dự án 02/12): chờ → làm việc (đang chạy + phát lại các bước) → hoàn thành / về chờ. Chữ nói chi tiết.
  let mode: GlauxMode = "idle"
  let line = "Glaux sẵn sàng. Chọn một hồ sơ rồi bấm “Bắt đầu điều tra”."
  if (running) {
    mode = "working"
    line = "Glaux đang điều tra…"
  } else if (error) {
    line = EVENT_LINE.system_error
  } else if (run) {
    if (shown < traces.length) {
      const t = traces[Math.max(0, shown - 1)]
      mode = "working"
      line = shown === 0 ? EVENT_LINE.case_opened : EVENT_LINE[traceEvent(t)]
    } else {
      const ev = resultEvent(run.run.result, run.run.status)
      mode = eventMode(ev); line = EVENT_LINE[ev]
    }
  }
  const state = mode === "done" ? "done" : mode === "working" ? "working" : "idle"

  return (
    <section className="rounded-2xl border border-line bg-surface p-4" aria-label="Bảng agent">
      <div className="flex items-center gap-3">
        <Glaux size={56} state={state} interactive={false} label={`Glaux: ${line}`} />
        <div className="min-w-0">
          <div className="text-sm font-semibold text-fg">Glaux</div>
          <p className="text-sm text-muted" aria-live="polite">{line}</p>
        </div>
      </div>
      {run && traces.length > 0 && shown > traces.length && (
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="mt-3 flex w-full items-center gap-1.5 border-t border-line pt-3 text-left text-xs font-medium text-muted hover:text-fg">
          <span aria-hidden="true" className={`inline-block transition-transform ${open ? "rotate-90" : ""}`}>▸</span>
          {open ? "Thu gọn các bước" : `Xem ${traces.length} bước agent đã chạy`}
        </button>
      )}
      {run && traces.length > 0 && open && (
        <ol className={`mt-3 space-y-1.5 ${shown > traces.length ? "" : "border-t border-line pt-3"}`}>
          {traces.slice(0, shown).map((t) => {
            const ev = traceEvent(t)
            return (
              <li key={t.id} className="flex items-start gap-2 text-sm text-slate-600">
                <span className={`mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full text-[10px] font-bold ${MARK[ev].c}`}>{MARK[ev].s}</span>
                <span>{stepText(t, ev)}</span>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
