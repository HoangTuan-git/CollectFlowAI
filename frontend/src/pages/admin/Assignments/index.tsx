// Phân công hồ sơ (03/12; K15: thao tác phân công = Kế toán trưởng, hạn mức AI = quản trị hệ thống; vai trò kia chỉ xem): khối lượng việc theo nhân viên · chuyển người phụ trách hồ sơ (một/nhiều) ·
// người phụ trách MẶC ĐỊNH của khách hàng (thay cho nạp lại CSV). Quyền thật kiểm ở backend:
// POST /api/admin/cases/reassign (case-service) · GET /api/admin/customers, PATCH /api/admin/customers/{id}/assignee
// (customer-service). Chuyển hồ sơ ⇒ người cũ hết thấy, người mới thấy (case.scope_changed ⇒ ledger, customer, đồ thị).
import { useMemo, useState } from "react"
import { api } from "@/api/client"
import type { CaseSummary, UserOut } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Field, SkeletonTable, Table, Td, inputCls, statusTone, useAction, useLoad } from "@/components/ui"
import { CASE_STATUS_LABEL, ROLE_LABEL, tenHienThi, vnd } from "@/components/format"
import AiQuota from "./AiQuota"
import { isManager, isSysAdmin, useRole } from "@/auth/roles"

interface CustomerRow { id: string; code: string; name: string; contact_ref: string | null; assigned_staff_id: string | null }
const CLOSED = new Set(["RESOLVED", "CLOSED"])
const isOpen = (c: CaseSummary) => !CLOSED.has(c.status)

function Workload({ users, cases }: { users: UserOut[]; cases: CaseSummary[] }) {
  const rows = users.map((u) => {
    const mine = cases.filter((c) => c.owner_id === u.id && isOpen(c))
    return {
      u,
      open: mine.length,
      balance: mine.reduce((s, c) => s + (c.balance || 0), 0),
      late30: mine.filter((c) => c.overdue_days > 30).length,
      pending: mine.filter((c) => c.status === "PROPOSED").length,
    }
  }).filter((r) => r.u.role !== "admin" || r.open > 0)
  const maxOpen = Math.max(1, ...rows.map((r) => r.open))
  const lockedHolding = rows.filter((r) => !r.u.active && r.open > 0)
  return (
    <Card title="Khối lượng việc theo nhân viên">
      {lockedHolding.length > 0 && (
        <div className="mb-3"><Alert tone="amber">
          {lockedHolding.map((r) => tenHienThi(r.u.full_name)).join(", ")} đã bị khoá nhưng vẫn giữ {lockedHolding.reduce((s, r) => s + r.open, 0)} hồ sơ đang mở — hãy chuyển cho người khác ở bảng dưới.
        </Alert></div>
      )}
      <Table head={["Nhân viên", "Hồ sơ đang mở", "Dư nợ đang giữ", "Quá hạn > 30 ngày", "Chờ duyệt"]}>
        {rows.sort((a, b) => b.open - a.open).map((r) => (
          <tr key={r.u.id}>
            <Td>
              <div className="font-medium">{tenHienThi(r.u.full_name)}</div>
              <div className="text-xs text-slate-500">{ROLE_LABEL[r.u.role]}{!r.u.active && <> · <Badge tone="gray">Đã khoá</Badge></>}</div>
            </Td>
            <Td>
              <div className="flex items-center gap-2">
                <span className="w-6 text-right font-semibold tabular-nums">{r.open}</span>
                <span className="h-2 w-28 rounded-full bg-slate-100"><span className="block h-2 rounded-full bg-accent" style={{ width: `${(r.open / maxOpen) * 100}%` }} /></span>
              </div>
            </Td>
            <Td className="tabular-nums">{vnd(r.balance)}</Td>
            <Td>{r.late30 > 0 ? <Badge tone="red">{r.late30}</Badge> : <span className="text-slate-400">0</span>}</Td>
            <Td>{r.pending > 0 ? <Badge tone="amber">{r.pending}</Badge> : <span className="text-slate-400">0</span>}</Td>
          </tr>
        ))}
      </Table>
      <p className="mt-2 text-xs text-slate-500">Dư nợ chỉ tính tiền đã xác minh (Rule Engine). Hồ sơ đã xử lý / đóng không tính.</p>
    </Card>
  )
}

function Reassign({ users, cases, onDone }: { users: UserOut[]; cases: CaseSummary[]; onDone: () => void }) {
  const [owner, setOwner] = useState("")
  const [onlyOpen, setOnlyOpen] = useState(true)
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [target, setTarget] = useState("")
  const [reason, setReason] = useState("")
  const [msg, setMsg] = useState<string | null>(null)
  const act = useAction()
  const shown = cases.filter((c) => (!owner || c.owner_id === owner) && (!onlyOpen || isOpen(c)))
  const assignable = users.filter((u) => u.active)
  const toggle = (id: string) => setPicked((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const allOn = shown.length > 0 && shown.every((c) => picked.has(c.id))

  async function go() {
    const r = await act.run(() => api.post<{ moved: string[]; unchanged: number; owner_name: string }>("/admin/cases/reassign",
      { case_ids: [...picked], owner_id: target, reason: reason.trim() || undefined }))
    if (r) {
      setMsg(r.moved.length ? `Đã chuyển ${r.moved.length} hồ sơ (${r.moved.join(", ")}) cho ${r.owner_name}.` + (r.unchanged ? ` ${r.unchanged} hồ sơ đã thuộc người này.` : "")
        : `Không có hồ sơ nào cần chuyển — tất cả đã thuộc ${r.owner_name}.`)
      setPicked(new Set()); setReason(""); onDone()
    }
  }

  return (
    <Card title="Chuyển người phụ trách hồ sơ">
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Field label="Đang giữ bởi">
          <select className={`${inputCls} w-56`} value={owner} onChange={(e) => { setOwner(e.target.value); setPicked(new Set()) }}>
            <option value="">Mọi nhân viên</option>
            {users.map((u) => <option key={u.id} value={u.id}>{tenHienThi(u.full_name)}{u.active ? "" : " (đã khoá)"}</option>)}
          </select>
        </Field>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} /> Chỉ hồ sơ đang mở</label>
      </div>
      {shown.length === 0 ? <Empty>Không có hồ sơ phù hợp.</Empty> : (
        <Table head={["", "Mã", "Khách hàng", "Trạng thái", "Số dư", "Đang giữ bởi"]}>
          {shown.map((c) => (
            <tr key={c.id} className={picked.has(c.id) ? "bg-accent-soft" : ""}>
              <Td><input type="checkbox" aria-label={`Chọn ${c.code}`} checked={picked.has(c.id)} onChange={() => toggle(c.id)} /></Td>
              <Td className="font-mono font-semibold">{c.code}</Td>
              <Td>{tenHienThi(c.customer_name)}<div className="text-xs text-slate-400">{c.customer_code}</div></Td>
              <Td><Badge tone={statusTone(c.status)}>{CASE_STATUS_LABEL[c.status]}</Badge></Td>
              <Td className="tabular-nums">{vnd(c.balance)}</Td>
              <Td>{c.owner_name ? tenHienThi(c.owner_name) : "-"}</Td>
            </tr>
          ))}
        </Table>
      )}
      <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-line pt-3">
        <Button variant="ghost" disabled={!shown.length} onClick={() => setPicked(allOn ? new Set() : new Set(shown.map((c) => c.id)))}>
          {allOn ? "Bỏ chọn tất cả" : `Chọn tất cả (${shown.length})`}
        </Button>
        <Field label="Chuyển cho">
          <select className={`${inputCls} w-56`} value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">— Chọn người nhận —</option>
            {assignable.map((u) => <option key={u.id} value={u.id}>{tenHienThi(u.full_name)} ({ROLE_LABEL[u.role]})</option>)}
          </select>
        </Field>
        <Field label="Lý do (ghi vào nhật ký)">
          <input className={`${inputCls} w-64`} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ví dụ: cân tải, nhân viên nghỉ phép" />
        </Field>
        <Button disabled={!picked.size || !target || act.busy} onClick={go}>{act.busy ? "Đang chuyển..." : `Chuyển ${picked.size || ""} hồ sơ`}</Button>
      </div>
      {act.error && <div className="mt-2"><Alert>{act.error}</Alert></div>}
      {msg && <div className="mt-2"><Alert tone="green">{msg}</Alert></div>}
    </Card>
  )
}

function CustomerAssignee({ c, users, cases, onDone }: { c: CustomerRow; users: UserOut[]; cases: CaseSummary[]; onDone: (m: string) => void }) {
  const [staff, setStaff] = useState(c.assigned_staff_id ?? "")
  const [moveOpen, setMoveOpen] = useState(true)
  const act = useAction()
  const open = cases.filter((x) => x.customer_code === c.code && isOpen(x))
  const current = users.find((u) => u.id === c.assigned_staff_id)
  const dirty = staff !== (c.assigned_staff_id ?? "")
  async function save() {
    const r = await act.run(async () => {
      await api.patch(`/admin/customers/${c.id}/assignee`, { staff_id: staff || null })
      const toMove = moveOpen && staff ? open.filter((x) => x.owner_id !== staff).map((x) => x.id) : []
      if (toMove.length) await api.post("/admin/cases/reassign", { case_ids: toMove, owner_id: staff, reason: `Đổi người phụ trách khách ${c.code}` })
      return toMove.length
    })
    if (r !== undefined) onDone(`Khách ${c.code}: đã đổi người phụ trách${r ? `, chuyển ${r} hồ sơ đang mở` : ""}.`)
  }
  return (
    <tr>
      <Td className="font-mono font-semibold">{c.code}</Td>
      <Td>{tenHienThi(c.name)}</Td>
      <Td>{current ? <>{tenHienThi(current.full_name)}{!current.active && <> <Badge tone="gray">đã khoá</Badge></>}</> : <span className="text-amber-700">Chưa có — hồ sơ mới sẽ không mở được</span>}</Td>
      <Td>
        <select className={`${inputCls} w-52`} value={staff} onChange={(e) => setStaff(e.target.value)}>
          <option value="">— Chưa phân công —</option>
          {users.filter((u) => u.active || u.id === staff).map((u) => <option key={u.id} value={u.id}>{tenHienThi(u.full_name)}</option>)}
        </select>
        {dirty && open.length > 0 && (
          <label className="mt-1 flex items-center gap-1.5 text-xs text-slate-600">
            <input type="checkbox" checked={moveOpen} onChange={(e) => setMoveOpen(e.target.checked)} /> Chuyển luôn {open.length} hồ sơ đang mở
          </label>
        )}
      </Td>
      <Td>
        <Button disabled={!dirty || act.busy} onClick={save}>Lưu</Button>
        {act.error && <div className="mt-1 max-w-xs"><Alert>{act.error}</Alert></div>}
      </Td>
    </tr>
  )
}

export default function Assignments() {
  const users = useLoad(() => api.get<UserOut[]>("/admin/users"), [])
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const customers = useLoad(() => api.get<CustomerRow[]>("/admin/customers"), [])
  const [flash, setFlash] = useState<string | null>(null)
  const reload = () => { cases.reload(); customers.reload() }
  // K15: chỉ giao hồ sơ cho nhân viên tài chính / Kế toán trưởng (quản trị hệ thống không phụ trách hồ sơ)
  const staff = useMemo(() => (users.data ?? []).filter((u) => u.role === "finance_staff" || u.role === "manager"), [users.data])
  const role = useRole()
  const loading = (users.loading && !users.data) || (cases.loading && !cases.data)
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Phân công hồ sơ &amp; hạn mức AI</h1>
        <p className="text-sm text-slate-500">Nhân viên chỉ thấy hồ sơ được giao cho mình. Chuyển hồ sơ có hiệu lực ngay: người mới thấy, người cũ hết thấy; mọi lần chuyển được ghi vào nhật ký.</p>
      </div>
      {loading && <SkeletonTable rows={4} cols={5} />}
      {(users.error || cases.error) && <Alert>{users.error || cases.error}</Alert>}
      {users.data && cases.data && (
        <>
          <Workload users={staff} cases={cases.data} />
          {isManager(role) && <Reassign users={staff} cases={cases.data} onDone={reload} />}
          {isSysAdmin(role) && <AiQuota users={staff.filter((u) => u.active)} />}
          {isManager(role) && <Card title="Người phụ trách mặc định của khách hàng">
            <p className="mb-3 text-sm text-slate-500">Hồ sơ MỚI mở cho khách sẽ giao cho người này (thay cho việc nạp lại CSV khách hàng).</p>
            {flash && <div className="mb-2"><Alert tone="green">{flash}</Alert></div>}
            {customers.error && <Alert>{customers.error}</Alert>}
            {customers.data && (customers.data.length === 0 ? <Empty>Chưa có khách hàng.</Empty> : (
              <Table head={["Mã", "Khách hàng", "Đang phụ trách", "Đổi sang", ""]}>
                {customers.data.map((c) => (
                  <CustomerAssignee key={c.id + (c.assigned_staff_id ?? "")} c={c} users={staff} cases={cases.data!}
                    onDone={(m) => { setFlash(m); reload() }} />
                ))}
              </Table>
            ))}
          </Card>}
        </>
      )}
    </div>
  )
}
