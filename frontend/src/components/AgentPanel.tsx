// Bảng agent có Glaux (docs/10 §9.2–9.3): Glaux 56px + dòng trạng thái aria-live + nhật ký từng bước.
// Chưa có SSE: khi lượt chạy xong, nhật ký dựng từ tool_traces và phát lại theo thứ tự (mỗi bước giữ ≥ 600 ms
// như agent-bridge.js); trong lúc chờ, dòng trạng thái chỉ nói đúng điều đang biết (agent đang chạy, bao lâu).
import { useEffect, useState } from "react"
import type { AgentRun, ToolTrace } from "@/api/types"
import Glaux from "./Glaux"
import { EVENT_LINE, eventMode, resultEvent, traceEvent, type AgentEvent, type GlauxMode } from "./glauxAgent"

const TOOL_LABEL: Record<string, string> = {
  check_rules: "Rule Engine kiểm tra",
  retrieve_policy: "Truy xuất chính sách",
  search_case_documents: "Tìm trong văn bản hồ sơ",
  query_case_graph: "Truy vấn đồ thị hồ sơ",
  graph_rag: "Truy xuất Graph RAG",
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
function stepText(t: ToolTrace, ev: AgentEvent): string {
  const base = TOOL_LABEL[t.tool] ?? t.tool
  if (!t.ok) return `${base}: lỗi${t.error ? ` (${t.error})` : ""}`
  const o = (t.output && typeof t.output === "object" ? t.output : {}) as Record<string, unknown>
  if (t.tool === "check_rules" && typeof o.status === "string") return `${base}: ${o.status}`
  if (ev === "evidence_found") return `${base}: tìm thấy căn cứ`
  return base
}

interface Props { running: boolean; elapsed: number; run: AgentRun | null; error: string | null }

export default function AgentPanel({ running, elapsed, run, error }: Props) {
  const [shown, setShown] = useState(0)
  const traces = run?.tool_traces ?? []
  // phát lại các bước của lượt chạy vừa xong
  useEffect(() => {
    setShown(0)
    if (!run) return
    let i = 0
    const id = window.setInterval(() => { i += 1; setShown(i); if (i > run.tool_traces.length) window.clearInterval(id) }, 650)
    return () => window.clearInterval(id)
  }, [run])

  // 3 trạng thái (chủ dự án 02/12): chờ → làm việc (đang chạy + phát lại các bước) → hoàn thành / về chờ. Chữ nói chi tiết.
  let mode: GlauxMode = "idle"
  let line = "Glaux sẵn sàng. Chọn một hồ sơ rồi bấm “Bắt đầu điều tra”."
  if (running) {
    mode = "working"
    line = `Glaux đang điều tra… ${elapsed} giây`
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
      {run && traces.length > 0 && (
        <ol className="mt-3 space-y-1.5 border-t border-line pt-3">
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
