import { useState, type FormEvent } from "react"
import { Link, useParams } from "react-router-dom"
import { api } from "@/api/client"
import type { ActionType, CaseDetail } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Field, Spinner, Table, Td, inputCls, statusTone, useAction, useLoad } from "@/components/ui"
import { ProposalCard } from "@/components/domain"
import { ACTION_LABEL, CASE_STATUS_LABEL, FLAG_LABEL, PAYMENT_STATUS_LABEL, REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

export default function CaseDetailPage() {
  const { id = "" } = useParams()
  const { data: d, error, loading, reload } = useLoad(() => api.get<CaseDetail>(`/cases/${id}`), [id])

  if (loading && !d) return <Spinner />
  if (error && !d) return <div className="space-y-3"><Alert>{error}</Alert><Link className="text-sm text-indigo-700" to="/cases">Về danh sách hồ sơ</Link></div>
  if (!d) return null
  const ev = d.evaluation

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Link className="text-sm text-indigo-700 hover:underline" to="/cases">Hồ sơ công nợ</Link>
        <span className="text-slate-400">/</span>
        <h1 className="font-mono text-xl font-bold">{d.case.code}</h1>
        <Badge tone={statusTone(d.case.status)}>{CASE_STATUS_LABEL[d.case.status]}</Badge>
        <Link to={`/agent?case=${d.case.id}`} className="ml-auto rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700">Điều tra bằng AI Agent</Link>
      </div>
      {error && <Alert>{error}</Alert>}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Khách hàng và hoá đơn" className="lg:col-span-1">
          <dl className="space-y-1 text-sm">
            <Row k="Khách hàng">{d.customer.name} ({d.customer.code})</Row>
            <Row k="Hợp đồng">{d.contract.code}</Row>
            <Row k="Hoá đơn">{d.invoice.invoice_no}</Row>
            <Row k="Giá trị hoá đơn">{vnd(d.invoice.amount)}</Row>
            <Row k="Hạn gốc">{fmtDate(d.invoice.due_date)}</Row>
            <Row k="Phụ trách">{d.owner.full_name}</Row>
          </dl>
        </Card>
        <Card title="Số dư và đánh giá Rule Engine" className="lg:col-span-2">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Số dư còn phải thu" value={vnd(ev.balance)} strong />
            <Stat label="Đã thu (đã xác minh)" value={vnd(ev.paid_verified)} />
            <Stat label="Đang chờ xác minh (chưa tính)" value={vnd(ev.pending_amount)} />
            <Stat label="Quá hạn" value={`${ev.overdue_days} ngày`} />
          </div>
          <div className="mt-3 text-sm">Hạn hiệu lực: <b>{fmtDate(ev.effective_due_date)}</b></div>
          <div className="mt-2 flex flex-wrap gap-1">{ev.flags.map((f) => <Badge key={f} tone="blue">{FLAG_LABEL[f] ?? f}</Badge>)}</div>
          <div className="mt-3 rounded-md bg-slate-50 p-3 text-sm">
            <div>Khuyến nghị: <b>{ACTION_LABEL[ev.recommended]}</b>{ev.recommended_amount != null && ` - ${vnd(ev.recommended_amount)}`}</div>
            {ev.reasons.length > 0 && <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-600">{ev.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Thanh toán">
          {d.payments.length === 0 ? <Empty>Chưa có giao dịch.</Empty> : (
            <Table head={["Mã tham chiếu", "Số tiền", "Trạng thái", "Xác minh"]}>
              {d.payments.map((p) => (
                <tr key={p.id}>
                  <Td className="font-mono text-xs">{p.provider_ref}</Td><Td>{vnd(p.amount)}</Td>
                  <Td><Badge tone={statusTone(p.status)}>{PAYMENT_STATUS_LABEL[p.status] ?? p.status}</Badge></Td>
                  <Td>{p.verified_at ? fmtDate(p.verified_at) : "chưa"}</Td>
                </tr>
              ))}
            </Table>
          )}
          {d.adjustments.length > 0 && <div className="mt-2 text-sm text-slate-600">Điều chỉnh: {d.adjustments.map((a) => `${vnd(a.amount)} (${a.reason}${a.approved_by ? "" : ", chưa duyệt - không tính"})`).join("; ")}</div>}
          {d.payment_requests.length > 0 && (
            <div className="mt-3 space-y-1">
              <div className="text-xs font-semibold uppercase text-slate-500">Yêu cầu thanh toán</div>
              {d.payment_requests.map((r) => (
                <div key={r.id} className="text-sm"><span className="font-mono text-xs">{r.provider_ref}</span> {vnd(r.amount)} <Badge tone={statusTone(r.status)}>{REQUEST_STATUS_LABEL[r.status] ?? r.status}</Badge></div>
              ))}
            </div>
          )}
        </Card>
        <Card title="Thoả thuận và tranh chấp">
          {d.agreements.length === 0 && d.disputes.length === 0 && <Empty>Không có.</Empty>}
          <ul className="space-y-1 text-sm">
            {d.agreements.map((a) => (
              <li key={a.id}><b>{{ extension: "Gia hạn", installment: "Chia đợt", exception: "Ngoại lệ" }[a.type] ?? a.type}</b>{a.new_due_date && ` đến ${fmtDate(a.new_due_date)}`} <Badge tone={statusTone(a.status)}>{{ requested: "đang xin", approved: "đã duyệt", rejected: "từ chối" }[a.status] ?? a.status}</Badge> {a.note}</li>
            ))}
            {d.disputes.map((x) => (
              <li key={x.id}><b>Tranh chấp</b>: {x.reason} <Badge tone={x.status === "open" ? "amber" : "green"}>{x.status === "open" ? "đang mở" : "đã xử lý"}</Badge></li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ResponsesCard d={d} onDone={reload} />
        <EvidenceCard d={d} onDone={reload} />
      </div>

      <ProposalsCard d={d} onDone={reload} />

      <Card title="Dòng thời gian">
        {d.timeline.length === 0 ? <Empty>Chưa có sự kiện.</Empty> : (
          <ol className="space-y-1 text-sm">
            {d.timeline.map((t, i) => (
              <li key={i} className="flex gap-3"><span className="w-40 shrink-0 text-xs text-slate-400">{fmtDate(t.at)}</span><Badge>{t.kind}</Badge><span>{t.summary}</span></li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  )
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="flex justify-between gap-3"><dt className="text-slate-500">{k}</dt><dd className="text-right font-medium">{children}</dd></div>
}
function Stat({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return <div><div className="text-xs text-slate-500">{label}</div><div className={strong ? "text-xl font-bold text-indigo-700" : "text-base font-semibold"}>{value}</div></div>
}

function ResponsesCard({ d, onDone }: { d: CaseDetail; onDone: () => void }) {
  const [text, setText] = useState("")
  const [channel, setChannel] = useState("email")
  const [claims, setClaims] = useState(false)
  const act = useAction()
  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => api.post(`/cases/${d.case.id}/responses`, { text, channel, claims_paid: claims }))
    if (r) { setText(""); setClaims(false); onDone() }
  }
  return (
    <Card title="Phản hồi của khách hàng">
      <Alert tone="amber">Lời khách tự khai chỉ là thông tin tham khảo: không được tính là đã thu tiền cho tới khi có giao dịch thành công đã xác minh.</Alert>
      <ul className="mt-3 space-y-2 text-sm">
        {d.responses.length === 0 && <Empty>Chưa có phản hồi.</Empty>}
        {d.responses.map((r) => (
          <li key={r.id} className="rounded-md bg-slate-50 p-2">
            <div className="mb-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-500"><span>{fmtDate(r.received_at)}</span><Badge>{r.channel}</Badge>{r.claims_paid && <Badge tone="amber">Khách khai đã trả</Badge>}</div>
            {r.text}
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        <Field label="Nội dung phản hồi"><textarea className={inputCls} rows={2} required value={text} onChange={(e) => setText(e.target.value)} /></Field>
        <div className="flex flex-wrap items-center gap-3">
          <select className={`${inputCls} max-w-[140px]`} value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="email">Email</option><option value="phone">Điện thoại</option><option value="portal">Cổng khách hàng</option>
          </select>
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={claims} onChange={(e) => setClaims(e.target.checked)} /> Khách khai đã trả</label>
          <Button type="submit" disabled={act.busy || !text.trim()}>Thêm phản hồi</Button>
        </div>
        {act.error && <Alert>{act.error}</Alert>}
      </form>
    </Card>
  )
}

function EvidenceCard({ d, onDone }: { d: CaseDetail; onDone: () => void }) {
  const [refType, setRefType] = useState("note")
  const [refId, setRefId] = useState("")
  const [source, setSource] = useState("")
  const [note, setNote] = useState("")
  const act = useAction()
  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => api.post(`/cases/${d.case.id}/evidence`, { ref_type: refType, ref_id: refId || null, source: source || null, note: note || null }))
    if (r) { setRefId(""); setSource(""); setNote(""); onDone() }
  }
  return (
    <Card title="Chứng cứ">
      <ul className="space-y-1 text-sm">
        {d.evidence.length === 0 && <Empty>Chưa có chứng cứ.</Empty>}
        {d.evidence.map((e) => (
          <li key={e.id} className="rounded-md bg-slate-50 p-2"><Badge>{e.ref_type}</Badge> {e.ref_id && <span className="font-mono text-xs">{e.ref_id}</span>} {e.source && <span className="text-slate-500">({e.source})</span>} {e.note}</li>
        ))}
      </ul>
      <form onSubmit={submit} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        <div className="grid gap-2 sm:grid-cols-3">
          <Field label="Loại"><select className={inputCls} value={refType} onChange={(e) => setRefType(e.target.value)}>
            <option value="note">Ghi chú</option><option value="payment">Giao dịch</option><option value="contract">Hợp đồng</option><option value="document">Tài liệu</option>
          </select></Field>
          <Field label="Mã tham chiếu"><input className={inputCls} value={refId} onChange={(e) => setRefId(e.target.value)} /></Field>
          <Field label="Nguồn"><input className={inputCls} value={source} onChange={(e) => setSource(e.target.value)} /></Field>
        </div>
        <Field label="Ghi chú"><input className={inputCls} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        <Button type="submit" disabled={act.busy || (!note.trim() && !refId.trim())}>Thêm chứng cứ</Button>
        {act.error && <Alert>{act.error}</Alert>}
      </form>
    </Card>
  )
}

function ProposalsCard({ d, onDone }: { d: CaseDetail; onDone: () => void }) {
  const [type, setType] = useState<ActionType>(d.evaluation.recommended)
  const [amount, setAmount] = useState(d.evaluation.recommended_amount != null ? String(d.evaluation.recommended_amount) : "")
  const [reason, setReason] = useState("")
  const act = useAction()
  const sub = useAction()
  async function create(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => api.post("/proposals", { case_id: d.case.id, type, amount: amount ? Number(amount) : null, reason, evidence_refs: [] }))
    if (r) { setReason(""); onDone() }
  }
  async function submit(id: string) {
    const r = await sub.run(() => api.post(`/proposals/${id}/submit`))
    if (r) onDone()
  }
  return (
    <Card title="Đề xuất">
      {d.proposals.length === 0 ? <Empty>Chưa có đề xuất.</Empty> : (
        <div className="space-y-2">
          {d.proposals.map((p) => (
            <ProposalCard key={p.id} p={p}>
              {p.status === "DRAFT" && (
                <Button variant="secondary" disabled={sub.busy || p.rule_result?.status === "BLOCK"} onClick={() => submit(p.id)}>Gửi duyệt</Button>
              )}
            </ProposalCard>
          ))}
        </div>
      )}
      {sub.error && <div className="mt-2"><Alert>{sub.error}</Alert></div>}
      <div className="mt-1 text-xs text-slate-500">Kết quả Rule Engine được tính lại lúc gửi duyệt, duyệt và phát hành. Đề xuất bị chặn không gửi duyệt được.</div>
      <form onSubmit={create} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        <div className="text-xs font-semibold uppercase text-slate-500">Tạo đề xuất thủ công</div>
        <div className="grid gap-2 sm:grid-cols-3">
          <Field label="Loại hành động"><select className={inputCls} value={type} onChange={(e) => setType(e.target.value as ActionType)}>
            {(Object.keys(ACTION_LABEL) as ActionType[]).map((a) => <option key={a} value={a}>{ACTION_LABEL[a]}</option>)}
          </select></Field>
          <Field label="Số tiền (nếu thu nợ)"><input className={inputCls} type="number" min={0} value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Lý do"><input className={inputCls} required value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        </div>
        <Button type="submit" disabled={act.busy || !reason.trim()}>Tạo bản nháp</Button>
        {act.error && <Alert>{act.error}</Alert>}
      </form>
    </Card>
  )
}
