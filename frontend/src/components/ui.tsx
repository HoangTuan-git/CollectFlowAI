import { Children, useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type CSSProperties, type ReactNode } from "react"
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
 * Thông báo.
 * - Có `dismissKey` (LƯU Ý tĩnh, không cho lỗi): thu gọn thành biểu tượng ⓘ theo tông màu; rê chuột hoặc focus bàn phím ⇒
 *   tooltip hiện toàn văn (chủ dự án 03/12: hover thay vì bấm). Lưu ý về tiền không bao giờ mất hẳn — luôn còn biểu tượng.
 *   `dismissKey` chỉ còn là mã định danh của lưu ý (không còn lưu trạng thái tắt).
 * - Không có `dismissKey` (lỗi, thông báo theo tình huống): khung đầy đủ, có nút × ẩn tạm — không nhớ;
 *   nội dung đổi (lỗi mới) ⇒ hiện lại. `closable={false}` cho thông báo phải luôn hiện.
 */
export function Alert({ tone = "red", children, dismissKey, closable = true }: { tone?: "red" | "amber" | "green" | "blue"; children: ReactNode; dismissKey?: string; closable?: boolean }) {
  const tipId = useId()
  const [hidden, setHidden] = useState(false)
  // thông báo không khoá: nội dung đổi (vd. lỗi mới) ⇒ hiện lại
  const sig = typeof children === "string" || typeof children === "number" ? String(children) : null
  const [lastSig, setLastSig] = useState(sig)
  if (!dismissKey && sig !== lastSig) { setLastSig(sig); setHidden(false) }
  const c = { red: "bg-rose-50 text-rose-800 border-rose-200", amber: "bg-amber-50 text-amber-900 border-amber-200", green: "bg-emerald-50 text-emerald-800 border-emerald-200", blue: "bg-sky-50 text-sky-800 border-sky-200" }[tone]
  if (dismissKey) return (
    <span className="group relative inline-flex align-middle">
      <button type="button" aria-label="Lưu ý" aria-describedby={tipId}
        className={`grid h-7 w-7 place-items-center rounded-full border transition hover:scale-110 focus-visible:scale-110 ${c}`}>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><path d="M12 8h.01" />
        </svg>
      </button>
      <span id={tipId} role="tooltip"
        className="pointer-events-none invisible absolute left-0 top-full z-40 mt-2 w-[min(28rem,calc(100vw-2rem))] max-md:fixed max-md:inset-x-4 max-md:top-16 max-md:mt-0 max-md:w-auto rounded-xl bg-canvas opacity-0 shadow-lg transition-opacity duration-150 group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100">
        {/* nền tông màu ở chế độ tối là bán trong suốt ⇒ lót bg-canvas đặc bên dưới để chữ không lẫn nội dung trang */}
        <span className={`block rounded-xl border px-3.5 py-2.5 text-sm font-normal leading-relaxed ${c}`}>{children}</span>
      </span>
    </span>
  )
  if (hidden) return null
  return (
    <div role="alert" className={`flex items-start gap-3 rounded-xl border px-3.5 py-2.5 text-sm ${c}`}>
      <div className="min-w-0 flex-1">{children}</div>
      {closable && <button type="button" onClick={() => setHidden(true)} aria-label="Đóng thông báo" title="Đóng"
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
  const pg = usePaged(rows, pageSize)
  const shown = pg.items
  // điện thoại: CSS xếp mỗi dòng thành khối "nhãn | giá trị" (index.css .gf-table) ⇒ gắn nhãn cột vào từng ô
  const body = useRef<HTMLTableSectionElement>(null)
  useLayoutEffect(() => {
    body.current?.querySelectorAll("tr").forEach((tr) => {
      let col = 0
      for (const td of Array.from(tr.children) as HTMLTableCellElement[]) {
        td.dataset.label = td.colSpan > 1 ? "" : (head[col] ?? "")
        col += td.colSpan || 1
      }
    })
  })
  return (
    <div>
      <div className="table-scroll overflow-x-auto">
        <table className="gf-table min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-line text-xs uppercase tracking-wide text-slate-500">
              {head.map((h, i) => (
                <th key={`${h}-${i}`} className="whitespace-nowrap px-3 py-2.5 font-semibold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody ref={body} className="divide-y divide-line">{shown}</tbody>
        </table>
      </div>
      <Pager {...pg} />
    </div>
  )
}

/**
 * Phân trang phía client cho một danh sách bất kỳ. Dữ liệu đổi (lọc/tải lại) làm số trang giảm ⇒ tự lùi về trang cuối còn hợp lệ.
 * Dùng kèm `<Pager {...pg} />` (tự ẩn khi chỉ có một trang).
 */
export function usePaged<T>(all: T[], pageSize = 20) {
  const pages = Math.max(1, Math.ceil(all.length / pageSize))
  const [page, setPage] = useState(1)
  useEffect(() => { if (page > pages) setPage(pages) }, [page, pages])
  const cur = Math.min(page, pages)
  const from = (cur - 1) * pageSize
  const items = all.length > pageSize ? all.slice(from, from + pageSize) : all
  return { items, page: cur, pages, total: all.length, from, size: items.length, onPage: setPage }
}

export function Pager({ page, pages, total, from, size, onPage, unit = "dòng" }: { page: number; pages: number; total: number; from: number; size: number; onPage: (p: number) => void; unit?: string }) {
  if (pages <= 1) return null
  // các nút số: 1 … (page-1) page (page+1) … pages
  const nums: (number | "…")[] = []
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p)
    else if (nums[nums.length - 1] !== "…") nums.push("…")
  }
  const btn = "grid h-8 min-w-8 place-items-center rounded-lg px-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-40"
  return (
    <nav className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-3 pt-3 text-xs text-muted" aria-label="Phân trang">
      <span className="tabular-nums">Hiển thị {from + 1}–{from + size} / {total} {unit}</span>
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
