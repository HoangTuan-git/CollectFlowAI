import { useState } from "react"
import { Link } from "react-router-dom"
import { api, qs } from "@/api/client"
import type { CaseStatus, CaseSummary } from "@/api/types"
import { Alert, Badge, Card, Empty, Table, Td, inputCls, statusTone, useLoad, SkeletonTable } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, fmtDate, tenHienThi, vnd } from "@/components/format"
import Glaux, { GlauxStill } from "@/components/Glaux"
import { caseFace, caseFaceTip } from "@/components/glauxAgent"
import BatchLauncher from "@/pages/shared/AgentBatches/BatchLauncher"
import { useCanWrite } from "@/auth/roles"

export default function CaseList() {
  const [status, setStatus] = useState("")
  const [q, setQ] = useState("")
  const [qApplied, setQApplied] = useState("")
  const { data, error, loading } = useLoad(() => api.get<CaseSummary[]>(`/cases${qs({ status, q: qApplied })}`), [status, qApplied])
  // K11 — chọn nhiều hồ sơ để điều tra hàng loạt (giữ lựa chọn khi đổi bộ lọc)
  const [sel, setSel] = useState<string[]>([])
  const [batchOpen, setBatchOpen] = useState(false)
  const canWrite = useCanWrite()        // K15: quản trị hệ thống không điều tra (chỉ xem)
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  const shownIds = (data ?? []).map((c) => c.id)
  const allShown = shownIds.length > 0 && shownIds.every((id) => sel.includes(id))
  const toggleAll = () => setSel((s) => (allShown ? s.filter((x) => !shownIds.includes(x)) : [...new Set([...s, ...shownIds])]))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">Hồ sơ công nợ</h1>
        <div className="flex items-center gap-2">
          {sel.length > 0 && <button className="text-xs text-slate-500 hover:underline" onClick={() => setSel([])}>Bỏ chọn ({sel.length})</button>}
          {canWrite && <button className="rounded-lg bg-surface px-3.5 py-2 text-sm font-semibold text-slate-700 ring-1 ring-inset ring-line hover:bg-slate-50" onClick={() => setBatchOpen((v) => !v)}>
            Điều tra hàng loạt{sel.length > 0 ? ` (${sel.length})` : ""}
          </button>}
        </div>
      </div>
      {canWrite && batchOpen && <BatchLauncher key={sel.length} selected={sel} onClose={() => setBatchOpen(false)} />}
      <Card>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setQApplied(q.trim()) }}>
          <input className={`${inputCls} max-w-xs`} placeholder="Tìm theo mã hồ sơ, khách hàng, số hoá đơn" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className={`${inputCls} max-w-[200px]`} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Mọi trạng thái</option>
            {(Object.keys(CASE_STATUS_LABEL) as CaseStatus[]).map((s) => <option key={s} value={s}>{CASE_STATUS_LABEL[s]}</option>)}
          </select>
          <button className="rounded-lg bg-accent px-3.5 py-2 text-sm font-semibold text-on-accent hover:opacity-90">Tìm</button>
        </form>
      </Card>
      {error && <Alert>{error}</Alert>}
      {loading && <SkeletonTable rows={8} cols={6} />}
      {data && (
        <Card>
          {data.length === 0 ? (
            <div className="flex flex-col items-center py-6">
              <Glaux size={96} state={status || qApplied ? "idle" : "done"} interactive={false} />
              <Empty>{status || qApplied ? "Không có hồ sơ nào phù hợp." : "Không có hồ sơ quá hạn nào. Tuyệt!"}</Empty>
            </div>
          ) : (
            <>
            <label className="mb-2 inline-flex cursor-pointer items-center gap-2 text-xs text-slate-500">
              <input type="checkbox" className="h-4 w-4 accent-accent" checked={allShown} onChange={toggleAll} />
              Chọn tất cả {data.length} hồ sơ đang hiện (để điều tra hàng loạt)
            </label>
            <Table head={["", "Mã", "Khách hàng", "Hoá đơn", "Hạn", "Quá hạn", "Số dư", "Trạng thái", "Rule Engine khuyến nghị", "Phụ trách"]}>
              {/* docs/10 §9.4: hồ sơ chờ duyệt lên đầu; giữ nguyên thứ tự còn lại */}
              {[...data].sort((a, b) => Number(b.status === "PROPOSED") - Number(a.status === "PROPOSED")).map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <Td><input type="checkbox" className="h-4 w-4 accent-accent" aria-label={`Chọn ${c.code}`} checked={sel.includes(c.id)} onChange={() => toggle(c.id)} /></Td>
                  <Td>
                    <span className="inline-flex items-center gap-2 whitespace-nowrap">
                      {caseFace(c.status)
                        ? <span className="glaux-tip group relative inline-flex cursor-help outline-none" tabIndex={0} role="img" aria-label={caseFaceTip(c.status)}>
                            <GlauxStill expression={caseFace(c.status)!} size={24} />
                            <span role="tooltip" className="pointer-events-none absolute left-full top-1/2 z-30 ml-2 w-64 -translate-y-1/2 whitespace-pre-line rounded-lg border border-line bg-canvas px-3 py-2 text-xs font-normal leading-relaxed text-fg opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100">{caseFaceTip(c.status)}</span>
                          </span>
                        : <span className="inline-block w-[24px]" />}
                      <Link className="font-mono font-semibold text-indigo-700 hover:underline" to={`/cases/${c.id}`}>{c.code}</Link>
                    </span>
                  </Td>
                  <Td>{tenHienThi(c.customer_name)}<div className="text-xs text-slate-400">{c.customer_code}</div></Td>
                  <Td>{c.invoice_no}<div className="text-xs text-slate-400">{vnd(c.invoice_amount)}</div></Td>
                  <Td>{fmtDate(c.due_date)}</Td>
                  <Td>{c.overdue_days} ngày</Td>
                  <Td className="font-medium">{vnd(c.balance)}</Td>
                  <Td><Badge tone={statusTone(c.status)}>{CASE_STATUS_LABEL[c.status]}</Badge></Td>
                  <Td>{ACTION_LABEL[c.recommended]}</Td>
                  <Td>{tenHienThi(c.owner_name) || "-"}</Td>
                </tr>
              ))}
            </Table>
            </>
          )}
        </Card>
      )}
    </div>
  )
}
