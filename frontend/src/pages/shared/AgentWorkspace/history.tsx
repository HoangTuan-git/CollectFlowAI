import { useEffect } from "react"
import { createPortal } from "react-dom"
import { MODE_LABEL, MODE_TIP, fmtDate } from "@/components/format"

// Lịch sử điều tra (góc phải trang Agent). agent-service CHƯA có API liệt kê lượt chạy (chỉ GET /agent-runs/{id}),
// nên danh sách được nhớ trong trình duyệt theo từng người dùng — chỉ là lối tắt mở lại lượt cũ; nội dung lượt chạy
// luôn đọc lại từ server (agent-service kiểm quyền). Khi có API liệt kê thì thay `loadHistory` bằng lời gọi API.
export interface HistItem { run_id: string; case_id: string; case_code: string; customer: string; question: string | null; mode: string; status: string; at: string }
const MAX = 30
const key = (uid: string) => `glauxflow.agentHistory.${uid}`

export function loadHistory(uid: string | undefined): HistItem[] {
  if (!uid) return []
  try { const v = JSON.parse(localStorage.getItem(key(uid)) ?? "[]"); return Array.isArray(v) ? v : [] } catch { return [] }
}
export function pushHistory(uid: string | undefined, it: HistItem): HistItem[] {
  const next = [it, ...loadHistory(uid).filter((h) => h.run_id !== it.run_id)].slice(0, MAX)
  if (uid) try { localStorage.setItem(key(uid), JSON.stringify(next)) } catch { /* trình duyệt chặn lưu: bỏ qua */ }
  return next
}
export function clearHistory(uid: string | undefined) {
  if (uid) try { localStorage.removeItem(key(uid)) } catch { /* bỏ qua */ }
}

export function HistoryButton({ count, onClick }: { count: number; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} aria-label="Lịch sử điều tra" title="Lịch sử điều tra"
      className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-muted transition hover:border-accent/50 hover:text-fg">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></svg>
      Lịch sử{count ? <span className="rounded-full bg-accent-soft px-1.5 text-[10px] text-accent">{count}</span> : null}
    </button>
  )
}

export function HistoryDrawer({ items, activeId, onOpen, onNew, onClear, onClose }: {
  items: HistItem[]; activeId?: string; onOpen: (h: HistItem) => void; onNew: () => void; onClear: () => void; onClose: () => void
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose()
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [onClose])
  return createPortal(
    <div className="fixed inset-0 z-[80]" onClick={onClose}>
      <div className="absolute inset-0 bg-black/30 backdrop-blur-[2px]" />
      <aside role="dialog" aria-label="Lịch sử điều tra" onClick={(e) => e.stopPropagation()}
        className="hist-in absolute bottom-3 right-3 top-3 flex w-[340px] max-w-[calc(100%-24px)] flex-col overflow-hidden rounded-3xl border border-line bg-canvas shadow-2xl">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <b className="text-sm">Lịch sử điều tra</b>
          <button type="button" onClick={onClose} aria-label="Đóng" className="grid h-8 w-8 place-items-center rounded-full text-muted hover:bg-fg/10 hover:text-fg">×</button>
        </div>
        <div className="px-3 pt-3">
          <button type="button" onClick={onNew} className="flex w-full items-center justify-center gap-2 rounded-2xl border border-dashed border-accent/60 py-2 text-xs font-semibold text-accent transition hover:bg-accent-soft">+ Lượt điều tra mới</button>
        </div>
        <div className="sb-pill flex-1 overflow-y-auto p-3">
          {!items.length ? <p className="py-8 text-center text-sm text-muted">Chưa có lượt điều tra nào trên trình duyệt này.</p> : (
            <ul className="space-y-1.5">
              {items.map((h) => (
                <li key={h.run_id}>
                  <button type="button" onClick={() => onOpen(h)}
                    className={`w-full rounded-2xl px-3 py-2.5 text-left transition ${h.run_id === activeId ? "bg-accent-soft" : "hover:bg-fg/[0.05]"}`}>
                    <span className="flex items-center gap-2 text-xs">
                      <b className="text-accent">{h.case_code}</b>
                      <span className="truncate text-muted">{h.customer}</span>
                      <span className={`ml-auto shrink-0 whitespace-nowrap rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${h.mode === "llm" ? "bg-violet-50 text-violet-700" : "bg-fg/[0.06] text-muted"}`} title={MODE_TIP[h.mode === "llm" ? "llm" : "rules"]}>{MODE_LABEL[h.mode === "llm" ? "llm" : "rules"]}</span>
                    </span>
                    <span className="mt-1 line-clamp-2 block text-sm text-fg">{h.question || "Điều tra toàn bộ hồ sơ"}</span>
                    <span className="mt-1 block text-[11px] text-muted">{fmtDate(h.at)}{h.status === "failed" ? " · lỗi" : ""}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {items.length > 0 && (
          <div className="border-t border-line px-4 py-2.5 text-right">
            <button type="button" onClick={onClear} className="text-xs text-muted hover:text-rose-700">Xoá lịch sử trên trình duyệt này</button>
          </div>
        )}
      </aside>
    </div>,
    document.body,
  )
}
