import { useEffect, useState } from "react"
import { createPortal } from "react-dom"
import type { CaseSummary } from "@/api/types"
import { CASE_STATUS_LABEL, vnd, tenHienThi } from "@/components/format"
import { Skeleton } from "@/components/ui"

// Hộp thoại chọn hồ sơ cho thanh hỏi của Agent (cách chọn học từ ContextChips của NexisHire: chip "+ Hồ sơ" mở hộp thoại
// có ô lọc, chọn xong thành chip có ×). Portal ra body; Esc hoặc bấm nền ⇒ đóng; ↑/↓ + Enter để chọn bằng bàn phím.
export default function CasePicker({ cases, error, onPick, onClose }: { cases: CaseSummary[] | null; error: string | null; onPick: (c: CaseSummary) => void; onClose: () => void }) {
  const [q, setQ] = useState("")
  const [hi, setHi] = useState(0)
  const term = q.trim().toLowerCase()
  const shown = (cases ?? []).filter((c) => !term || `${c.code} ${c.customer_name} ${c.customer_code} ${c.invoice_no}`.toLowerCase().includes(term))
  useEffect(() => setHi(0), [term])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose()
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [onClose])

  return createPortal(
    <div className="fixed inset-0 z-[90] flex items-start justify-center bg-black/40 p-4 pt-[12vh] backdrop-blur-sm" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Chọn hồ sơ" onClick={(e) => e.stopPropagation()}
        className="flex max-h-[70vh] w-full max-w-xl flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-2xl">
        <div className="flex items-center gap-3 border-b border-line px-5 py-3.5">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" className="shrink-0 text-muted" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm theo mã hồ sơ, khách hàng, số hoá đơn…"
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, shown.length - 1)) }
              if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)) }
              if (e.key === "Enter" && shown[hi]) { e.preventDefault(); onPick(shown[hi]) }
            }}
            className="min-w-0 flex-1 bg-transparent text-sm text-fg outline-none placeholder:text-muted" />
          {/* nút đóng dạng biểu tượng; phím tắt Esc hiện ở chú thích khi rê chuột / focus */}
          <span className="group relative shrink-0">
            <button type="button" onClick={onClose} aria-label="Đóng (Esc)"
              className="grid h-8 w-8 place-items-center rounded-full text-muted transition hover:bg-fg/10 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
            </button>
            <span role="tooltip" className="pointer-events-none absolute right-0 top-full z-10 mt-1.5 flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-line bg-surface px-2 py-1 text-[11px] text-muted opacity-0 shadow-lg transition group-hover:opacity-100 group-focus-within:opacity-100">
              Đóng <kbd className="rounded border border-line px-1 text-[10px] font-semibold text-fg">Esc</kbd>
            </span>
          </span>
        </div>
        <div className="sb-pill flex-1 overflow-y-auto p-2">
          {error ? <p className="px-3 py-6 text-center text-sm text-rose-700">{error}</p>
            : !cases ? (
              <div role="status" aria-busy="true" className="space-y-1"><span className="sr-only">Đang tải hồ sơ…</span>
                {Array.from({ length: 6 }, (_, i) => (
                  <div key={i} className="flex items-center gap-3 px-3 py-2.5"><Skeleton className="h-9 w-9 rounded-xl" />
                    <div className="flex-1 space-y-1.5"><Skeleton className="h-3.5 w-44" /><Skeleton className="h-3 w-60" /></div>
                    <div className="space-y-1.5"><Skeleton className="ml-auto h-3.5 w-20" /><Skeleton className="ml-auto h-3 w-24" /></div></div>
                ))}
              </div>
            )
            : !shown.length ? <p className="px-3 py-6 text-center text-sm text-muted">{term ? "Không có hồ sơ nào khớp." : "Bạn chưa có hồ sơ nào."}</p>
            : (
              <ul role="listbox" aria-label="Hồ sơ">
                {shown.map((c, i) => (
                  <li key={c.id} role="option" aria-selected={i === hi}>
                    <button type="button" onMouseEnter={() => setHi(i)} onClick={() => onPick(c)}
                      className={`flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left transition ${i === hi ? "bg-accent-soft" : ""}`}>
                      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-fg/[0.06] text-[10px] font-bold text-accent">{c.code.replace(/^\D+-?/, "")}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-fg">{tenHienThi(c.customer_name)}</span>
                        <span className="block truncate text-xs text-muted">{c.code} · {c.invoice_no} · {CASE_STATUS_LABEL[c.status] ?? c.status}</span>
                      </span>
                      <span className="shrink-0 text-right">
                        <span className="block text-sm font-semibold tabular-nums text-fg">{vnd(c.balance)}</span>
                        <span className={`block text-xs ${c.overdue_days > 0 ? "text-amber-800" : "text-muted"}`}>{c.overdue_days > 0 ? `quá hạn ${c.overdue_days} ngày` : "chưa quá hạn"}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </div>
      </div>
    </div>,
    document.body,
  )
}
