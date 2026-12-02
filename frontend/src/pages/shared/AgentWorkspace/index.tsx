import { useEffect, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { ApiError, api } from "@/api/client"
import type { AgentRun, CaseSummary, InvestigateOut, Proposal, ThuGiaiTrinh } from "@/api/types"
import { Alert, Badge, Button, Card, Field, Spinner, inputCls, errText, statusTone, useLoad } from "@/components/ui"
import { AgentResultView, ModeBadge, ProposalCard, TraceList } from "@/components/domain"
import { CitationsPanel, GraphView, graphFromTraces } from "@/components/graph"
import { fmtDate } from "@/components/format"

const AGENT_TIMEOUT_MS = 100_000 // backend cho phép tối đa 90 s

export default function AgentWorkspace() {
  const [params, setParams] = useSearchParams()
  const caseId = params.get("case") ?? ""
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const [question, setQuestion] = useState("")
  const [mode, setMode] = useState<"rules" | "llm">("rules")
  const [running, setRunning] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [run, setRun] = useState<AgentRun | null>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const timer = useRef<number | null>(null)

  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current) }, [])
  // Đổi hồ sơ thì xoá kết quả cũ để không nhầm với hồ sơ khác.
  useEffect(() => { setRun(null); setProposal(null); setError(null) }, [caseId])

  async function start() {
    if (!caseId) return
    setRunning(true); setError(null); setRun(null); setProposal(null); setElapsed(0)
    const t0 = Date.now()
    timer.current = window.setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 500)
    try {
      const out = await api.post<InvestigateOut>(`/cases/${caseId}/investigate`, { question: question.trim() || undefined, mode }, AGENT_TIMEOUT_MS)
      const full = await api.get<AgentRun>(`/agent-runs/${out.run_id}`)
      setRun(full)
      const pid = (full.run.result ?? out.result)?.proposal_id
      if (pid) {
        const list = await api.get<Proposal[]>("/proposals")
        setProposal(list.find((p) => p.id === pid) ?? null)
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 501) setError("Backend chưa hỗ trợ chạy AI Agent (HTTP 501: chức năng điều tra chưa được cài đặt). Bạn vẫn xem được hồ sơ và Rule Engine ở trang Hồ sơ công nợ.")
      else setError(errText(e))
    } finally {
      if (timer.current) window.clearInterval(timer.current)
      setRunning(false)
    }
  }

  const res = run?.run.result
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">AI Agent Workspace</h1>
      <Card title="Yêu cầu điều tra">
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Hồ sơ cần điều tra">
            <select className={inputCls} value={caseId} onChange={(e) => setParams(e.target.value ? { case: e.target.value } : {})} disabled={running}>
              <option value="">- Chọn hồ sơ -</option>
              {cases.data?.map((c) => <option key={c.id} value={c.id}>{c.code} - {c.customer_name}</option>)}
            </select>
          </Field>
          <Field label="Chế độ">
            <select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value as "rules" | "llm")} disabled={running}>
              <option value="rules">Quy tắc (không dùng LLM, kết quả cố định)</option>
              <option value="llm">LLM (Gemini - tốn lượt gọi, chờ lâu hơn)</option>
            </select>
          </Field>
        </div>
        <div className="mt-3">
          <Field label="Câu hỏi (tuỳ chọn)">
            <textarea className={inputCls} rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} disabled={running} placeholder="Ví dụ: Khách này còn nợ bao nhiêu và nên xử lý thế nào?" />
          </Field>
        </div>
        {cases.error && <div className="mt-2"><Alert>{cases.error}</Alert></div>}
        <div className="mt-3 flex items-center gap-3">
          <Button onClick={start} disabled={!caseId || running}>{running ? "Agent đang chạy..." : "Bắt đầu điều tra"}</Button>
          {caseId && <Link className="text-sm text-indigo-700 hover:underline" to={`/cases/${caseId}`}>Xem hồ sơ</Link>}
        </div>
        <p className="mt-2 text-xs text-slate-500">Agent chỉ đọc dữ liệu và tạo đề xuất. Agent không thể phát hành thanh toán hay đổi số dư; mọi đề xuất phải qua Rule Engine và phê duyệt.</p>
      </Card>

      {running && (
        <Card>
          <Spinner label={`Agent đang điều tra... ${elapsed} giây (tối đa 90 giây)`} />
        </Card>
      )}
      {error && <Alert>{error}</Alert>}

      {run && (
        <>
          <Card title="Kết quả" actions={<><ModeBadge mode={run.run.mode} /><Badge tone={statusTone(run.run.status)}>{run.run.status}</Badge></>}>
            <div className="mb-2 text-xs text-slate-500">Lượt chạy {run.run.id.slice(0, 8)} - bắt đầu {fmtDate(run.run.started_at)}{run.run.question ? ` - câu hỏi: "${run.run.question}"` : ""}</div>
            {res ? <AgentResultView r={res} /> : <Alert tone="amber">Lượt chạy không có kết quả (trạng thái {run.run.status}).</Alert>}
          </Card>
          <Card title="Thư giải trình gửi khách (bản nháp — nhân viên duyệt trước khi gửi)">
            <ThuGiaiTrinhPanel key={run.run.id} thu={res?.thu_giai_trinh as ThuGiaiTrinh | undefined} />
          </Card>
          <Card title="Căn cứ đã truy xuất (chính sách và văn bản hồ sơ, kèm đường đi trên đồ thị)">
            <CitationsPanel traces={run.tool_traces} />
          </Card>
          {graphFromTraces(run.tool_traces) && (
            <Card title="Knowledge Graph của hồ sơ (agent đã truy vấn)">
              <GraphView g={graphFromTraces(run.tool_traces)!} />
            </Card>
          )}
          <Card title={`Tool trace (${run.tool_traces.length} bước)`}>
            <TraceList traces={run.tool_traces} />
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
function ThuGiaiTrinhPanel({ thu }: { thu?: ThuGiaiTrinh }) {
  const [copied, setCopied] = useState<"ok" | "err" | null>(null)
  if (!thu) return <p className="text-sm text-slate-500">Lượt chạy này không có thư giải trình.</p>
  if (!thu.san_sang) return <Alert tone="amber">{thu.ghi_chu.join(" ") || "Chưa đủ bằng chứng để soạn thư."}</Alert>
  const text = `${thu.tieu_de}\n\n${thu.noi_dung}`
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied("ok")
    } catch {
      setCopied("err")
    }
  }
  return (
    <div className="space-y-3">
      <div className="text-sm font-medium text-slate-800">{thu.tieu_de}</div>
      <pre className="whitespace-pre-wrap rounded-md border border-slate-200 bg-slate-50 p-3 font-sans text-sm text-slate-800">{thu.noi_dung}</pre>
      <div className="flex items-center gap-3">
        <Button variant="secondary" onClick={copy}>Sao chép</Button>
        {copied === "ok" && <span className="text-xs text-emerald-700">Đã sao chép. Hãy đọc lại trước khi tự gửi cho khách.</span>}
        {copied === "err" && <span className="text-xs text-rose-700">Trình duyệt không cho sao chép; hãy chọn và sao chép thủ công.</span>}
      </div>
      <ul className="list-disc pl-5 text-xs text-slate-500">
        {thu.ghi_chu.map((g, i) => <li key={i}>{g}</li>)}
      </ul>
      {thu.can_cu.length > 0 && (
        <details className="text-xs text-slate-600">
          <summary className="cursor-pointer">Căn cứ số liệu trong thư ({thu.can_cu.length})</summary>
          <ul className="mt-1 space-y-0.5">
            {thu.can_cu.map((c, i) => <li key={i}><span className="font-medium">{c.gia_tri}</span> — <code>{c.nguon}</code></li>)}
          </ul>
        </details>
      )}
    </div>
  )
}
