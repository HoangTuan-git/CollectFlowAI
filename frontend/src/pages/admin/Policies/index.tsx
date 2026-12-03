import { useState, type FormEvent } from "react"
import { api, qs } from "@/api/client"
import type { PolicyDoc, PolicySearch, PolicyVersion } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Field, inputCls, statusTone, useAction, useLoad, SkeletonList } from "@/components/ui"
import { fmtDate } from "@/components/format"
import { isManager, useRole } from "@/auth/roles"

const VERSION_STATUS: Record<string, string> = { draft: "Nháp", approved: "Đã duyệt", revoked: "Đã thu hồi" }

function VersionRow({ v, onDone }: { v: PolicyVersion; onDone: () => void }) {
  const act = useAction()
  const canDecide = isManager(useRole())   // K15: DUYỆT/thu hồi chính sách = Kế toán trưởng; admin chỉ soạn nháp
  async function go(kind: "approve" | "revoke") {
    const r = await act.run(() => api.post(`/admin/policy-versions/${v.id}/${kind}`))
    if (r) onDone()
  }
  return (
    <li className="rounded-md border border-slate-200 p-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Phiên bản {v.version}</span>
        <Badge tone={statusTone(v.status)}>{VERSION_STATUS[v.status] ?? v.status}</Badge>
        <span className="text-xs text-slate-500">Hiệu lực: {fmtDate(v.effective_from)} - {v.effective_to ? fmtDate(v.effective_to) : "chưa kết thúc"}</span>
        <span className="ml-auto flex gap-1">
          {canDecide && v.status === "draft" && <Button disabled={act.busy} onClick={() => go("approve")}>Duyệt</Button>}
          {!canDecide && v.status === "draft" && <span className="text-xs text-slate-500">Chờ Kế toán trưởng duyệt</span>}
          {canDecide && v.status === "approved" && <Button variant="danger" disabled={act.busy} onClick={() => go("revoke")}>Thu hồi</Button>}
        </span>
      </div>
      <details className="mt-1"><summary className="cursor-pointer text-xs text-slate-500">Nội dung</summary><pre className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs">{v.content}</pre></details>
      {act.error && <div className="mt-1"><Alert>{act.error}</Alert></div>}
    </li>
  )
}

function NewVersion({ doc, onDone }: { doc: PolicyDoc; onDone: () => void }) {
  const [version, setVersion] = useState("")
  const [from, setFrom] = useState("")
  const [to, setTo] = useState("")
  const [content, setContent] = useState("")
  const act = useAction()
  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => api.post(`/admin/policies/${doc.id}/versions`, { version, effective_from: from, effective_to: to || null, content }))
    if (r) { setVersion(""); setFrom(""); setTo(""); setContent(""); onDone() }
  }
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-sm text-indigo-700">Thêm phiên bản mới</summary>
      <form onSubmit={submit} className="mt-2 space-y-2">
        <div className="grid gap-2 sm:grid-cols-3">
          <Field label="Phiên bản"><input className={inputCls} required value={version} onChange={(e) => setVersion(e.target.value)} /></Field>
          <Field label="Hiệu lực từ"><input className={inputCls} type="date" required value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="Hiệu lực đến (tuỳ chọn)"><input className={inputCls} type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        </div>
        <Field label="Nội dung (đoạn cách nhau bằng dòng trống, mỗi đoạn bắt đầu bằng mã mục, ví dụ §2.1)"><textarea className={inputCls} rows={5} required value={content} onChange={(e) => setContent(e.target.value)} /></Field>
        <Button type="submit" disabled={act.busy}>Tạo bản nháp</Button>
        {act.error && <Alert>{act.error}</Alert>}
      </form>
    </details>
  )
}

export default function Policies() {
  const docs = useLoad(() => api.get<PolicyDoc[]>("/admin/policies"), [])
  const [code, setCode] = useState("")
  const [title, setTitle] = useState("")
  const create = useAction()
  const [q, setQ] = useState("")
  const [asOf, setAsOf] = useState("")
  const [hits, setHits] = useState<PolicySearch | null>(null)
  const search = useAction()

  async function createDoc(e: FormEvent) {
    e.preventDefault()
    const r = await create.run(() => api.post("/admin/policies", { code, title }))
    if (r) { setCode(""); setTitle(""); docs.reload() }
  }
  async function doSearch(e: FormEvent) {
    e.preventDefault()
    setHits(null)
    const r = await search.run(() => api.get<PolicySearch>(`/policies/search${qs({ q, as_of: asOf })}`))
    if (r) setHits(r)
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Chính sách và phiên bản</h1>

      <Card title="Tìm thử chính sách (như agent truy xuất)">
        <form onSubmit={doSearch} className="flex flex-wrap items-end gap-2">
          <div className="min-w-[220px] flex-1"><Field label="Từ khoá"><input className={inputCls} required value={q} onChange={(e) => setQ(e.target.value)} placeholder="ví dụ: gia hạn" /></Field></div>
          <Field label="Có hiệu lực tại ngày"><input className={inputCls} type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} /></Field>
          <Button type="submit" disabled={search.busy}>Tìm</Button>
        </form>
        {search.error && <div className="mt-2"><Alert>{search.error}</Alert></div>}
        {hits && (
          <div className="mt-3 space-y-2">
            {hits.results.length === 0 && <Alert tone="amber">Không có điều khoản hiệu lực{hits.ly_do ? ` (${hits.ly_do})` : ""}. Chỉ phiên bản đã duyệt và đang trong thời hạn hiệu lực mới được truy xuất.</Alert>}
            {hits.results.map((h, i) => (
              <div key={i} className="rounded-md border border-slate-200 p-2 text-sm"><b>{h.doc_code}</b> v{h.version} - {h.section}<p className="mt-1 text-slate-600">{h.text}</p></div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Tạo tài liệu chính sách">
        <form onSubmit={createDoc} className="flex flex-wrap items-end gap-2">
          <Field label="Mã (ví dụ POL-04)"><input className={inputCls} required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          <div className="min-w-[220px] flex-1"><Field label="Tiêu đề"><input className={inputCls} required value={title} onChange={(e) => setTitle(e.target.value)} /></Field></div>
          <Button type="submit" disabled={create.busy}>Tạo</Button>
        </form>
        {create.error && <div className="mt-2"><Alert>{create.error}</Alert></div>}
      </Card>

      {docs.loading && !docs.data && <SkeletonList n={2} />}
      {docs.error && <Alert>{docs.error}</Alert>}
      {docs.data?.length === 0 && <Empty>Chưa có chính sách.</Empty>}
      {docs.data?.map((d) => (
        <Card key={d.id} title={<><span className="font-mono">{d.code}</span> - {d.title}</>}>
          {d.versions.length === 0 ? <Empty>Chưa có phiên bản.</Empty> : <ul className="space-y-2">{d.versions.map((v) => <VersionRow key={v.id} v={v} onDone={docs.reload} />)}</ul>}
          <NewVersion doc={d} onDone={docs.reload} />
        </Card>
      ))}
    </div>
  )
}
