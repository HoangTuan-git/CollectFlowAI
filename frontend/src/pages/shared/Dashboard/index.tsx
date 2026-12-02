import { Link } from "react-router-dom"
import { api } from "@/api/client"
import type { ActionType, CaseStatus, Dashboard as Dash } from "@/api/types"
import { Alert, Card, Spinner, useLoad } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, displayName, vnd } from "@/components/format"
import { useAuth } from "@/auth/AuthContext"
import { GlauxFace } from "@/components/Glaux"

function Kpi({ label, value, to }: { label: string; value: string | number; to?: string }) {
  const body = (
    <div className="h-full rounded-2xl border border-line bg-surface p-5 transition hover:border-accent/40">
      <div className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-2 text-3xl font-bold tracking-tight text-fg">{value}</div>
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
          <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-accent transition-[width] duration-700" style={{ width: `${(v / max) * 100}%` }} /></div>
        </li>
      ))}
    </ul>
  )
}

export default function Dashboard() {
  const { data, error, loading } = useLoad(() => api.get<Dash>("/dashboard"), [])
  const { user } = useAuth()
  const pending = data?.pending_proposals ?? 0
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-4 rounded-2xl border border-line bg-surface p-5">
        {/* ảnh tĩnh: mỗi màn hình tối đa một Glaux động (docs/10 §9.6) */}
        <GlauxFace expression={pending > 0 ? "warning" : "happy"} size={64} />
        <div>
          <h1 className="text-xl font-bold tracking-tight">Chào {displayName(user?.full_name) || "bạn"}</h1>
          <p className="mt-0.5 text-sm text-muted" aria-live="polite">
            {!data ? "Glaux đang tổng hợp hồ sơ…" : pending > 0 ? `Có ${pending} đề xuất đang chờ duyệt.` : "Không có đề xuất nào chờ duyệt."}
          </p>
        </div>
      </div>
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
