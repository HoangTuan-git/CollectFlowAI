import { useEffect, useState, type FormEvent } from "react"
import { Link, useParams } from "react-router-dom"
import { api, fetchReceiptImage, receiptsApi } from "@/api/client"
import type { ActionType, CaseDetail, CustomerResponse, DocumentDetail, DocumentOut, GraphOut, Intent, ReceiptCheck, ReceiptVerdict } from "@/api/types"
import { useAuth } from "@/auth/AuthContext"
import { useCanWrite } from "@/auth/roles"
import { DocKindBadge, GraphView } from "@/components/graph"
import { Alert, Badge, Button, Card, Empty, Field, Table, Td, inputCls, statusTone, useAction, useLoad, SkeletonDetail, Skeleton } from "@/components/ui"
import { ProposalCard } from "@/components/domain"
import { LettersPanel } from "@/pages/shared/AgentWorkspace/letters"
import { ACTION_LABEL, CASE_STATUS_LABEL, DOC_KIND_LABEL, FLAG_LABEL, INTENT_LABEL, INTENT_SOURCE_LABEL, PAYMENT_STATUS_LABEL, REQUEST_STATUS_LABEL, fmtDate, vnd, tenHienThi } from "@/components/format"

export default function CaseDetailPage() {
  const { id = "" } = useParams()
  const canWrite = useCanWrite()
  const { data: d, error, loading, reload } = useLoad(() => api.get<CaseDetail>(`/cases/${id}`), [id])

  if (loading && !d) return <SkeletonDetail />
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
        {canWrite
          ? <Link to={`/agent?case=${d.case.id}`} className="ml-auto rounded-lg bg-accent px-3.5 py-2 text-sm font-semibold text-on-accent hover:opacity-90">Điều tra bằng AI Agent</Link>
          : <span className="ml-auto"><Badge tone="gray">Chỉ xem (quản trị hệ thống)</Badge></span>}
      </div>
      {error && <Alert>{error}</Alert>}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Khách hàng và hoá đơn" className="lg:col-span-1">
          <dl className="space-y-1 text-sm">
            <Row k="Khách hàng">{tenHienThi(d.customer.name)} ({d.customer.code})</Row>
            <Row k="Hợp đồng">{d.contract.code}</Row>
            <Row k="Hoá đơn">{d.invoice.invoice_no}</Row>
            <Row k="Giá trị hoá đơn">{vnd(d.invoice.amount)}</Row>
            <Row k="Hạn gốc">{fmtDate(d.invoice.due_date)}</Row>
            <Row k="Phụ trách">{tenHienThi(d.owner.full_name)}</Row>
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

      <ReceiptsCard caseId={d.case.id} onDone={reload} />

      <ProposalsCard d={d} onDone={reload} />

      <Card title="Thư giải trình gửi khách">
        <LettersPanel caseRef={d.case.id} />
      </Card>

      <DocumentsCard caseId={d.case.id} />
      <CaseGraphCard caseId={d.case.id} />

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
  const canWrite = useCanWrite()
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
      <Alert dismissKey="case-claims" tone="amber">Lời khách tự khai chỉ là thông tin tham khảo: không được tính là đã thu tiền cho tới khi có giao dịch thành công đã xác minh.</Alert>
      <ul className="mt-3 space-y-2 text-sm">
        {d.responses.length === 0 && <Empty>Chưa có phản hồi.</Empty>}
        {d.responses.map((r) => (
          <li key={r.id} className="rounded-md bg-slate-50 p-2">
            <div className="mb-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-500"><span>{fmtDate(r.received_at)}</span><Badge>{r.channel}</Badge>{r.claims_paid && <Badge tone="amber">Khách khai đã trả</Badge>}</div>
            {r.text}
            <IntentsEditor caseId={d.case.id} r={r} onDone={onDone} />
          </li>
        ))}
      </ul>
      {canWrite && <form onSubmit={submit} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        <Field label="Nội dung phản hồi"><textarea className={inputCls} rows={2} required value={text} onChange={(e) => setText(e.target.value)} /></Field>
        <div className="flex flex-wrap items-center gap-3">
          <select className={`${inputCls} max-w-[140px]`} value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="email">Email</option><option value="phone">Điện thoại</option><option value="portal">Cổng khách hàng</option>
          </select>
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={claims} onChange={(e) => setClaims(e.target.checked)} /> Khách khai đã trả</label>
          <Button type="submit" disabled={act.busy || !text.trim()}>Thêm phản hồi</Button>
        </div>
        {act.error && <Alert>{act.error}</Alert>}
      </form>}
    </Card>
  )
}

function EvidenceCard({ d, onDone }: { d: CaseDetail; onDone: () => void }) {
  const canWrite = useCanWrite()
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
      {canWrite && <form onSubmit={submit} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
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
      </form>}
    </Card>
  )
}

function ProposalsCard({ d, onDone }: { d: CaseDetail; onDone: () => void }) {
  const canWrite = useCanWrite()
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
              {canWrite && p.status === "DRAFT" && (
                <Button variant="secondary" disabled={sub.busy || p.rule_result?.status === "BLOCK"} onClick={() => submit(p.id)}>Gửi duyệt</Button>
              )}
            </ProposalCard>
          ))}
        </div>
      )}
      {sub.error && <div className="mt-2"><Alert>{sub.error}</Alert></div>}
      <div className="mt-1 text-xs text-slate-500">Kết quả Rule Engine được tính lại lúc gửi duyệt, duyệt và phát hành. Đề xuất bị chặn không gửi duyệt được.</div>
      {canWrite && <form onSubmit={create} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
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
      </form>}
    </Card>
  )
}


const INTENTS: Intent[] = ["claims_paid", "disputes_service", "disputes_amount", "requests_extension", "requests_installment", "promises_to_pay"]

// D14: ý định khách (lời khách, không phải sự thật). Nhân viên sửa được; ý định do nhân viên đặt thì Agent không ghi đè.
function IntentsEditor({ caseId, r, onDone }: { caseId: string; r: CustomerResponse; onDone: () => void }) {
  const canWrite = useCanWrite()
  const [editing, setEditing] = useState(false)
  const [sel, setSel] = useState<Intent[]>(r.intents ?? [])
  const act = useAction()
  async function save() {
    const ok = await act.run(() => api.put(`/cases/${caseId}/responses/${r.id}/intents`, { intents: sel }))
    if (ok) { setEditing(false); onDone() }
  }
  return (
    <div className="mt-1.5 space-y-1">
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="text-slate-500">Ý định:</span>
        {r.intents == null ? <span className="text-slate-400">chưa phân tích</span>
          : r.intents.length === 0 ? <span className="text-slate-500">không có</span>
          : r.intents.map((i) => <Badge key={i} tone="violet">{INTENT_LABEL[i] ?? i}</Badge>)}
        {r.intent_source && <span className="text-slate-400">({INTENT_SOURCE_LABEL[r.intent_source] ?? r.intent_source})</span>}
        {canWrite && <button type="button" className="ml-1 text-indigo-700 hover:underline" onClick={() => { setSel(r.intents ?? []); setEditing(!editing) }}>{editing ? "Huỷ" : "Sửa"}</button>}
      </div>
      {r.intent_quotes?.length ? (
        <ul className="pl-4 text-xs text-slate-500">{r.intent_quotes.map((q, i) => <li key={i}>&ldquo;{q.quote}&rdquo; → {INTENT_LABEL[q.intent] ?? q.intent}</li>)}</ul>
      ) : null}
      {editing && (
        <div className="flex flex-wrap items-center gap-2 rounded border border-slate-200 bg-surface p-2 text-xs">
          {INTENTS.map((i) => (
            <label key={i} className="flex items-center gap-1">
              <input type="checkbox" checked={sel.includes(i)} onChange={(e) => setSel(e.target.checked ? [...sel, i] : sel.filter((x) => x !== i))} />
              {INTENT_LABEL[i]}
            </label>
          ))}
          <Button type="button" onClick={save} disabled={act.busy}>Lưu</Button>
          {act.error && <span className="text-rose-700">{act.error}</span>}
        </div>
      )}
    </div>
  )
}

const STAFF_DOC_KINDS = ["email", "receipt", "minutes", "other"]

function DocumentsCard({ caseId }: { caseId: string }) {
  const canWrite = useCanWrite()
  const { session } = useAuth()
  const isAdmin = session?.user.role === "manager"   // K15: tải hợp đồng/phụ lục vào hồ sơ = Kế toán trưởng
  const docs = useLoad(() => api.get<DocumentOut[]>(`/documents?case=${caseId}`), [caseId])
  const [open, setOpen] = useState<DocumentDetail | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [kind, setKind] = useState("email")
  const [title, setTitle] = useState("")
  const act = useAction()
  async function upload(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    const f = new FormData()
    f.append("file", file); f.append("kind", kind); f.append("title", title || file.name); f.append("case", caseId)
    const r = await act.run(() => api.upload<DocumentOut>("/documents", f))
    if (r) { setFile(null); setTitle(""); docs.reload() }
  }
  async function show(id: string) {
    const r = await act.run(() => api.get<DocumentDetail>(`/documents/${id}`))
    if (r) setOpen(r)
  }
  return (
    <Card title="Tài liệu của hồ sơ (hợp đồng, phụ lục, biên bản, email, chứng từ)">
      <Alert dismissKey="case-docs-untrusted" tone="amber">Nội dung tài liệu là dữ liệu không đáng tin: AI Agent chỉ dùng làm căn cứ để đề xuất xác minh, không dùng để ghi nhận đã thu tiền.</Alert>
      {docs.error && <div className="mt-2"><Alert>{docs.error}</Alert></div>}
      <ul className="mt-3 space-y-1 text-sm">
        {docs.data?.length === 0 && <Empty>Chưa có tài liệu.</Empty>}
        {docs.data?.map((doc) => (
          <li key={doc.id} className="flex flex-wrap items-center gap-2 rounded-md bg-slate-50 p-2">
            <span className="font-mono text-xs font-semibold">{doc.code}</span>
            <DocKindBadge kind={doc.kind} />
            <span>{doc.title}</span>
            <Badge tone={statusTone(doc.status)}>{doc.status}</Badge>
            <button type="button" className="ml-auto text-xs text-indigo-700 hover:underline" onClick={() => show(doc.id)}>Xem các đoạn</button>
          </li>
        ))}
      </ul>
      {open && (
        <div className="mt-3 rounded-md border border-slate-200 p-3">
          <div className="mb-2 flex items-center gap-2 text-sm"><b>{open.code}</b> {open.title} <span className="text-xs text-slate-500">({open.pages} trang, {open.chunks.length} đoạn)</span>
            <button type="button" className="ml-auto text-xs text-slate-500 hover:underline" onClick={() => setOpen(null)}>Đóng</button></div>
          <ol className="space-y-1 text-xs">
            {open.chunks.map((c) => (
              <li key={c.id} className="rounded bg-slate-50 p-2">
                <span className="font-mono font-semibold">{c.section || "(mở đầu)"}{c.page ? ` · tr. ${c.page}` : ""}</span>{" "}
                {!c.active && <Badge tone="red">đã tắt</Badge>} {c.embedded ? <Badge tone="green">đã lập chỉ mục</Badge> : <Badge>chưa embed</Badge>}
                <div className="mt-0.5 whitespace-pre-wrap text-slate-700">{c.text}</div>
              </li>
            ))}
          </ol>
        </div>
      )}
      {canWrite && <form onSubmit={upload} className="mt-3 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3 text-sm">
        <Field label="Tệp (TXT, MD, PDF, DOCX tối đa 5 MB)"><input type="file" accept=".txt,.md,.pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
        <Field label="Loại">
          <select className={`${inputCls} max-w-[150px]`} value={kind} onChange={(e) => setKind(e.target.value)}>
            {(isAdmin ? Object.keys(DOC_KIND_LABEL) : STAFF_DOC_KINDS).map((k) => <option key={k} value={k}>{DOC_KIND_LABEL[k]}</option>)}
          </select>
        </Field>
        <Field label="Tiêu đề"><input className={inputCls} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ví dụ: Email khách báo chuyển khoản" /></Field>
        <Button type="submit" disabled={!file || act.busy}>Tải lên</Button>
        {act.error && <div className="w-full"><Alert>{act.error}</Alert></div>}
      </form>}
    </Card>
  )
}

function CaseGraphCard({ caseId }: { caseId: string }) {
  const [show, setShow] = useState(false)
  const g = useLoad(() => (show ? api.get<GraphOut>(`/cases/${caseId}/graph?depth=3`) : Promise.resolve(null)), [caseId, show])
  return (
    <Card title="Knowledge Graph của hồ sơ" actions={<Button variant="secondary" onClick={() => setShow(!show)}>{show ? "Ẩn" : "Xem đồ thị"}</Button>}>
      {!show ? <p className="text-sm text-slate-500">Quan hệ khách hàng – hợp đồng – hóa đơn – giao dịch – tài liệu – chính sách, mỗi cạnh có nguồn phát sinh.</p>
        : g.loading ? <Skeleton className="h-72 w-full rounded-xl" /> : g.error ? <Alert>{g.error}</Alert> : g.data ? <GraphView g={g.data} /> : null}
    </Card>
  )
}

// ---- K3: biên lai khách gửi. Mô hình chỉ ĐỌC ảnh; kết luận đối chiếu do code (case-service) — không đổi số dư.
const VERDICT: Record<ReceiptVerdict, { label: string; tone: "green" | "red" | "amber" | "gray" }> = {
  KHOP: { label: "KHỚP", tone: "green" },
  KHONG_KHOP_NGHI_GIA: { label: "NGHI GIẢ / KHÔNG KHỚP", tone: "red" },
  CHO_XAC_MINH: { label: "CHỜ XÁC MINH", tone: "amber" },
  CHUA_TRICH_DUOC: { label: "CHƯA TRÍCH ĐƯỢC", tone: "gray" },
}

function ReceiptsCard({ caseId, onDone }: { caseId: string; onDone: () => void }) {
  const canWrite = useCanWrite()
  const list = useLoad(() => receiptsApi.list(caseId), [caseId])
  const [file, setFile] = useState<File | null>(null)
  const act = useAction()
  async function upload(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    const r = await act.run(() => receiptsApi.upload(caseId, file))
    if (r) { setFile(null); (e.target as HTMLFormElement).reset(); list.reload(); onDone() }
  }
  return (
    <Card title="Biên lai khách gửi">
      <Alert tone="amber">Biên lai là chứng cứ do khách tự cung cấp: kết quả đối chiếu KHÔNG đổi số dư và không ghi nhận đã thu tiền. Chỉ giao dịch thành công đã xác minh trong sổ mới được tính.</Alert>
      {list.error && <div className="mt-2"><Alert>{list.error}</Alert></div>}
      <div className="mt-3 space-y-3">
        {list.loading && !list.data && <Skeleton className="h-16 w-full rounded-xl" />}
        {list.data?.length === 0 && <Empty>Chưa có biên lai.</Empty>}
        {list.data?.map((r) => <ReceiptItem key={r.id} caseId={caseId} r={r} onDone={() => { list.reload(); onDone() }} />)}
      </div>
      {canWrite && <form onSubmit={upload} className="mt-3 flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3 text-sm">
        <Field label="Ảnh biên lai (JPEG, PNG, WebP tối đa 4 MB)"><input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
        <Button type="submit" disabled={!file || act.busy}>{act.busy ? "Đang đọc ảnh và đối chiếu..." : "Tải lên và kiểm tra"}</Button>
        {act.error && <div className="w-full"><Alert>{act.error}</Alert></div>}
      </form>}
    </Card>
  )
}

function ReceiptItem({ caseId, r, onDone }: { caseId: string; r: ReceiptCheck; onDone: () => void }) {
  const canWrite = useCanWrite()
  const v = VERDICT[r.verdict] ?? VERDICT.CHUA_TRICH_DUOC
  const x = r.extracted
  const [img, setImg] = useState<string | null>(null)
  const [manual, setManual] = useState(r.verdict === "CHUA_TRICH_DUOC" && canWrite)
  const [amount, setAmount] = useState(x?.amount != null ? String(x.amount) : "")
  const [ref, setRef] = useState(x?.txn_ref ?? "")
  const [paidAt, setPaidAt] = useState(x?.paid_at_text ?? "")
  const act = useAction()
  useEffect(() => () => { if (img) URL.revokeObjectURL(img) }, [img])
  async function toggleImage() {
    if (img) { setImg(null); return }
    const u = await act.run(() => fetchReceiptImage(caseId, r.id))
    if (u) setImg(u)
  }
  async function saveManual(e: FormEvent) {
    e.preventDefault()
    const ok = await act.run(() => receiptsApi.manual(caseId, r.id, { amount: Number(amount), txn_ref: ref.trim() || null, paid_at: paidAt.trim() || null }))
    if (ok) { setManual(false); onDone() }
  }
  async function recheck() {
    const ok = await act.run(() => receiptsApi.recheck(caseId, r.id))
    if (ok) onDone()
  }
  const mp = r.matched_payment
  return (
    <div className="rounded-md border border-slate-200 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={v.tone}>{v.label}</Badge>
        <span className="font-medium">{r.filename}</span>
        <span className="text-xs text-slate-500">{fmtDate(r.created_at)} · {(r.size / 1024).toFixed(0)} KB · {r.source === "manual" ? "nhập tay" : r.source === "llm" ? "mô hình đọc ảnh" : "chưa có dữ liệu"}</span>
        <span className="ml-auto flex gap-3 text-xs">
          <button type="button" className="text-indigo-700 hover:underline" onClick={toggleImage}>{img ? "Ẩn ảnh" : "Xem ảnh"}</button>
          {canWrite && x && <button type="button" className="text-indigo-700 hover:underline" onClick={recheck} disabled={act.busy}>Đối chiếu lại</button>}
          {canWrite && <button type="button" className="text-indigo-700 hover:underline" onClick={() => setManual(!manual)}>{manual ? "Huỷ nhập tay" : "Nhập tay"}</button>}
        </span>
      </div>
      {r.reasons && r.reasons.length > 0 && <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-700">{r.reasons.map((s, i) => <li key={i}>{s}</li>)}</ul>}
      {x && (
        <dl className="mt-2 grid gap-x-4 gap-y-0.5 text-xs sm:grid-cols-2">
          <Row k="Số tiền">{x.amount != null ? vnd(x.amount) : "không đọc được"}</Row>
          <Row k="Bằng chữ">{x.amount_in_words ?? "-"}</Row>
          <Row k="Mã giao dịch"><span className="font-mono">{x.txn_ref ?? "-"}</span></Row>
          <Row k="Thời gian">{x.paid_at_text ?? "-"}</Row>
          <Row k="Ngân hàng / ví">{x.provider ?? "-"}</Row>
          <Row k="Người nhận">{[x.receiver_name, x.receiver_account].filter(Boolean).join(" · ") || "-"}</Row>
        </dl>
      )}
      {x?.anomalies && x.anomalies.length > 0 && (
        <div className="mt-2 text-xs text-rose-700">Dấu hiệu bất thường (mô hình báo): {x.anomalies.join("; ")}</div>
      )}
      {mp && (
        <div className="mt-2 rounded bg-slate-50 p-2 text-xs">
          Giao dịch đối chiếu trong sổ: <span className="font-mono">{mp.provider_ref}</span> {vnd(mp.amount)} <Badge tone={statusTone(mp.status)}>{PAYMENT_STATUS_LABEL[mp.status] ?? mp.status}</Badge> {mp.verified_at ? `xác minh ${fmtDate(mp.verified_at)}` : "chưa xác minh"}
        </div>
      )}
      {img && <img src={img} alt={`Biên lai ${r.filename}`} className="mt-2 max-h-96 rounded border border-slate-200" />}
      {canWrite && manual && (
        <form onSubmit={saveManual} className="mt-2 grid gap-2 border-t border-slate-100 pt-2 sm:grid-cols-4">
          <Field label="Số tiền (VND)"><input className={inputCls} type="number" min={1} required value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Mã giao dịch"><input className={inputCls} value={ref} onChange={(e) => setRef(e.target.value)} /></Field>
          <Field label="Thời gian (dd/mm/yyyy HH:MM)"><input className={inputCls} value={paidAt} onChange={(e) => setPaidAt(e.target.value)} placeholder="05/11/2026 17:00" /></Field>
          <div className="flex items-end"><Button type="submit" disabled={act.busy || !amount}>Lưu và đối chiếu</Button></div>
        </form>
      )}
      {act.error && <div className="mt-2"><Alert>{act.error}</Alert></div>}
    </div>
  )
}
