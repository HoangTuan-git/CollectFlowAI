import { useState, type FormEvent } from "react"
import { api } from "@/api/client"
import type { DocumentOut, ImportOut } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Field, Table, Td, inputCls, statusTone, useAction, useLoad } from "@/components/ui"
import { DocKindBadge } from "@/components/graph"
import { DOC_KIND_LABEL, fmtDate } from "@/components/format"

const ENTITIES: Record<string, { label: string; cols: string }> = {
  customers: { label: "Khách hàng", cols: "code, name, contact_ref, assigned_staff_email" },
  contracts: { label: "Hợp đồng", cols: "code, customer_code, start_date, end_date, terms_version" },
  invoices: { label: "Hoá đơn", cols: "invoice_no, contract_code, amount, due_date, currency" },
  payments: { label: "Giao dịch thanh toán", cols: "invoice_no, provider, provider_ref, amount, status, verified_at" },
  agreements: { label: "Thoả thuận", cols: "invoice_no, type, new_due_date, status, note" },
}

export default function DataSources() {
  const [entity, setEntity] = useState("customers")
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<(ImportOut & { entity: string }) | null>(null)
  const act = useAction()

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    setResult(null)
    const fd = new FormData()
    fd.append("file", file)
    const r = await act.run(() => api.upload<ImportOut>(`/admin/imports/${entity}`, fd))
    if (r) setResult({ ...r, entity })
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Nguồn dữ liệu</h1>
      <DocumentsAdmin />
      <Card title="Tải tệp CSV lên">
        <form onSubmit={submit} className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Loại dữ liệu">
              <select className={inputCls} value={entity} onChange={(e) => { setEntity(e.target.value); setResult(null) }}>
                {Object.entries(ENTITIES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </select>
            </Field>
            <Field label="Tệp CSV (UTF-8, dòng 1 là tiêu đề)">
              <input className={inputCls} type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </Field>
          </div>
          <p className="text-xs text-slate-500">Cột của {ENTITIES[entity].label.toLowerCase()}: <span className="font-mono">{ENTITIES[entity].cols}</span>. Bản ghi đã tồn tại sẽ báo lỗi theo dòng; giao dịch SUCCESS đã xác minh không bị ghi đè.</p>
          <Button type="submit" disabled={!file || act.busy}>{act.busy ? "Đang nhập..." : "Nhập dữ liệu"}</Button>
          {act.error && <Alert>{act.error}</Alert>}
        </form>
      </Card>
      {result && (
        <Card title={`Kết quả nhập ${ENTITIES[result.entity].label.toLowerCase()}`}>
          <Alert tone={result.errors.length ? "amber" : "green"}>Đã tạo/cập nhật {result.created} dòng; {result.errors.length} dòng lỗi.</Alert>
          {result.errors.length > 0 && (
            <div className="mt-3">
              <Table head={["Dòng", "Lỗi"]}>
                {result.errors.map((er, i) => <tr key={i}><Td className="w-20 font-mono">{er.row}</Td><Td>{er.message}</Td></tr>)}
              </Table>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}


// UC03 (docs/07 §8.5): tài liệu nghiệp vụ — nháp ⇒ admin duyệt (tách đoạn, lập chỉ mục) ⇒ thu hồi (tắt khỏi truy xuất).
function DocumentsAdmin() {
  const [status, setStatus] = useState("")
  const docs = useLoad(() => api.get<DocumentOut[]>(`/documents${status ? `?status=${status}` : ""}`), [status])
  const [file, setFile] = useState<File | null>(null)
  const [kind, setKind] = useState("appendix")
  const [title, setTitle] = useState("")
  const [code, setCode] = useState("")
  const [link, setLink] = useState("")
  const [effFrom, setEffFrom] = useState("")
  const act = useAction()

  async function upload(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    const f = new FormData()
    f.append("file", file); f.append("kind", kind); f.append("title", title || file.name)
    if (code) f.append("code", code)
    const ref = link.trim()
    if (ref.startsWith("CF-")) f.append("case", ref)
    else if (ref.startsWith("HD-")) f.append("contract", ref)
    else if (ref.startsWith("KH-")) f.append("customer", ref)
    if (effFrom) f.append("effective_from", effFrom)
    const r = await act.run(() => api.upload<DocumentOut>("/documents", f))
    if (r) { setFile(null); setTitle(""); setCode(""); docs.reload() }
  }
  async function change(id: string, op: "approve" | "revoke") {
    const r = await act.run(() => api.post(`/documents/${id}/${op}`))
    if (r) docs.reload()
  }
  return (
    <Card title="Tài liệu nghiệp vụ (hợp đồng, phụ lục, biên bản, email, chứng từ)">
      <p className="text-sm text-slate-600">Tài liệu admin tải lên ở trạng thái <b>nháp</b>; chỉ sau khi <b>duyệt</b> mới được tách đoạn và đưa vào Knowledge Graph để AI Agent tham chiếu. <b>Thu hồi</b> ⇒ Agent không còn dùng tài liệu này.</p>
      <form onSubmit={upload} className="mt-3 grid gap-2 md:grid-cols-3">
        <Field label="Tệp (TXT, MD, PDF, DOCX tối đa 5 MB)"><input className={inputCls} type="file" accept=".txt,.md,.pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
        <Field label="Loại">
          <select className={inputCls} value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(DOC_KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Gắn với (CF-xxxx, HD-xx hoặc KH-xx)"><input className={inputCls} value={link} onChange={(e) => setLink(e.target.value)} placeholder="HD-06" /></Field>
        <Field label="Tiêu đề"><input className={inputCls} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
        <Field label="Mã tài liệu (tuỳ chọn)"><input className={inputCls} value={code} onChange={(e) => setCode(e.target.value)} placeholder="PL-1006" /></Field>
        <Field label="Hiệu lực từ (tuỳ chọn)"><input className={inputCls} type="date" value={effFrom} onChange={(e) => setEffFrom(e.target.value)} /></Field>
        <div className="md:col-span-3"><Button type="submit" disabled={!file || act.busy}>Tải lên (nháp)</Button></div>
      </form>
      {act.error && <div className="mt-2"><Alert>{act.error}</Alert></div>}
      <div className="mt-4 flex items-center gap-2 text-sm">
        <span>Lọc:</span>
        <select className={`${inputCls} max-w-[160px]`} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Tất cả</option><option value="draft">Nháp</option><option value="approved">Đã duyệt</option><option value="revoked">Đã thu hồi</option>
        </select>
      </div>
      {docs.error && <div className="mt-2"><Alert>{docs.error}</Alert></div>}
      <div className="mt-2">
        {docs.data?.length === 0 ? <Empty>Không có tài liệu.</Empty> : (
          <Table head={["Mã", "Loại", "Tiêu đề", "Trạng thái", "Tạo lúc", ""]}>
            {docs.data?.map((d) => (
              <tr key={d.id}>
                <Td className="font-mono text-xs">{d.code}</Td>
                <Td><DocKindBadge kind={d.kind} /></Td>
                <Td>{d.title}</Td>
                <Td><Badge tone={statusTone(d.status)}>{d.status}</Badge></Td>
                <Td className="text-xs text-slate-500">{fmtDate(d.created_at)}</Td>
                <Td className="text-right">
                  {d.status === "draft" && <Button variant="secondary" onClick={() => change(d.id, "approve")} disabled={act.busy}>Duyệt</Button>}
                  {d.status === "approved" && <Button variant="danger" onClick={() => change(d.id, "revoke")} disabled={act.busy}>Thu hồi</Button>}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </div>
    </Card>
  )
}
