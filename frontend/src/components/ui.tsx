import { Children, useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type CSSProperties, type ReactNode } from "react"
import { ApiError } from "@/api/client"

type Tone = "gray" | "green" | "red" | "amber" | "blue" | "violet"
const TONES: Record<Tone, string> = {
  gray: "bg-slate-100 text-slate-700 ring-slate-200",
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  red: "bg-rose-50 text-rose-700 ring-rose-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  blue: "bg-sky-50 text-sky-700 ring-sky-200",
  violet: "bg-violet-50 text-violet-700 ring-violet-200",
}

export function Badge({ tone = "gray", children }: { tone?: Tone; children: ReactNode }) {
  // whitespace-nowrap: nhãn trạng thái không bao giờ gãy dòng (vd. "Đang thanh toán" trong cột hẹp)
  return <span className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}>{children}</span>
}

export function statusTone(s: string): Tone {
  if (["RESOLVED", "CLOSED", "APPROVED", "SUCCESS", "SUCCEEDED", "PASS", "done", "approved"].includes(s)) return "green"
  if (["FAILED", "REJECTED", "BLOCK", "failed", "revoked", "EXPIRED", "CANCELLED"].includes(s)) return "red"
  if (["PENDING", "PENDING_APPROVAL", "ISSUED", "WAITING_EVIDENCE", "DISPUTED", "REQUIRE_APPROVAL", "draft", "DRAFT"].includes(s)) return "amber"
  if (["INVESTIGATING", "PROPOSED", "IN_PAYMENT", "running"].includes(s)) return "blue"
  return "gray"
}

export function Button({ variant = "primary", className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const v = {
    primary: "bg-accent text-on-accent hover:opacity-90 shadow-sm",
    secondary: "bg-surface text-slate-700 ring-1 ring-inset ring-line hover:bg-slate-50",
    danger: "bg-rose-600 text-white hover:opacity-90",
    ghost: "text-slate-600 hover:bg-slate-100",
  }[variant]
  return <button {...p} className={`inline-flex items-center justify-center gap-1 rounded-lg px-3.5 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${v} ${className}`} />
}

export function Card({ title, actions, children, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-line bg-surface shadow-[0_1px_2px_rgba(24,33,43,.04)] ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-5 py-3">
          <h2 className="text-sm font-semibold text-fg">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

/**
 * Thông báo. `dismissKey` (chỉ cho LƯU Ý tĩnh, không cho lỗi): có nút × để tắt, trình duyệt nhớ theo khoá;
 * đã tắt thì thu lại thành nút nhỏ "ⓘ Lưu ý" để mở lại — lưu ý về tiền không bao giờ mất hẳn.
 */
export function Alert({ tone = "red", children, dismissKey }: { tone?: "red" | "amber" | "green" | "blue"; children: ReactNode; dismissKey?: string }) {
  const k = dismissKey ? `glauxflow.dismissed.${dismissKey}` : null
  const [hidden, setHidden] = useState(() => { try { return !!k && localStorage.getItem(k) === "1" } catch { return false } })
  const set = (v: boolean) => { setHidden(v); if (k) try { if (v) localStorage.setItem(k, "1"); else localStorage.removeItem(k) } catch { /* bỏ qua */ } }
  const c = { red: "bg-rose-50 text-rose-800 border-rose-200", amber: "bg-amber-50 text-amber-900 border-amber-200", green: "bg-emerald-50 text-emerald-800 border-emerald-200", blue: "bg-sky-50 text-sky-800 border-sky-200" }[tone]
  if (k && hidden) return (
    <button type="button" onClick={() => set(false)} className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold transition hover:opacity-80 ${c}`} aria-label="Hiện lại lưu ý">
      <span aria-hidden="true">ⓘ</span>Lưu ý
    </button>
  )
  return (
    <div role={k ? "note" : "alert"} className={`flex items-start gap-3 rounded-xl border px-3.5 py-2.5 text-sm ${c}`}>
      <div className="min-w-0 flex-1">{children}</div>
      {k && <button type="button" onClick={() => set(true)} aria-label="Tắt lưu ý này" title="Tắt lưu ý (bấm ⓘ Lưu ý để xem lại)"
        className="-mr-1 grid h-6 w-6 shrink-0 place-items-center rounded-full text-base leading-none opacity-70 transition hover:bg-black/10 hover:opacity-100">×</button>}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-4 text-center text-sm text-slate-500">{children}</p>
}

// ---------- Skeleton: khung chờ có ánh lướt (thay vòng xoay) — dựng đúng hình bố cục sắp hiện để trang không "nhảy" ----------
// Một vùng skeleton = role="status" + nhãn ẩn cho trình đọc màn hình. Máy bật giảm chuyển động ⇒ không lướt (index.css).
export function Skeleton({ className = "", style }: { className?: string; style?: CSSProperties }) {
  return <span aria-hidden="true" className={`skel block rounded-md ${className}`} style={style} />
}
function SkelRegion({ label, className = "", children }: { label: string; className?: string; children: ReactNode }) {
  return <div role="status" aria-busy="true" className={className}><span className="sr-only">{label}</span>{children}</div>
}
/** Vài dòng chữ (dòng cuối ngắn hơn). */
export function SkeletonText({ lines = 3, className = "" }: { lines?: number; className?: string }) {
  return <div className={`space-y-2 ${className}`}>{Array.from({ length: lines }, (_, i) => <Skeleton key={i} className="h-3" style={{ width: i === lines - 1 ? "60%" : `${92 - i * 6}%` }} />)}</div>
}
/** Hàng thẻ số (KPI). */
export function SkeletonStats({ n = 4 }: { n?: number }) {
  return (
    <div className={`grid gap-3 sm:grid-cols-2 ${n >= 4 ? "xl:grid-cols-4" : "xl:grid-cols-3"}`}>
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="rounded-2xl border border-line bg-surface p-5">
          <div className="flex items-center justify-between"><Skeleton className="h-3 w-28" /><Skeleton className="h-8 w-8 rounded-xl" /></div>
          <Skeleton className="mt-3 h-8 w-36" /><Skeleton className="mt-2 h-3 w-24" />
        </div>
      ))}
    </div>
  )
}
/** Thẻ có tiêu đề + thân (biểu đồ cột / thanh / chữ). */
export function SkeletonCard({ body = "text", className = "" }: { body?: "text" | "bars" | "columns" | "graph"; className?: string }) {
  return (
    <section className={`rounded-2xl border border-line bg-surface ${className}`}>
      <div className="border-b border-line px-5 py-3.5"><Skeleton className="h-3.5 w-40" /></div>
      <div className="p-5">
        {body === "text" && <SkeletonText lines={4} />}
        {body === "bars" && <div className="space-y-4">{[100, 78, 64, 50, 36].map((w, i) => <div key={i}><div className="mb-1.5 flex justify-between"><Skeleton className="h-3 w-32" /><Skeleton className="h-3 w-16" /></div><Skeleton className="h-2" style={{ width: `${w}%` }} /></div>)}</div>}
        {body === "columns" && <div className="flex h-44 items-end gap-3 border-b border-line">{[30, 55, 85, 45, 20].map((h, i) => <Skeleton key={i} className="flex-1 rounded-b-none rounded-t-[4px]" style={{ height: `${h}%` }} />)}</div>}
        {body === "graph" && <Skeleton className="h-72 w-full rounded-xl" />}
      </div>
    </section>
  )
}
/** Bảng: hàng tiêu đề + n dòng. */
export function SkeletonTable({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <SkelRegion label="Đang tải bảng…" className="overflow-hidden rounded-2xl border border-line bg-surface">
      <div className="flex gap-4 border-b border-line px-5 py-3">{Array.from({ length: cols }, (_, c) => <Skeleton key={c} className="h-3 flex-1" style={{ maxWidth: c === 0 ? 90 : 140 }} />)}</div>
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex items-center gap-4 border-b border-line px-5 py-3.5 last:border-0">
          {Array.from({ length: cols }, (_, c) => <Skeleton key={c} className={`flex-1 ${c === 0 ? "h-3.5" : "h-3"}`} style={{ maxWidth: c === 0 ? 90 : `${110 + ((r * 7 + c * 13) % 50)}px` }} />)}
        </div>
      ))}
    </SkelRegion>
  )
}
/** Danh sách thẻ (vd. hàng đợi duyệt, chính sách). */
export function SkeletonList({ n = 3 }: { n?: number }) {
  return (
    <SkelRegion label="Đang tải danh sách…" className="space-y-3">
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="rounded-2xl border border-line bg-surface p-5">
          <div className="flex items-center gap-3"><Skeleton className="h-9 w-9 rounded-xl" /><div className="flex-1 space-y-2"><Skeleton className="h-3.5 w-48" /><Skeleton className="h-3 w-72 max-w-full" /></div><Skeleton className="h-7 w-20 rounded-full" /></div>
          <SkeletonText lines={2} className="mt-4" />
        </div>
      ))}
    </SkelRegion>
  )
}
/** Trang chi tiết (vd. hồ sơ): đầu trang + thẻ số + 2 cột thẻ. */
export function SkeletonDetail() {
  return (
    <SkelRegion label="Đang tải chi tiết…" className="space-y-4">
      <div className="flex items-center gap-3"><Skeleton className="h-7 w-56" /><Skeleton className="h-6 w-24 rounded-full" /></div>
      <SkeletonStats n={3} />
      <div className="grid gap-4 lg:grid-cols-2"><SkeletonCard /><SkeletonCard body="bars" /></div>
      <SkeletonCard />
    </SkelRegion>
  )
}
/** Tương thích cũ: chỗ nào còn gọi Spinner thì hiện khung chữ skeleton thay vòng xoay. */
export function Spinner({ label = "Đang tải..." }: { label?: string }) {
  return <SkelRegion label={label} className="py-2"><SkeletonText lines={3} /></SkelRegion>
}

export const inputCls = "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-fg placeholder:text-slate-400 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs font-semibold text-slate-600">{label}</span>
      {children}
    </label>
  )
}

/**
 * Bảng dùng chung. Có hơn `pageSize` dòng (mặc định 20) ⇒ tự phân trang ở chân bảng. Mỗi phần tử con trực tiếp = một dòng.
 * Dữ liệu đổi (lọc/tải lại) làm số trang giảm ⇒ tự lùi về trang cuối còn hợp lệ.
 */
export function Table({ head, children, pageSize = 20 }: { head: string[]; children: ReactNode; pageSize?: number }) {
  const rows = Children.toArray(children)
  const pages = Math.max(1, Math.ceil(rows.length / pageSize))
  const [page, setPage] = useState(1)
  useEffect(() => { if (page > pages) setPage(pages) }, [page, pages])
  const cur = Math.min(page, pages)
  const from = (cur - 1) * pageSize
  const shown = rows.length > pageSize ? rows.slice(from, from + pageSize) : rows
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-line text-xs uppercase tracking-wide text-slate-500">
              {head.map((h, i) => (
                <th key={`${h}-${i}`} className="whitespace-nowrap px-3 py-2.5 font-semibold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">{shown}</tbody>
        </table>
      </div>
      {rows.length > pageSize && <Pager page={cur} pages={pages} total={rows.length} from={from} size={shown.length} onPage={setPage} />}
    </div>
  )
}

function Pager({ page, pages, total, from, size, onPage }: { page: number; pages: number; total: number; from: number; size: number; onPage: (p: number) => void }) {
  // các nút số: 1 … (page-1) page (page+1) … pages
  const nums: (number | "…")[] = []
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p)
    else if (nums[nums.length - 1] !== "…") nums.push("…")
  }
  const btn = "grid h-8 min-w-8 place-items-center rounded-lg px-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-40"
  return (
    <nav className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-3 pt-3 text-xs text-muted" aria-label="Phân trang">
      <span className="tabular-nums">Hiển thị {from + 1}–{from + size} / {total} dòng</span>
      <div className="flex items-center gap-1">
        <button type="button" className={`${btn} hover:bg-slate-100 hover:text-fg`} disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Trang trước">‹</button>
        {nums.map((n, i) => n === "…"
          ? <span key={`g${i}`} className="px-1">…</span>
          : <button key={n} type="button" onClick={() => onPage(n)} aria-current={n === page ? "page" : undefined}
              className={`${btn} tabular-nums ${n === page ? "bg-accent text-on-accent" : "hover:bg-slate-100 hover:text-fg"}`}>{n}</button>)}
        <button type="button" className={`${btn} hover:bg-slate-100 hover:text-fg`} disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Trang sau">›</button>
      </div>
    </nav>
  )
}
export const Td = ({ children, className = "" }: { children?: ReactNode; className?: string }) => <td className={`px-3 py-2.5 align-top ${className}`}>{children}</td>

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return e instanceof Error ? e.message : String(e)
}

// Tải dữ liệu: { data, error, loading, reload }.
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const reload = useCallback(() => {
    setLoading(true)
    setError(null)
    fnRef.current().then(setData, (e) => setError(errText(e))).finally(() => setLoading(false))
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(reload, deps)
  return { data, error, loading, reload }
}

// Chạy một hành động ghi, giữ trạng thái đang chạy + lỗi.
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(errText(e))
      return undefined
    } finally {
      setBusy(false)
    }
  }, [])
  return { busy, error, run, setError }
}
