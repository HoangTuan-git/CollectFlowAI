import { useEffect, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { ApiError, api } from "@/api/client"
import type { AgentRun, CaseSummary, InvestigateOut, Proposal, ThuGiaiTrinh } from "@/api/types"
import { Alert, Badge, Button, Card, Field, Spinner, inputCls, errText, statusTone, useLoad } from "@/components/ui"
import Glaux from "@/components/Glaux"
import CasePicker from "./CasePicker"
import { LettersPanel } from "./letters"
import { HistoryButton, HistoryDrawer, clearHistory, loadHistory, pushHistory, type HistItem } from "./history"
import { useAuth } from "@/auth/AuthContext"
import AgentPanel from "@/components/AgentPanel"
import LetterComposer from "./LetterComposer"
import { AgentResultView, ModeBadge, ProposalCard } from "@/components/domain"
import { CitationsPanel } from "@/components/graph"
import { fmtDate, tenHienThi } from "@/components/format"

const AGENT_TIMEOUT_MS = 100_000 // backend cho phép tối đa 90 s
// hai chế độ điều tra — lời giải thích viết cho người dùng nghiệp vụ, không dùng thuật ngữ kỹ thuật
const MODES = [
  { v: "rules" as const, label: "Quy tắc", title: "Kiểm nhanh theo quy tắc",
    points: ["Đối chiếu hồ sơ với các quy tắc thu hồi đã cài sẵn", "Có kết quả ngay; hỏi lại vẫn ra đúng kết quả đó", "Không dùng AI, không tốn lượt"] },
  { v: "llm" as const, label: "AI", title: "Để AI đọc và phân tích",
    points: ["AI đọc hợp đồng, phụ lục, phản hồi của khách và chính sách để trả lời câu hỏi của bạn", "Chậm hơn: có thể mất tới 90 giây", "Mỗi lần hỏi tốn một lượt gọi AI"] },
]
// gợi ý câu hỏi (bấm để điền vào thanh hỏi)
// hạn mức AI THÁNG của người đang đăng nhập (llm-gateway; quản trị chia ở trang Phân công). remaining null = chưa bật giới hạn
interface AiQuotaMe { month: string; enabled: boolean; quota: number; used: number; remaining: number | null }
const SUGGEST = ["Khách này còn nợ bao nhiêu và nên xử lý thế nào?", "Khách báo đã chuyển khoản, có đúng không?", "Hợp đồng có phụ lục gia hạn nào không?", "Có căn cứ để thu phần còn lại không?"]

export default function AgentWorkspace() {
  const [params, setParams] = useSearchParams()
  const caseId = params.get("case") ?? ""
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const [question, setQuestion] = useState("")
  const [mode, setMode] = useState<"rules" | "llm">("rules")
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // lỗi máy chủ (5xx) / mất kết nối: thẻ Glaux đã báo "Glaux gặp lỗi hệ thống, hãy thử lại" ⇒ KHÔNG hiện thêm khung "Lỗi 500" (chủ dự án 03/12)
  const [quietErr, setQuietErr] = useState(false)
  const fail = (e: unknown, text?: string) => {
    setQuietErr(!(e instanceof ApiError) || e.status >= 500)
    setError(text ?? errText(e))
  }
  const [run, setRun] = useState<AgentRun | null>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const ask = useRef<HTMLTextAreaElement>(null)
  const [picker, setPicker] = useState(false)
  const { user } = useAuth()
  const quota = useLoad(() => api.get<AiQuotaMe>("/ai-quota/me").catch(() => null), [])
  const aiOut = !!quota.data?.enabled && quota.data.remaining === 0
  useEffect(() => { if (aiOut) setMode("rules") }, [aiOut])
  const [hist, setHist] = useState<HistItem[]>(() => loadHistory(user?.id))
  const [histOpen, setHistOpen] = useState(false)
  const keepRun = useRef(false) // mở lượt cũ từ lịch sử ⇒ đổi ?case= nhưng KHÔNG xoá kết quả vừa nạp

  // Đổi hồ sơ thì xoá kết quả cũ để không nhầm với hồ sơ khác.
  useEffect(() => { if (keepRun.current) { keepRun.current = false; return } setRun(null); setProposal(null); setError(null) }, [caseId])

  async function loadProposal(pid?: string | null) {
    if (!pid) return
    const list = await api.get<Proposal[]>("/proposals")
    setProposal(list.find((p) => p.id === pid) ?? null)
  }
  // mở lại một lượt từ lịch sử: luôn đọc từ server (agent-service kiểm quyền)
  async function openRun(h: HistItem) {
    setHistOpen(false)
    if (running) return
    setError(null); setProposal(null)
    try {
      const full = await api.get<AgentRun>(`/agent-runs/${h.run_id}`)
      if (full.run.case_id !== caseId) keepRun.current = true
      setParams({ case: full.run.case_id })
      setRun(full); setQuestion(""); setMode(full.run.mode === "llm" ? "llm" : "rules")
      await loadProposal(full.run.result?.proposal_id)
    } catch (e) { setRun(null); fail(e) }
  }

  async function start() {
    if (!caseId) return
    setRunning(true); setError(null); setRun(null); setProposal(null)
    try {
      const out = await api.post<InvestigateOut>(`/cases/${caseId}/investigate`, { question: question.trim() || undefined, mode }, AGENT_TIMEOUT_MS)
      const full = await api.get<AgentRun>(`/agent-runs/${out.run_id}`)
      setRun(full)
      const c = cases.data?.find((x) => x.id === caseId)
      setHist(pushHistory(user?.id, { run_id: full.run.id, case_id: caseId, case_code: c?.code ?? caseId.slice(0, 8), customer: tenHienThi(c?.customer_name),
        question: full.run.question, mode: full.run.mode, status: full.run.status, at: full.run.started_at }))
      await loadProposal(full.run.result?.proposal_id ?? out.result?.proposal_id)
      if (mode === "llm") quota.reload()
    } catch (e) {
      if (e instanceof ApiError && e.status === 429) { fail(e, `${errText(e)} Đã chuyển sang chế độ Quy tắc.`); setMode("rules"); quota.reload() }
      else if (e instanceof ApiError && e.status === 501) { setQuietErr(false); setError("Backend chưa hỗ trợ chạy AI Agent (HTTP 501: chức năng điều tra chưa được cài đặt). Bạn vẫn xem được hồ sơ và Rule Engine ở trang Hồ sơ công nợ.") }
      else fail(e)
    } finally {
      setRunning(false)
    }
  }

  const res = run?.run.result
  const picked = cases.data?.find((c) => c.id === caseId) ?? null
  const pick = (c: CaseSummary) => { setPicker(false); setParams({ case: c.id }); window.setTimeout(() => ask.current?.focus(), 0) }
  const send = () => { if (running) return; if (!caseId) { setPicker(true); return } void start() }
  const idle = !running && !run && !error
  return (
    <div className="space-y-4">
      <h1 className="sr-only">AI Agent Workspace</h1>
      {/* lịch sử điều tra: góc phải */}
      <div className="flex justify-end"><HistoryButton count={hist.length} onClick={() => setHistOpen(true)} /></div>
      {histOpen && <HistoryDrawer items={hist} activeId={run?.run.id} onOpen={(h) => void openRun(h)} onClose={() => setHistOpen(false)}
        onNew={() => { setHistOpen(false); setRun(null); setProposal(null); setError(null); setQuestion(""); setParams({}) }}
        onClear={() => { clearHistory(user?.id); setHist([]) }} />}

      {/* lời chào khi chưa chạy: Glaux ĐỘNG ở trạng thái chờ (vẫy / gật / nhún định kỳ — docs/10, chủ dự án 02/12).
          Lúc chạy, lời chào ẩn đi và Glaux trong AgentPanel tiếp tục nên mỗi lúc chỉ có một Glaux động. */}
      {idle && (
        <div className="-mt-6 flex flex-col items-center text-center">
          <Glaux size={72} state="idle" label="Glaux, trợ lý AI của GlauxFlow" />
          <h2 className="mt-3 text-2xl font-bold tracking-tight">{picked ? `Hỏi Glaux về ${picked.code}` : "Glaux có thể điều tra hồ sơ nào cho bạn?"}</h2>
          <p className="mt-1 max-w-xl text-sm text-muted">Chọn một hồ sơ, đặt câu hỏi (tuỳ chọn). Glaux đọc hợp đồng, giao dịch, phản hồi của khách và chính sách, rồi đề xuất cách xử lý kèm căn cứ.</p>
        </div>
      )}

      {/* thanh hỏi */}
      <form className={`relative z-20 mx-auto w-full max-w-3xl rounded-3xl border border-line bg-surface p-3 shadow-[0_20px_60px_-30px_rgba(0,0,0,.45)] transition focus-within:border-accent/50 ${idle ? "" : "max-w-none"}`}
        onSubmit={(e) => { e.preventDefault(); send() }}>
        <div className="flex flex-wrap items-center gap-2 px-1 pb-2">
          {picked ? (
            <span className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-accent-soft py-1 pl-3 pr-1 text-xs font-semibold text-fg">
              <span className="text-accent">{picked.code}</span><span className="truncate">{tenHienThi(picked.customer_name)}</span>
              <button type="button" onClick={() => setParams({})} disabled={running} aria-label={`Bỏ hồ sơ ${picked.code}`} className="grid h-5 w-5 place-items-center rounded-full text-muted hover:bg-fg/10 hover:text-fg disabled:opacity-50">×</button>
            </span>
          ) : (
            <button type="button" onClick={() => setPicker(true)} disabled={running} className="rounded-full border border-dashed border-accent/70 px-3 py-1 text-xs font-semibold text-accent transition hover:bg-accent-soft disabled:opacity-50">+ Hồ sơ</button>
          )}
          {picked && <Link className="text-xs text-muted hover:text-fg hover:underline" to={`/cases/${caseId}`}>Xem hồ sơ</Link>}
          <div role="radiogroup" aria-label="Chế độ" className="ml-auto inline-flex rounded-full border border-line p-0.5 text-xs">
            {MODES.map((m) => (
              <span key={m.v} className="group relative">
                <button type="button" role="radio" aria-checked={mode === m.v} aria-describedby={`mode-tip-${m.v}`} disabled={running || (m.v === "llm" && aiOut)} onClick={() => setMode(m.v)}
                  className={`rounded-full px-3 py-1 font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${mode === m.v ? "bg-accent text-on-accent" : "text-muted hover:text-fg"}`}>{m.v === "llm" ? "✦ " : ""}{m.label}</button>
                {/* tooltip tự vẽ (thay title của trình duyệt): tiêu đề + 3 ý ngắn, hiện khi rê chuột hoặc focus bàn phím */}
                <span id={`mode-tip-${m.v}`} role="tooltip"
                  className="pointer-events-none invisible absolute right-0 top-[calc(100%+8px)] z-30 w-64 rounded-2xl border border-line bg-canvas p-3 text-left text-xs font-normal text-fg opacity-0 shadow-xl transition group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100">
                  <b className="block text-[13px]">{m.title}</b>
                  <ul className="mt-1.5 space-y-1 text-muted">{m.points.map((x) => <li key={x} className="flex gap-1.5"><span className="text-accent">•</span>{x}</li>)}</ul>
                  {m.v === "llm" && quota.data?.enabled && (
                    <span className={`mt-2 block border-t border-line pt-2 font-semibold ${aiOut ? "text-red-600" : "text-fg"}`}>
                      {aiOut ? `Bạn đã dùng hết ${quota.data.quota} lượt AI của tháng — liên hệ quản trị để được cấp thêm.`
                        : `Còn ${quota.data.remaining} / ${quota.data.quota} lượt AI trong tháng này.`}
                    </span>
                  )}
                </span>
              </span>
            ))}
          </div>
        </div>
        <div className="flex items-end gap-2">
          <textarea ref={ask} rows={1} value={question} disabled={running} maxLength={1000}
            onChange={(e) => { setQuestion(e.target.value); const el = e.target; el.style.height = "auto"; el.style.height = `${Math.min(el.scrollHeight, 160)}px` }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }}
            placeholder={picked ? "Hỏi gì về hồ sơ này? Để trống để Glaux tự điều tra toàn bộ. (Enter gửi, Shift+Enter xuống dòng)" : "Chọn hồ sơ trước, rồi đặt câu hỏi…"}
            className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-2 py-2.5 text-sm text-fg outline-none placeholder:text-muted disabled:opacity-60" />
          <button type="submit" disabled={running} aria-label={running ? "Glaux đang điều tra" : "Bắt đầu điều tra"} title={caseId ? "Bắt đầu điều tra" : "Chọn hồ sơ"}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-accent text-on-accent transition hover:opacity-90 disabled:cursor-wait disabled:opacity-60">
            {running
              ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
              : <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>}
          </button>
        </div>
      </form>
      {idle && (
        <div className="mx-auto flex max-w-3xl flex-wrap justify-center gap-2">
          {SUGGEST.map((s) => (
            <button key={s} type="button" onClick={() => { setQuestion(s); if (!caseId) setPicker(true); else ask.current?.focus() }}
              className="rounded-full border border-line bg-surface px-3 py-1.5 text-xs text-muted transition hover:border-accent/50 hover:text-fg">{s}</button>
          ))}
        </div>
      )}
      <p className="mx-auto max-w-3xl text-center text-[11px] text-muted">Agent chỉ đọc dữ liệu và tạo đề xuất. Agent không thể phát hành thanh toán hay đổi số dư; mọi đề xuất phải qua Rule Engine và phê duyệt.</p>
      {cases.error && <Alert>{cases.error}</Alert>}
      {picker && <CasePicker cases={cases.data} error={cases.error} onPick={pick} onClose={() => setPicker(false)} />}

      {(running || run || error) && <AgentPanel running={running} run={run} error={error} />}
      {error && !quietErr && <Alert>{error}</Alert>}

      {run && (
        <>
          <Card title="Kết quả" actions={<><ModeBadge mode={run.run.mode} /><Badge tone={statusTone(run.run.status)}>{run.run.status}</Badge></>}>
            <div className="mb-2 text-xs text-slate-500">Lượt chạy {run.run.id.slice(0, 8)} - bắt đầu {fmtDate(run.run.started_at)}{run.run.question ? ` - câu hỏi: "${run.run.question}"` : ""}</div>
            {res ? <AgentResultView r={res} /> : <Alert tone="amber">Lượt chạy không có kết quả (trạng thái {run.run.status}).</Alert>}
          </Card>
          <Card title="Thư giải trình gửi khách (chủ hồ sơ/Kế toán trưởng duyệt trước khi gửi)">
            {/* K12/P4: thư đã lưu (luồng duyệt) ⇒ danh sách thư của hồ sơ, thư đã duyệt có nút gửi email; lượt chạy cũ chưa có bảng thư ⇒ khung soạn + gửi cũ */}
            {(res?.thu_giai_trinh as (ThuGiaiTrinh & { letter_id?: string }) | undefined)?.letter_id
              ? <LettersPanel caseRef={run.run.case_id} reloadKey={run.run.id} />
              : <LetterComposer key={run.run.id} thu={res?.thu_giai_trinh as ThuGiaiTrinh | undefined} caseId={run.run.case_id} runId={run.run.id} />}
          </Card>
          <Card title="Căn cứ đã tra cứu (chính sách và văn bản của hồ sơ)">
            <CitationsPanel traces={run.tool_traces} />
          </Card>
          <Card title="Đề xuất đã tạo">
            {proposal ? (
              <ProposalCard p={proposal} caseCode={cases.data?.find((c) => c.id === proposal.case_id)?.code}>
                <Link to="/approvals" className="text-sm text-indigo-700 hover:underline">Đến trang Phê duyệt</Link>
              </ProposalCard>
            ) : <p className="text-sm text-slate-500">Lượt chạy này không tạo đề xuất.</p>}
          </Card>
        </>
      )}
    </div>
  )
}

/** Bản nháp thư gửi khách: chỉ Sao chép — KHÔNG có nút gửi (human-in-the-loop). Mọi số trong thư lấy từ dữ liệu tool. */
