import { useState } from "react"
import { Link } from "react-router-dom"
import { api, qs } from "@/api/client"
import type { CaseStatus, CaseSummary } from "@/api/types"
import { Alert, Badge, Card, Empty, Spinner, Table, Td, inputCls, statusTone, useLoad } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, fmtDate, vnd } from "@/components/format"
import Glaux, { GlauxFace } from "@/components/Glaux"
import { caseFace } from "@/components/glauxAgent"

export default function CaseList() {
  const [status, setStatus] = useState("")
  const [q, setQ] = useState("")
  const [qApplied, setQApplied] = useState("")
  const { data, error, loading } = useLoad(() => api.get<CaseSummary[]>(`/cases${qs({ status, q: qApplied })}`), [status, qApplied])

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Hồ sơ công nợ</h1>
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
      {loading && <Spinner />}
      {data && (
        <Card>
          {data.length === 0 ? (
            <div className="flex flex-col items-center py-6">
              <Glaux size={104} expression={status || qApplied ? "meh" : "happy"} interactive={false} />
              <Empty>{status || qApplied ? "Không có hồ sơ nào phù hợp." : "Không có hồ sơ quá hạn nào. Tuyệt!"}</Empty>
            </div>
          ) : (
            <Table head={["Mã", "Khách hàng", "Hoá đơn", "Hạn", "Quá hạn", "Số dư", "Trạng thái", "Rule Engine khuyến nghị", "Phụ trách"]}>
              {/* docs/10 §9.4: hồ sơ chờ duyệt lên đầu; giữ nguyên thứ tự còn lại */}
              {[...data].sort((a, b) => Number(b.status === "PROPOSED") - Number(a.status === "PROPOSED")).map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <Td>
                    <span className="inline-flex items-center gap-2 whitespace-nowrap">
                      {caseFace(c.status) ? <GlauxFace expression={caseFace(c.status)!} size={22} /> : <span className="inline-block w-[22px]" />}
                      <Link className="font-mono font-semibold text-indigo-700 hover:underline" to={`/cases/${c.id}`}>{c.code}</Link>
                    </span>
                  </Td>
                  <Td>{c.customer_name}<div className="text-xs text-slate-400">{c.customer_code}</div></Td>
                  <Td>{c.invoice_no}<div className="text-xs text-slate-400">{vnd(c.invoice_amount)}</div></Td>
                  <Td>{fmtDate(c.due_date)}</Td>
                  <Td>{c.overdue_days} ngày</Td>
                  <Td className="font-medium">{vnd(c.balance)}</Td>
                  <Td><Badge tone={statusTone(c.status)}>{CASE_STATUS_LABEL[c.status]}</Badge></Td>
                  <Td>{ACTION_LABEL[c.recommended]}</Td>
                  <Td>{c.owner_name ?? "-"}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </div>
  )
}
