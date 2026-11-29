import { useState, type FormEvent } from "react"
import { api } from "@/api/client"
import type { ImportOut } from "@/api/types"
import { Alert, Button, Card, Field, Table, Td, inputCls, useAction } from "@/components/ui"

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
      <h1 className="text-xl font-bold">Nguồn dữ liệu (nhập CSV)</h1>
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
