// Hạn mức AI theo THÁNG (03/12): doanh nghiệp có MỘT hạn mức tổng (lượt gọi AI), quản trị chia cho từng nhân viên.
// Hết phần ⇒ chặn AI cho người đó (vẫn làm việc bằng chế độ Quy tắc / nhập tay). Kiểm thật ở llm-gateway (lối ra duy nhất
// tới mô hình): GET/PUT /api/admin/ai-quota, PUT /api/admin/ai-quota/users/{id}. Tổng = 0 ⇒ tính năng tắt.
import { useState } from "react"
import { api } from "@/api/client"
import type { UserOut } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Field, Table, Td, inputCls, useAction, useLoad } from "@/components/ui"
import { ROLE_LABEL, tenHienThi } from "@/components/format"

export interface AiQuotaSummary {
  month: string; enabled: boolean; total: number; allocated: number; unallocated: number
  used_total: number; used_system: number
  users: { user_id: string; quota: number; used: number; remaining: number }[]
}

const n = (v: number) => v.toLocaleString("vi-VN")

function Bar({ used, quota }: { used: number; quota: number }) {
  const pct = quota > 0 ? Math.min(100, (used / quota) * 100) : used > 0 ? 100 : 0
  const tone = pct >= 100 ? "bg-red-500" : pct >= 80 ? "bg-amber-500" : "bg-accent"
  return <span className="block h-2 w-32 rounded-full bg-slate-100"><span className={`block h-2 rounded-full ${tone}`} style={{ width: `${pct}%` }} /></span>
}

function UserRow({ u, row, s, onSaved }: { u: UserOut; row?: AiQuotaSummary["users"][number]; s: AiQuotaSummary; onSaved: (x: AiQuotaSummary) => void }) {
  const quota = row?.quota ?? 0
  const used = row?.used ?? 0
  const [v, setV] = useState(String(quota))
  const act = useAction()
  const val = Number(v)
  const max = s.unallocated + quota                     // tối đa chia được cho người này
  const over = s.enabled && val > max
  const bad = v === "" || !Number.isInteger(val) || val < 0 || over
  async function save() {
    const r = await act.run(() => api.put<AiQuotaSummary>(`/admin/ai-quota/users/${u.id}`, { monthly_quota: val }))
    if (r) onSaved(r)
  }
  return (
    <tr>
      <Td>
        <div className="font-medium">{tenHienThi(u.full_name)}</div>
        <div className="text-xs text-slate-500">{ROLE_LABEL[u.role]}</div>
      </Td>
      <Td>
        <div className="flex items-center gap-2">
          <Bar used={used} quota={quota} />
          <span className="text-sm tabular-nums">{n(used)} / {n(quota)}</span>
          {s.enabled && used >= quota && <Badge tone="red">{quota > 0 ? "Đã hết" : "Chưa được chia"}</Badge>}
        </div>
      </Td>
      <Td>
        <input type="number" min={0} className={`${inputCls} w-28 tabular-nums`} value={v}
          aria-label={`Hạn mức tháng của ${tenHienThi(u.full_name)}`} onChange={(e) => setV(e.target.value)} />
        {s.enabled && !over && <div className="mt-0.5 text-xs text-slate-400">tối đa {n(max)}</div>}
        {over && <div className="mt-0.5 text-xs text-red-600">Vượt phần còn chia được ({n(max)})</div>}
      </Td>
      <Td>
        <Button variant="secondary" disabled={bad || val === quota || act.busy} onClick={save}>Lưu</Button>
        {act.error && <div className="mt-1 max-w-xs"><Alert>{act.error}</Alert></div>}
      </Td>
    </tr>
  )
}

export default function AiQuota({ users }: { users: UserOut[] }) {
  const q = useLoad(() => api.get<AiQuotaSummary>("/admin/ai-quota"), [])
  const [data, setData] = useState<AiQuotaSummary | null>(null)
  const s = data ?? q.data
  const [total, setTotal] = useState<string | null>(null)
  const act = useAction()
  const tv = Number(total ?? s?.total ?? 0)
  const belowAllocated = tv > 0 && tv < (s?.allocated ?? 0)
  const totalBad = total !== null && (total === "" || !Number.isInteger(tv) || tv < 0 || belowAllocated)

  async function saveTotal() {
    const r = await act.run(() => api.put<AiQuotaSummary>("/admin/ai-quota", { monthly_total: tv }))
    if (r) { setData(r); setTotal(null) }
  }

  const stats: [string, string][] = s ? [
    ["Tháng", s.month.split("-").reverse().join("/")],
    ["Đã dùng", s.enabled ? `${n(s.used_total)} / ${n(s.total)}` : n(s.used_total)],
    ["Đã chia", n(s.allocated)],
    ["Chưa chia", s.enabled ? n(s.unallocated) : "—"],
  ] : []

  return (
    <Card title="Hạn mức AI theo tháng">
      <p className="mb-3 text-sm text-slate-500">
        Mỗi lần trợ lý AI điều tra hồ sơ hay đọc ảnh biên lai là một <b>lượt gọi AI</b>. Đặt hạn mức tổng cho doanh nghiệp rồi chia cho
        từng nhân viên; ai hết phần sẽ tạm không dùng được AI tới đầu tháng sau nhưng vẫn làm việc bình thường (chế độ Quy tắc, nhập tay).
      </p>
      {q.error && <Alert>{q.error}</Alert>}
      {s && (
        <>
          <div className="mb-4 grid gap-3 sm:grid-cols-4">
            {stats.map(([k, v]) => (
              <div key={k} className="rounded-xl border border-line px-3 py-2">
                <div className="text-xs text-slate-500">{k}</div>
                <div className="text-lg font-semibold tabular-nums">{v}</div>
              </div>
            ))}
          </div>
          {s.enabled && (
            <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
              <Bar used={s.used_total} quota={s.total} />
              <span className="text-slate-500">trong đó {n(s.used_system)} lượt của hệ thống (nạp tài liệu, kiểm thử)</span>
            </div>
          )}
          {!s.enabled && <div className="mb-3"><Alert tone="amber">Chưa bật hạn mức: AI đang không bị giới hạn theo tháng. Nhập hạn mức tổng để bật.</Alert></div>}
          <div className="mb-4 flex flex-wrap items-end gap-3 border-b border-line pb-4">
            <Field label="Hạn mức tổng của doanh nghiệp (lượt / tháng)">
              <input type="number" min={0} className={`${inputCls} w-48 tabular-nums`} value={total ?? String(s.total)} onChange={(e) => setTotal(e.target.value)} />
            </Field>
            <Button disabled={total === null || totalBad || tv === s.total || act.busy} onClick={saveTotal}>{act.busy ? "Đang lưu..." : "Lưu hạn mức tổng"}</Button>
            {belowAllocated && <span className="pb-2 text-xs text-red-600">Không được nhỏ hơn phần đã chia ({n(s.allocated)}).</span>}
            <span className="pb-2 text-xs text-slate-400">Đặt 0 để tắt giới hạn.</span>
          </div>
          {act.error && <div className="mb-3"><Alert>{act.error}</Alert></div>}
          {users.length === 0 ? <Empty>Chưa có nhân viên.</Empty> : (
            <Table head={["Nhân viên", "Đã dùng tháng này", "Hạn mức tháng", ""]}>
              {users.map((u) => {
                const row = s.users.find((x) => x.user_id === u.id)
                return <UserRow key={u.id + ":" + (row?.quota ?? 0)} u={u} row={row} s={s} onSaved={setData} />
              })}
            </Table>
          )}
          {s.enabled && <p className="mt-2 text-xs text-slate-500">Nhân viên chưa được chia sẽ không dùng được AI khi hạn mức đang bật.</p>}
        </>
      )}
    </Card>
  )
}
