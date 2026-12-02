import { useEffect, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { ApiError, api } from "@/api/client"
import type { AgentRun, CaseSummary, InvestigateOut, Proposal } from "@/api/types"
import { Alert, Badge, Button, Card, Field, inputCls, errText, statusTone, useLoad } from "@/components/ui"
import AgentPanel from "@/components/AgentPanel"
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
          <Button onClick={start} disabled={!caseId || running}>{running ? "Glaux đang điều tra..." : "Bắt đầu điều tra"}</Button>
          {caseId && <Link className="text-sm text-indigo-700 hover:underline" to={`/cases/${caseId}`}>Xem hồ sơ</Link>}
        </div>
        <p className="mt-2 text-xs text-slate-500">Agent chỉ đọc dữ liệu và tạo đề xuất. Agent không thể phát hành thanh toán hay đổi số dư; mọi đề xuất phải qua Rule Engine và phê duyệt.</p>
      </Card>

      {(running || run || error) && <AgentPanel running={running} elapsed={elapsed} run={run} error={error} />}
      {running && <p className="text-xs text-muted">Tối đa 90 giây. Glaux đổi biểu cảm để báo agent vẫn đang chạy; các bước cụ thể hiện khi lượt chạy xong.</p>}
      {error && <Alert>{error}</Alert>}

      {run && (
        <>
          <Card title="Kết quả" actions={<><ModeBadge mode={run.run.mode} /><Badge tone={statusTone(run.run.status)}>{run.run.status}</Badge></>}>
            <div className="mb-2 text-xs text-slate-500">Lượt chạy {run.run.id.slice(0, 8)} - bắt đầu {fmtDate(run.run.started_at)}{run.run.question ? ` - câu hỏi: "${run.run.question}"` : ""}</div>
            {res ? <AgentResultView r={res} /> : <Alert tone="amber">Lượt chạy không có kết quả (trạng thái {run.run.status}).</Alert>}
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
