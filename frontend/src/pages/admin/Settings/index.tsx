import { useState, type FormEvent } from "react"
import { api } from "@/api/client"
import type { Role, UserOut } from "@/api/types"
import { Alert, Badge, Button, Card, Field, Table, Td, inputCls, useAction, useLoad, SkeletonTable, SkeletonText } from "@/components/ui"
import { MODE_LABEL, MODE_TIP, ROLE_LABEL, fmtDate, tenHienThi, vnd } from "@/components/format"
import { cum } from "@/components/cum"
import AiQuota from "@/pages/admin/Assignments/AiQuota"   // K22: hạn mức AI = cấu hình hệ thống (chuyển từ trang Phân công)

function UserRow({ u, onDone }: { u: UserOut; onDone: () => void }) {
  const [role, setRole] = useState<Role>(u.role)
  const [limit, setLimit] = useState(String(u.approval_limit))
  const act = useAction()
  const dirty = role !== u.role || Number(limit) !== u.approval_limit
  // đặt lại mật khẩu: admin nhập mật khẩu mới (2 lần), không bao giờ hiện lại mật khẩu cũ/mới sau khi lưu
  const [pw, setPw] = useState<{ open: boolean; a: string; b: string; done: boolean }>({ open: false, a: "", b: "", done: false })
  const pwErr = pw.a && pw.a.length < 8 ? "Tối thiểu 8 ký tự." : pw.b && pw.a !== pw.b ? "Hai lần nhập không khớp." : null
  async function save(patch: Partial<UserOut> & { password?: string }) {
    const r = await act.run(() => api.patch(`/admin/users/${u.id}`, patch))
    if (r) onDone()
    return r
  }
  async function resetPw() {
    if (pwErr || !pw.a || pw.a !== pw.b) return
    const r = await act.run(() => api.patch(`/admin/users/${u.id}`, { password: pw.a }))
    if (r) setPw({ open: false, a: "", b: "", done: true })
  }
  return (
    <tr>
      <Td className="py-4!">{tenHienThi(u.full_name)}<div className="mt-0.5 text-xs text-slate-400">{u.email}</div></Td>
      <Td className="py-4!"><select className={inputCls} value={role} onChange={(e) => setRole(e.target.value as Role)}>
        <option value="finance_staff">{ROLE_LABEL.finance_staff}</option><option value="manager">{ROLE_LABEL.manager}</option><option value="admin">{ROLE_LABEL.admin}</option></select></Td>
      <Td className="py-4!"><input className={`${inputCls} w-36`} type="number" min={0} value={limit} onChange={(e) => setLimit(e.target.value)} /><div className="mt-1.5 pl-1 text-xs text-slate-400">{vnd(Number(limit) || 0)}</div></Td>
      <Td className="py-4!"><Badge tone={u.active ? "green" : "gray"}>{u.active ? "Hoạt động" : "Đã khoá"}</Badge></Td>
      <Td className="py-4!">
        <div className="flex gap-1">
          <Button disabled={!dirty || act.busy} onClick={() => save({ role, approval_limit: Number(limit) || 0 })}>Lưu</Button>
          <Button variant="secondary" disabled={act.busy} onClick={() => save({ active: !u.active })}>{u.active ? "Khoá" : "Mở khoá"}</Button>
          <Button variant="ghost" disabled={act.busy} onClick={() => setPw({ open: !pw.open, a: "", b: "", done: false })}>Đặt lại mật khẩu</Button>
        </div>
        {pw.open && (
          <form className="mt-2 flex max-w-md flex-wrap items-start gap-2" onSubmit={(e) => { e.preventDefault(); void resetPw() }}>
            <input className={`${inputCls} w-40`} type="password" autoComplete="new-password" placeholder="Mật khẩu mới" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} />
            <input className={`${inputCls} w-40`} type="password" autoComplete="new-password" placeholder="Nhập lại" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} />
            <Button type="submit" disabled={act.busy || !!pwErr || !pw.a || pw.a !== pw.b}>Đặt mật khẩu</Button>
            {pwErr && <div className="w-full text-xs text-rose-700">{pwErr}</div>}
            <div className="w-full text-xs text-slate-500">Báo mật khẩu mới cho nhân viên qua kênh riêng. Thao tác được ghi vào nhật ký (không lưu mật khẩu).</div>
          </form>
        )}
        {pw.done && <div className="mt-1 text-xs text-emerald-700">Đã đặt mật khẩu mới.</div>}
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
      <h1 className="text-xl font-bold">{cum("Người dùng|& hệ thống")}</h1>
      <SystemStatusCard />
      {users.loading && !users.data && <SkeletonTable rows={4} cols={5} />}
      {users.error && <Alert>{users.error}</Alert>}
      {users.data && (
        <Card title="Người dùng">
          <Table head={["Người dùng", "Vai trò", "Hạn mức duyệt (VND)", "Trạng thái", ""]}>
            {users.data.map((u) => <UserRow key={u.id + u.role + u.approval_limit + u.active} u={u} onDone={users.reload} />)}
          </Table>
          <p className="mt-2 text-xs text-slate-500">Không vai trò nào duyệt vượt hạn mức của mình. Mọi thay đổi người dùng, vai trò, hạn mức được ghi vào nhật ký và Quản trị nhìn thấy để giám sát.</p>
        </Card>
      )}
      {users.data && <AiQuota users={users.data.filter((u) => u.active && (u.role === "finance_staff" || u.role === "manager"))} />}
      <Card title="Thêm người dùng">
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
          <Field label="Email"><input className={inputCls} type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Họ tên"><input className={inputCls} required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Mật khẩu (tối thiểu 6 ký tự)"><input className={inputCls} type="password" minLength={6} required autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <Field label="Vai trò"><select className={inputCls} value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
            <option value="finance_staff">{ROLE_LABEL.finance_staff}</option><option value="manager">{ROLE_LABEL.manager}</option><option value="admin">{ROLE_LABEL.admin}</option></select></Field>
          <Field label="Hạn mức duyệt (VND)"><input className={inputCls} type="number" min={0} value={f.approval_limit} onChange={(e) => setF({ ...f, approval_limit: e.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={create.busy}>Tạo người dùng</Button></div>
        </form>
        {create.error && <div className="mt-2"><Alert>{create.error}</Alert></div>}
      </Card>
    </div>
  )
}


interface SystemStatus {
  agent_mode_default: string
  llm: { configured: boolean; model: string; embed_model: string; embed_dim: number; rpm: number; embed_texts_per_min: number; daily_cap: number; used_today: number; failed_today: number }
  graph: { configured: boolean; sync_on: boolean; pending_outbox: number; last_synced_at: string | null; last_error: string | null; matches_postgres?: boolean | null; nodes?: number; edges?: number; unreachable?: string }
  embedding: { active_chunks: number; pending: number }
}

// UC04: trạng thái tích hợp — KHÔNG hiển thị khoá/mật khẩu (backend cũng không trả).
function SystemStatusCard() {
  const st = useLoad(() => api.get<SystemStatus>("/admin/status"), [])
  const d = st.data
  return (
    <Card title="Trạng thái hệ thống (AI, Knowledge Graph, chỉ mục)" actions={<Button variant="secondary" onClick={st.reload}>Làm mới</Button>}>
      {st.loading && !d && <div role="status" aria-busy="true" className="grid gap-4 md:grid-cols-3"><span className="sr-only">Đang tải trạng thái…</span><SkeletonText lines={4} /><SkeletonText lines={4} /><SkeletonText lines={4} /></div>}
      {st.error && <Alert>{st.error}</Alert>}
      {d && (
        <div className="grid gap-4 text-sm md:grid-cols-3">
          <div className="space-y-1">
            <div className="font-semibold">AI (mô hình ngôn ngữ)</div>
            <div>{d.llm.configured ? <Badge tone="green">Đã cấu hình khoá</Badge> : <Badge tone="amber">Chưa có khoá — chỉ chế độ Quy tắc</Badge>}</div>
            <div className="text-slate-600">Model: <span className="font-mono">{d.llm.model}</span> · {d.llm.rpm} lượt/phút</div>
            <div className="text-slate-600">Embedding: <span className="font-mono">{d.llm.embed_model}</span> ({d.llm.embed_dim} chiều) · {d.llm.embed_texts_per_min} chuỗi/phút</div>
            <div>Hôm nay: <b>{d.llm.used_today}</b>{d.llm.daily_cap > 0 ? ` / ${d.llm.daily_cap} lượt` : " lượt (không đặt trần)"}{d.llm.failed_today ? `, ${d.llm.failed_today} lượt lỗi` : ""}</div>
            <div className="text-slate-600">Chế độ agent mặc định: <span title={MODE_TIP[d.agent_mode_default === "llm" ? "llm" : "rules"]} className="cursor-help underline decoration-dotted">{MODE_LABEL[d.agent_mode_default === "llm" ? "llm" : "rules"]}</span></div>
          </div>
          <div className="space-y-1">
            <div className="font-semibold">Knowledge Graph (Neo4j)</div>
            <div>{!d.graph.configured ? <Badge tone="amber">Chưa cấu hình — truy xuất dùng từ khoá</Badge>
              : d.graph.unreachable ? <Badge tone="red">Không kết nối được</Badge>
              : d.graph.matches_postgres ? <Badge tone="green">Khớp Postgres</Badge> : <Badge tone="amber">Chưa khớp (đang đồng bộ?)</Badge>}</div>
            {d.graph.nodes != null && <div className="text-slate-600">{d.graph.nodes} nút · {d.graph.edges} cạnh</div>}
            <div className="text-slate-600">Worker đồng bộ: {d.graph.sync_on ? "bật" : "tắt"} · chờ xử lý: {d.graph.pending_outbox}</div>
            <div className="text-slate-600">Đồng bộ gần nhất: {d.graph.last_synced_at ? fmtDate(d.graph.last_synced_at) : "-"}</div>
            {d.graph.last_error && <div className="text-rose-700">Lỗi gần nhất: {d.graph.last_error}</div>}
          </div>
          <div className="space-y-1">
            <div className="font-semibold">Chỉ mục văn bản</div>
            <div>{d.embedding.pending === 0 ? <Badge tone="green">Đã lập chỉ mục đủ</Badge> : <Badge tone="amber">{d.embedding.pending} đoạn chưa embed</Badge>}</div>
            <div className="text-slate-600">{d.embedding.active_chunks} đoạn đang dùng (chính sách, tài liệu, phản hồi)</div>
            <div className="text-xs text-slate-500">Đoạn chưa embed vẫn tra được bằng từ khoá; chạy <span className="font-mono">scripts/embed_pending.py</span> để lập chỉ mục ngữ nghĩa.</div>
          </div>
        </div>
      )}
    </Card>
  )
}
