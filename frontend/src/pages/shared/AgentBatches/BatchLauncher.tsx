import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { BATCH_CALLS_PER_CASE, BATCH_MAX_CALLS, BATCH_MAX_ITEMS, api, batchesApi } from "@/api/client"
import type { AgentBatchIn, CaseSummary } from "@/api/types"
import { useAuth } from "@/auth/AuthContext"
import { Alert, Button, Field, inputCls, useAction, useLoad } from "@/components/ui"
import { MODE_TIP } from "@/components/format"

// K11 — khung "Điều tra hàng loạt" trên danh sách hồ sơ: chọn phạm vi (hồ sơ đã tích / tất cả hồ sơ mới của tôi), chế độ,
// trần lượt gọi mô hình (chế độ AI). Tạo lô xong chuyển sang trang tiến độ.
export default function BatchLauncher({ selected, onClose }: { selected: string[]; onClose: () => void }) {
  const nav = useNavigate()
  const { user } = useAuth()
  const all = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const myNewCount = (all.data ?? []).filter((c) => c.owner_id === user?.id && (c.status === "NEW" || c.status === "INVESTIGATING")).length
  const [scope, setScope] = useState<"selected" | "mine">(selected.length ? "selected" : "mine")
  const [mode, setMode] = useState<"rules" | "llm">("rules")
  const n = scope === "selected" ? selected.length : Math.min(myNewCount, BATCH_MAX_ITEMS)
  const est = Math.min(BATCH_CALLS_PER_CASE * n, BATCH_MAX_CALLS)
  const [maxCalls, setMaxCalls] = useState<string>("")
  const act = useAction()
  const tooMany = scope === "selected" && selected.length > BATCH_MAX_ITEMS
  const cap = maxCalls.trim() ? Number(maxCalls) : est
  const capBad = mode === "llm" && (!Number.isInteger(cap) || cap < 1 || cap > BATCH_MAX_CALLS)

  async function submit() {
    const body: AgentBatchIn = scope === "selected" ? { case_ids: selected, mode } : { chon: "cua_toi_moi", mode }
    if (mode === "llm") body.max_calls = cap
    const b = await act.run(() => batchesApi.create(body))
    if (b) nav(`/agent/batches/${b.id}`, { state: { canh_bao: b.canh_bao } })
  }

  return (
    <div className="space-y-3 rounded-xl border border-line bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-fg">Điều tra hàng loạt</h2>
        <Link className="text-xs text-indigo-700 hover:underline" to="/agent/batches">Các lô đã tạo</Link>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Phạm vi">
          <select className={inputCls} value={scope} onChange={(e) => setScope(e.target.value as "selected" | "mine")}>
            <option value="selected" disabled={!selected.length}>Hồ sơ đã chọn ({selected.length})</option>
            <option value="mine">Tất cả hồ sơ CỦA TÔI ở trạng thái Mới / Đang điều tra ({myNewCount})</option>
          </select>
        </Field>
        <Field label="Chế độ">
          <select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value as "rules" | "llm")}>
            <option value="rules">Quy tắc</option>
            <option value="llm">AI</option>
          </select>
          <p className="mt-1 text-xs text-slate-500">
            {MODE_TIP[mode]}
          </p>
        </Field>
      </div>
      {mode === "llm" && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={`Số lượt AI tối đa cho cả lô (không quá ${BATCH_MAX_CALLS})`}>
            <input className={inputCls} inputMode="numeric" placeholder={String(est)} value={maxCalls} onChange={(e) => setMaxCalls(e.target.value.replace(/[^0-9]/g, ""))} />
          </Field>
          <p className="self-end text-xs text-slate-500">
            Dự kiến ≈ {BATCH_CALLS_PER_CASE} lượt/hồ sơ × {n} hồ sơ = <b>{BATCH_CALLS_PER_CASE * n}</b> lượt. Dùng hết số lượt thì lô dừng, các hồ sơ còn lại được đánh "bỏ qua" kèm lý do.
            Mỗi hồ sơ mất khoảng 30–60 giây.
          </p>
        </div>
      )}
      <p className="text-xs text-slate-500">
        Tối đa {BATCH_MAX_ITEMS} hồ sơ/lô, mỗi người một lô đang chạy. Lô chạy nền bằng đúng luồng điều tra từng hồ sơ, với quyền của bạn:
        chỉ tạo và gửi đề xuất, không duyệt, không phát hành thanh toán. Hồ sơ ngoài phạm vi của bạn bị từ chối.
      </p>
      {tooMany && <Alert tone="amber">Đã chọn {selected.length} hồ sơ — một lô tối đa {BATCH_MAX_ITEMS}. Bỏ bớt rồi thử lại.</Alert>}
      {act.error && <Alert>{act.error}</Alert>}
      <div className="flex gap-2">
        <Button onClick={submit} disabled={act.busy || n === 0 || tooMany || capBad}>{act.busy ? "Đang tạo lô..." : `Bắt đầu (${n} hồ sơ)`}</Button>
        <Button variant="secondary" onClick={onClose}>Đóng</Button>
      </div>
    </div>
  )
}
