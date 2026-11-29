import { useState, type FormEvent } from "react"
import { api } from "@/api/client"
import type { Role, UserOut } from "@/api/types"
import { Alert, Badge, Button, Card, Field, Spinner, Table, Td, inputCls, useAction, useLoad } from "@/components/ui"
import { ROLE_LABEL, vnd } from "@/components/format"

function UserRow({ u, onDone }: { u: UserOut; onDone: () => void }) {
  const [role, setRole] = useState<Role>(u.role)
  const [limit, setLimit] = useState(String(u.approval_limit))
  const act = useAction()
  const dirty = role !== u.role || Number(limit) !== u.approval_limit
  async function save(patch: Partial<UserOut>) {
    const r = await act.run(() => api.patch(`/admin/users/${u.id}`, patch))
    if (r) onDone()
  }
  return (
    <tr>
      <Td>{u.full_name}<div className="text-xs text-slate-400">{u.email}</div></Td>
      <Td><select className={inputCls} value={role} onChange={(e) => setRole(e.target.value as Role)}>
        <option value="finance_staff">{ROLE_LABEL.finance_staff}</option><option value="admin">{ROLE_LABEL.admin}</option></select></Td>
      <Td><input className={`${inputCls} w-36`} type="number" min={0} value={limit} onChange={(e) => setLimit(e.target.value)} /><div className="text-xs text-slate-400">{vnd(Number(limit) || 0)}</div></Td>
      <Td><Badge tone={u.active ? "green" : "gray"}>{u.active ? "Hoạt động" : "Đã khoá"}</Badge></Td>
      <Td>
        <div className="flex gap-1">
          <Button disabled={!dirty || act.busy} onClick={() => save({ role, approval_limit: Number(limit) || 0 })}>Lưu</Button>
          <Button variant="secondary" disabled={act.busy} onClick={() => save({ active: !u.active })}>{u.active ? "Khoá" : "Mở khoá"}</Button>
        </div>
        {act.error && <div className="mt-1 max-w-xs"><Alert>{act.error}</Alert></div>}
      </Td>
    </tr>
  )
}

export default function Settings() {
  const users = useLoad(() => api.get<UserOut[]>("/admin/users"), [])
  const [f, setF] = useState({ email: "", full_name: "", password: "", role: "finance_staff" as Role, approval_limit: "0" })
  const create = useAction()
  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await create.run(() => api.post("/admin/users", { ...f, approval_limit: Number(f.approval_limit) || 0 }))
    if (r) { setF({ ...f, email: "", full_name: "", password: "" }); users.reload() }
  }
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Cài đặt: người dùng và hạn mức duyệt</h1>
      {users.loading && !users.data && <Spinner />}
      {users.error && <Alert>{users.error}</Alert>}
      {users.data && (
        <Card title="Người dùng">
          <Table head={["Người dùng", "Vai trò", "Hạn mức duyệt (VND)", "Trạng thái", ""]}>
            {users.data.map((u) => <UserRow key={u.id + u.role + u.approval_limit + u.active} u={u} onDone={users.reload} />)}
          </Table>
          <p className="mt-2 text-xs text-slate-500">Quản trị duyệt không giới hạn. Nhân viên chỉ duyệt được đề xuất thu nợ trong hạn mức; thay đổi được ghi vào nhật ký.</p>
        </Card>
      )}
      <Card title="Thêm người dùng">
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
          <Field label="Email"><input className={inputCls} type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Họ tên"><input className={inputCls} required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Mật khẩu (tối thiểu 6 ký tự)"><input className={inputCls} type="password" minLength={6} required autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <Field label="Vai trò"><select className={inputCls} value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
            <option value="finance_staff">{ROLE_LABEL.finance_staff}</option><option value="admin">{ROLE_LABEL.admin}</option></select></Field>
          <Field label="Hạn mức duyệt (VND)"><input className={inputCls} type="number" min={0} value={f.approval_limit} onChange={(e) => setF({ ...f, approval_limit: e.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={create.busy}>Tạo người dùng</Button></div>
        </form>
        {create.error && <div className="mt-2"><Alert>{create.error}</Alert></div>}
      </Card>
    </div>
  )
}
