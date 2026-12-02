import { Link } from "react-router-dom"
import { api } from "@/api/client"
import type { ActionType, CaseStatus, CaseSummary, Dashboard as Dash } from "@/api/types"
import { Alert, Card, useLoad, SkeletonStats, SkeletonCard, SkeletonText } from "@/components/ui"
import { ACTION_LABEL, CASE_STATUS_LABEL, displayName, vnd, tenHienThi } from "@/components/format"
import { useAuth } from "@/auth/AuthContext"
import Glaux from "@/components/Glaux"
import { Columns, CountUp, Donut, HBars, type Datum } from "@/components/charts"

// Trang Tổng quan: thẻ số + biểu đồ. Số tổng lấy từ /dashboard (ledger tính); phân tích tuổi nợ / top khách tính
// trên danh sách hồ sơ người dùng ĐƯỢC XEM (/cases, đã lọc theo quyền ở case-service) — chỉ cộng `balance` do ledger trả,
// không tự tính lại số dư.
const DONE: CaseStatus[] = ["RESOLVED", "CLOSED"]
const AGING = [
  { key: "a1", label: "1–10 ngày", min: 1, max: 10 },
  { key: "a2", label: "11–20 ngày", min: 11, max: 20 },
  { key: "a3", label: "21–30 ngày", min: 21, max: 30 },
  { key: "a4", label: "31–60 ngày", min: 31, max: 60 },
  { key: "a5", label: "> 60 ngày", min: 61, max: Infinity },
]
// rút gọn tiền cho nhãn trên cột: 128,4 tr · 1,2 tỷ
const shortVnd = (v: number) => v >= 1e9 ? `${(v / 1e9).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} tỷ` : v >= 1e6 ? `${(v / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} tr` : vnd(Math.round(v))

function Kpi({ label, value, sub, to, icon }: { label: string; value: React.ReactNode; sub?: string; to?: string; icon: React.ReactNode }) {
  const body = (
    <div className="group h-full rounded-2xl border border-line bg-surface p-5 transition hover:border-accent/40">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</div>
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-accent-soft text-accent">{icon}</span>
      </div>
      <div className="mt-2 text-3xl font-bold tracking-tight text-fg tabular-nums">{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  )
  return to ? <Link to={to}>{body}</Link> : body
}
const I = (d: React.ReactNode) => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>

export default function Dashboard() {
  const { data, error, loading } = useLoad(() => api.get<Dash>("/dashboard"), [])
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const { user } = useAuth()
  const pending = data?.pending_proposals ?? 0

  const open = (cases.data ?? []).filter((c) => !DONE.includes(c.status))
  const overdue = open.filter((c) => c.overdue_days > 0 && c.balance > 0)
  const aging: Datum[] = AGING.map((b) => {
    const xs = overdue.filter((c) => c.overdue_days >= b.min && c.overdue_days <= b.max)
    return { key: b.key, label: b.label, value: xs.reduce((s, c) => s + c.balance, 0), hint: `${xs.length} hồ sơ` }
  })
  const byCustomer = new Map<string, Datum>()
  for (const c of open) {
    const d = byCustomer.get(c.customer_code) ?? { key: c.customer_code, label: tenHienThi(c.customer_name), value: 0 }
    d.value += c.balance
    byCustomer.set(c.customer_code, d)
  }
  const top = [...byCustomer.values()].filter((d) => d.value > 0).sort((a, b) => b.value - a.value).slice(0, 5)
  const avgDays = overdue.length ? Math.round(overdue.reduce((s, c) => s + c.overdue_days, 0) / overdue.length) : 0

  const status: Datum[] = data ? Object.entries(data.cases_by_status).sort((a, b) => b[1] - a[1])
    .map(([k, v]) => ({ key: k, label: CASE_STATUS_LABEL[k as CaseStatus] ?? k, value: v })) : []
  const actions: Datum[] = data ? Object.entries(data.cases_by_recommended).sort((a, b) => b[1] - a[1])
    .map(([k, v]) => ({ key: k, label: ACTION_LABEL[k as ActionType] ?? k, value: v })) : []

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-4 rounded-2xl border border-line bg-surface p-5">
        {/* Glaux động, 3 chuyển động: làm việc (đang tải) → chờ (docs/10, chủ dự án 02/12) */}
        <Glaux size={56} state={data ? "idle" : "working"} label="Glaux" />
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-bold tracking-tight">Chào {displayName(user?.full_name) || "bạn"}</h1>
          <p className="mt-0.5 text-sm text-muted" aria-live="polite">
            {!data ? "Glaux đang tổng hợp hồ sơ…" : pending > 0 ? `Có ${pending} đề xuất đang chờ duyệt.` : "Không có đề xuất nào chờ duyệt."}
          </p>
        </div>
        {pending > 0 && <Link to="/approvals" className="hidden rounded-full bg-accent px-4 py-2 text-sm font-semibold text-on-accent transition hover:opacity-90 sm:block">Duyệt ngay</Link>}
      </div>
      {loading && (
        <div role="status" aria-busy="true" className="space-y-5"><span className="sr-only">Đang tải tổng quan…</span>
          <SkeletonStats n={4} />
          <div className="grid gap-4 lg:grid-cols-5"><SkeletonCard body="columns" className="lg:col-span-3" /><SkeletonCard body="bars" className="lg:col-span-2" /></div>
          <div className="grid gap-4 lg:grid-cols-2"><SkeletonCard body="bars" /><SkeletonCard body="bars" /></div>
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi label="Tổng dư nợ quá hạn" value={<CountUp value={data.overdue_balance_total} fmt={(v) => vnd(Math.round(v / 1000) * 1000)} />} sub="Chỉ trừ giao dịch đã xác minh"
              icon={I(<><rect x="2.5" y="5.5" width="19" height="13" rx="2.5" /><path d="M2.5 10h19M6.5 15h3" /></>)} />
            <Kpi label="Hồ sơ đang mở" value={<CountUp value={data.open_cases} delay={80} />} to="/cases" sub={cases.data ? `${overdue.length} hồ sơ đang quá hạn` : undefined}
              icon={I(<><path d="M4 6a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" /></>)} />
            <Kpi label="Đề xuất chờ duyệt" value={<CountUp value={data.pending_proposals} delay={160} />} to="/approvals" sub={pending ? "Bấm để duyệt" : "Đã xử lý hết"}
              icon={I(<><path d="M9 12l2 2 4-4" /><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z" /></>)} />
            <Kpi label="Quá hạn trung bình" value={cases.data ? <CountUp value={avgDays} delay={240} fmt={(v) => `${Math.round(v)} ngày`} /> : "…"} sub="Trên các hồ sơ còn dư nợ"
              icon={I(<><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>)} />
          </div>

          <div className="grid gap-4 lg:grid-cols-5">
            <Card title="Dư nợ theo tuổi nợ" className="lg:col-span-3">
              {cases.error ? <Alert>{cases.error}</Alert> : !cases.data ? <SkeletonText lines={6} /> :
                <Columns data={aging} fmt={vnd} short={shortVnd} caption="Dư nợ quá hạn theo số ngày quá hạn" />}
            </Card>
            <Card title="Hồ sơ theo trạng thái" className="lg:col-span-2">
              <Donut data={status} caption="Số hồ sơ theo trạng thái" unit="hồ sơ" />
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Khách hàng dư nợ lớn nhất">
              {!cases.data ? <SkeletonText lines={5} /> : <HBars data={top} fmt={(v) => vnd(Math.round(v / 1000) * 1000)} caption="5 khách hàng có dư nợ lớn nhất" />}
            </Card>
            <Card title="Hành động Rule Engine khuyến nghị">
              <HBars data={actions} fmt={(v) => `${Math.round(v)} hồ sơ`} caption="Số hồ sơ theo hành động được khuyến nghị" />
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
