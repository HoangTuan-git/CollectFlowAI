import { useState } from "react"
import { Link } from "react-router-dom"
import { api, qs } from "@/api/client"
import type { CaseStatus, CaseSummary } from "@/api/types"
import { Alert, Badge, Card, Empty, Spinner, Table, Td, inputCls, statusTone, useLoad } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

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
          <button className="rounded-md bg-slate-800 px-3 py-1.5 text-sm text-white">Tìm</button>
        </form>
      </Card>
      {error && <Alert>{error}</Alert>}
      {loading && <Spinner />}
      {data && (
        <Card>
          {data.length === 0 ? <Empty>Không có hồ sơ nào phù hợp.</Empty> : (
            <Table head={["Mã", "Khách hàng", "Hoá đơn", "Hạn", "Quá hạn", "Số dư", "Trạng thái", "Rule Engine khuyến nghị", "Phụ trách"]}>
              {data.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <Td><Link className="font-mono font-semibold text-indigo-700 hover:underline" to={`/cases/${c.id}`}>{c.code}</Link></Td>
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
