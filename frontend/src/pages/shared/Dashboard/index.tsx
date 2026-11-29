import { Link } from "react-router-dom"
import { api } from "@/api/client"
import type { ActionType, CaseStatus, Dashboard as Dash } from "@/api/types"
import { Alert, Card, Spinner, useLoad } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, vnd } from "@/components/format"

function Kpi({ label, value, to }: { label: string; value: string | number; to?: string }) {
  const body = (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-bold text-slate-900">{value}</div>
    </div>
  )
  return to ? <Link to={to}>{body}</Link> : body
}

function Bars({ data, labels }: { data: Record<string, number>; labels: Record<string, string> }) {
  const entries = Object.entries(data)
  const max = Math.max(1, ...entries.map(([, v]) => v))
  if (!entries.length) return <p className="text-sm text-slate-500">Chưa có dữ liệu.</p>
  return (
    <ul className="space-y-2">
      {entries.map(([k, v]) => (
        <li key={k} className="text-sm">
          <div className="mb-0.5 flex justify-between"><span>{labels[k] ?? k}</span><span className="font-medium">{v}</span></div>
          <div className="h-2 rounded bg-slate-100"><div className="h-2 rounded bg-indigo-500" style={{ width: `${(v / max) * 100}%` }} /></div>
        </li>
      ))}
    </ul>
  )
}

export default function Dashboard() {
  const { data, error, loading } = useLoad(() => api.get<Dash>("/dashboard"), [])
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Tổng quan</h1>
      {loading && <Spinner />}
      {error && <Alert>{error}</Alert>}
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Kpi label="Tổng dư nợ quá hạn" value={vnd(data.overdue_balance_total)} />
            <Kpi label="Hồ sơ đang mở" value={data.open_cases} to="/cases" />
            <Kpi label="Đề xuất chờ duyệt" value={data.pending_proposals} to="/approvals" />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Hồ sơ theo trạng thái"><Bars data={data.cases_by_status} labels={CASE_STATUS_LABEL as Record<CaseStatus, string>} /></Card>
            <Card title="Phân loại theo hành động Rule Engine khuyến nghị"><Bars data={data.cases_by_recommended} labels={ACTION_LABEL as Record<ActionType, string>} /></Card>
          </div>
        </>
      )}
    </div>
  )
}
