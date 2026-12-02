import type { BatchItemStatus, BatchStatus } from "@/api/types"
import { fmtDate } from "@/components/format"
import { Badge } from "@/components/ui"

// K11 — nhãn + màu cho lô điều tra hàng loạt (dùng chung trang danh sách, chi tiết, nút trên danh sách hồ sơ).
export const BATCH_STATUS_LABEL: Record<BatchStatus, string> = {
  queued: "Chờ chạy", running: "Đang chạy", done: "Xong", cancelled: "Đã huỷ", failed: "Dừng do lỗi",
}
export const ITEM_STATUS_LABEL: Record<BatchItemStatus, string> = {
  queued: "Chờ", running: "Đang chạy", done: "Xong", failed: "Lỗi", skipped: "Bỏ qua", rejected: "Bị từ chối", cancelled: "Đã huỷ",
}
export const STOP_REASON_LABEL: Record<string, string> = {
  het_tran_luot: "Dừng vì chạm trần lượt gọi mô hình của lô",
  phien_het_han: "Dừng vì phiên đăng nhập của người tạo lô đã hết hạn",
  het_han_muc_ngay: "Dừng vì hết hạn mức lượt gọi mô hình trong ngày",
  het_han_muc_ai: "Dừng vì hết hạn mức AI của tháng (chế độ Quy tắc vẫn dùng được)",
}
type Tone = "gray" | "green" | "red" | "amber" | "blue" | "violet"
const TONE: Record<string, Tone> = {
  queued: "gray", running: "blue", done: "green", cancelled: "amber", failed: "red", skipped: "amber", rejected: "red",
}
export const BatchBadge = ({ s }: { s: BatchStatus }) => <Badge tone={TONE[s] ?? "gray"}>{BATCH_STATUS_LABEL[s] ?? s}</Badge>
export const ItemBadge = ({ s }: { s: BatchItemStatus }) => <Badge tone={TONE[s] ?? "gray"}>{ITEM_STATUS_LABEL[s] ?? s}</Badge>
export const ACTIVE: BatchStatus[] = ["queued", "running"]

/** Máy chủ trả giờ UTC không kèm múi giờ ⇒ gắn "Z" để hiển thị đúng giờ địa phương. */
export const fmtUtc = (s: string | null | undefined) => fmtDate(s && s.length > 10 && !/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? `${s}Z` : s)

export function Progress({ done, total, tone = "accent" }: { done: number; total: number; tone?: "accent" | "muted" }) {
  const pct = total ? Math.round((done / total) * 100) : 0
  return (
    <div className="flex items-center gap-3" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
        <div className={`h-full rounded-full transition-all ${tone === "accent" ? "bg-accent" : "bg-slate-400"}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-20 text-right text-xs tabular-nums text-slate-500">{done}/{total} · {pct}%</span>
    </div>
  )
}
