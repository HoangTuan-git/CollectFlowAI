import { Fragment, useEffect, useState } from "react"
import { Link, useLocation, useParams } from "react-router-dom"
import { api, batchesApi } from "@/api/client"
import type { ActionType, AgentRun, BatchItem } from "@/api/types"
import { Alert, Button, Card, Empty, Spinner, Table, Td, errText, useAction, useLoad } from "@/components/ui"
import { AgentResultView, ModeBadge, TraceList } from "@/components/domain"
import { ACTION_LABEL, vnd } from "@/components/format"
import { ACTIVE, BatchBadge, ItemBadge, Progress, STOP_REASON_LABEL, fmtUtc } from "./shared"

function RunInline({ runId }: { runId: string }) {
  const [run, setRun] = useState<AgentRun | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.get<AgentRun>(`/agent-runs/${runId}`).then(setRun, (e) => setErr(errText(e))) }, [runId])
  if (err) return <Alert>{err}</Alert>
  if (!run) return <Spinner label="Đang tải lượt chạy..." />
  return (
    <div className="space-y-3">
      {run.run.result ? <AgentResultView r={run.run.result} /> : <Empty>Lượt chạy chưa có kết quả.</Empty>}
      <details>
        <summary className="cursor-pointer text-xs font-semibold text-slate-500">Vết tool ({run.tool_traces.length} bước)</summary>
        <div className="mt-2"><TraceList traces={run.tool_traces} /></div>
      </details>
    </div>
  )
}

function Summary({ it }: { it: BatchItem }) {
  if (it.error && it.status !== "done") return <span className="text-xs text-rose-700">{it.error}</span>
  const s = it.summary
  if (!s) return <span className="text-xs text-slate-400">-</span>
  return (
    <div className="text-xs">
      <div className="font-medium text-fg">
        {s.action ? ACTION_LABEL[s.action as ActionType] ?? s.action : "Chưa có khuyến nghị"}
        {s.amount != null && <span className="ml-1 text-slate-600">{vnd(s.amount)}</span>}
      </div>
      <div className="text-slate-500">
        {s.proposal_id ? `Đã tạo đề xuất ${s.proposal_id.slice(0, 8)}` : "Chưa tạo đề xuất"}
        {s.guardrail && ` · Rule Engine: ${s.guardrail}`}
      </div>
    </div>
  )
}

// K11 — chi tiết một lô: thanh tiến độ, từng hồ sơ (trạng thái, khuyến nghị/đề xuất, mở lượt chạy), nút huỷ. Tự làm mới khi đang chạy.
export default function AgentBatchDetail() {
  const { id = "" } = useParams()
  const loc = useLocation()
  const warn = (loc.state as { canh_bao?: string } | null)?.canh_bao
  const { data: b, error, loading, reload } = useLoad(() => batchesApi.get(id), [id])
  const cancel = useAction()
  const [open, setOpen] = useState<string | null>(null)
  const active = !!b && ACTIVE.includes(b.status)
  useEffect(() => {
    if (!active) return
    const t = window.setInterval(reload, 3000)
    return () => window.clearInterval(t)
  }, [active, reload])

  async function doCancel() {
    if (!window.confirm("Huỷ lô? Hồ sơ đang chạy sẽ chạy nốt; các hồ sơ chưa tới lượt sẽ không chạy.")) return
    if (await cancel.run(() => batchesApi.cancel(id))) reload()
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <Link className="text-sm text-indigo-700 hover:underline" to="/agent/batches">← Các lô điều tra</Link>
          <h1 className="text-xl font-bold">Lô điều tra hàng loạt</h1>
        </div>
        {active && <Button variant="danger" onClick={doCancel} disabled={cancel.busy}>{cancel.busy ? "Đang huỷ..." : "Huỷ lô"}</Button>}
      </div>
      {warn && <Alert tone="amber">{warn}</Alert>}
      {cancel.error && <Alert>{cancel.error}</Alert>}
      {error && <Alert>{error}</Alert>}
      {loading && !b && <Spinner />}
      {b && (
        <>
          <Card>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <BatchBadge s={b.status} />
              <ModeBadge mode={b.mode} />
              <span className="text-slate-500">Tạo lúc {fmtUtc(b.created_at)}</span>
              {b.finished_at && <span className="text-slate-500">· Kết thúc {fmtUtc(b.finished_at)}</span>}
              {b.mode === "llm" && <span className="text-slate-500">· Lượt gọi mô hình: <b className="text-fg">{b.calls_used}</b>/{b.max_calls}</span>}
            </div>
            <div className="mt-4"><Progress done={b.finished_count} total={b.total} /></div>
            <div className="mt-2 text-xs text-slate-500">
              {b.done_count} xong · {b.failed_count} lỗi/bị từ chối · {b.skipped_count} bỏ qua/huỷ
              {active && " · tự làm mới mỗi 3 giây"}
            </div>
            {b.stop_reason && (
              <div className="mt-3">
                <Alert tone={b.status === "failed" ? "red" : "amber"}>{STOP_REASON_LABEL[b.stop_reason] ?? b.stop_reason}</Alert>
              </div>
            )}
            <p className="mt-3 text-xs text-slate-500">
              Mỗi hồ sơ chạy đúng như bấm "Điều tra" từng hồ sơ: AI chỉ tạo và gửi đề xuất để người có thẩm quyền duyệt — không đổi số dư, không phát hành yêu cầu thanh toán.
            </p>
          </Card>
          <Card title={`Hồ sơ trong lô (${b.total})`}>
            {(b.items ?? []).length === 0 ? <Empty>Lô không có hồ sơ.</Empty> : (
              <Table head={["#", "Hồ sơ", "Trạng thái", "Khuyến nghị / đề xuất", "Lượt chạy"]}>
                {(b.items ?? []).map((it) => (
                  <Fragment key={it.id}>
                    <tr className="hover:bg-slate-50">
                      <Td className="text-xs text-slate-400">{it.ord + 1}</Td>
                      <Td>
                        {it.case_id
                          ? <Link className="font-mono font-semibold text-indigo-700 hover:underline" to={`/cases/${it.case_id}`}>{it.case_code ?? it.case_ref}</Link>
                          : <span className="font-mono text-slate-500">{it.case_ref}</span>}
                      </Td>
                      <Td>
                        <ItemBadge s={it.status} />
                        {it.status === "running" && <span className="ml-2 inline-block h-3 w-3 animate-spin rounded-full border-2 border-accent border-t-transparent align-middle" />}
                      </Td>
                      <Td><Summary it={it} /></Td>
                      <Td>
                        {it.run_id
                          ? <button className="text-sm font-semibold text-indigo-700 hover:underline" onClick={() => setOpen(open === it.id ? null : it.id)}>{open === it.id ? "Thu gọn" : "Mở kết quả"}</button>
                          : <span className="text-xs text-slate-400">-</span>}
                      </Td>
                    </tr>
                    {open === it.id && it.run_id && (
                      <tr><td colSpan={5} className="bg-slate-50 px-4 py-3"><RunInline runId={it.run_id} /></td></tr>
                    )}
                  </Fragment>
                ))}
              </Table>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
