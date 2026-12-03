import { useState } from "react"
import { QRCodeSVG } from "qrcode.react"
import { api, fillVerifyCode, latestApprovedLetter } from "@/api/client"
import type { CallbackOut, CaseSummary, PaymentRequestWithVerify, Proposal } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Table, Td, statusTone, useAction, useLoad, SkeletonTable } from "@/components/ui"
import { REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

function Issue({ p, code, onDone }: { p: Proposal; code?: string; onDone: (m: string, issued: PaymentRequestWithVerify) => void }) {
  const act = useAction()
  async function go() {
    const r = await act.run(() => api.post<PaymentRequestWithVerify>("/payment-requests", { proposal_id: p.id }))
    if (r) onDone(`Đã phát hành payment request ${r.provider_ref}. Lưu ý: CHƯA thu được tiền cho tới khi callback SUCCESS.`, r)
  }
  return (
    <tr>
      <Td className="font-mono font-semibold">{code ?? p.case_id.slice(0, 8)}</Td>
      <Td>{vnd(p.amount)}</Td>
      <Td className="max-w-md text-slate-600">{p.reason}</Td>
      <Td>
        <Button disabled={act.busy} onClick={go}>Tạo payment request</Button>
        {act.error && <div className="mt-1 max-w-xs"><Alert>{act.error}</Alert></div>}
      </Td>
    </tr>
  )
}

/** Mã xác minh vừa phát hành — CHỈ HIỆN MỘT LẦN (đặc tả P1: DB chỉ lưu hash, không lấy lại được). Nhân viên chép mã / đường
 *  dẫn / QR để đưa vào thư giải trình gửi khách. Đóng khung này là mất mã. */
function OneTimeCode({ r, caseCode, caseId, onClose }: { r: PaymentRequestWithVerify; caseCode?: string; caseId?: string; onClose: () => void }) {
  const [copied, setCopied] = useState<string | null>(null)
  const [letterMsg, setLetterMsg] = useState<string | null>(null)
  if (!r.verify_code || !r.verify_url) return null
  const url = r.verify_url
  async function copy(what: string, text: string) {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(what)
      setTimeout(() => setCopied(null), 1500)
    } catch {
      window.prompt("Sao chép:", text)
    }
  }
  // K12/P4: thư ĐÃ DUYỆT mới nhất của hồ sơ + mã đang có trong bộ nhớ trang (máy chủ chỉ giữ hash, thư lưu không có mã rõ)
  async function copyLetter() {
    setLetterMsg(null)
    if (!caseId) { setLetterMsg("Không xác định được hồ sơ của yêu cầu này."); return }
    try {
      const x = await latestApprovedLetter(caseId)
      if (!x) { setLetterMsg("Hồ sơ chưa có thư giải trình ĐÃ DUYỆT. Duyệt thư ở trang hồ sơ rồi bấm lại (đừng đóng khung này)."); return }
      await copy("letter", `${x.title}

${fillVerifyCode(x.content, r.verify_code!)}

Kiểm tra yêu cầu thanh toán: ${url}`)
    } catch (e) {
      setLetterMsg(e instanceof Error ? e.message : String(e))
    }
  }
  return (
    <section className="rounded-2xl border-2 border-amber-300 bg-amber-50 p-4 text-amber-950" aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold">Mã xác minh cho khách {caseCode ? `(${caseCode})` : ""} <span className="whitespace-nowrap">— CHỈ HIỆN MỘT LẦN</span></h2>
          <p className="mt-0.5 text-xs">Hệ thống chỉ lưu dạng băm, không xem lại được. Hãy chép vào thư giải trình gửi khách trước khi đóng.</p>
        </div>
        <Button variant="secondary" onClick={onClose}>Tôi đã chép, đóng</Button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <div className="rounded-lg border border-amber-200 bg-white p-2"><QRCodeSVG value={url} size={120} marginSize={1} title="QR xác minh yêu cầu thanh toán" /></div>
        <div className="space-y-2">
          <div className="font-mono text-2xl font-bold tracking-wider">{r.verify_code}</div>
          <div className="flex flex-wrap gap-1">
            <Button variant="secondary" onClick={() => copy("code", r.verify_code!)}>{copied === "code" ? "Đã chép mã" : "Chép mã"}</Button>
            <Button variant="secondary" onClick={() => copy("url", url)}>{copied === "url" ? "Đã chép link" : "Chép đường dẫn"}</Button>
            <Button variant="secondary" onClick={copyLetter} title="Thư giải trình ĐÃ DUYỆT mới nhất của hồ sơ, mã xác minh ghép ngay trên trình duyệt">{copied === "letter" ? "Đã chép thư" : "Chép thư kèm mã"}</Button>
          </div>
          {letterMsg && <div className="max-w-md text-xs">{letterMsg}</div>}
          {r.due_at && <div className="text-xs">Hạn thanh toán: {fmtDate(r.due_at)}</div>}
        </div>
      </div>
    </section>
  )
}

function RequestRow({ r, code, onDone }: { r: PaymentRequestWithVerify; code?: string; onDone: (m: string, tone: "green" | "amber") => void }) {
  const act = useAction()
  const open = r.status === "ISSUED" || r.status === "PENDING"
  async function cb(result: "SUCCESS" | "FAILED" | "PENDING") {
    const o = await act.run(() => api.post<CallbackOut>("/payments/mock/callback", { provider_ref: r.provider_ref, result }))
    if (o) {
      const base = `Callback ${result} cho ${r.provider_ref}: payment request ${o.request_status}, số dư còn ${vnd(o.balance)}${o.case_status ? `, hồ sơ ${o.case_status}` : ""}.`
      onDone(o.idempotent ? `${base} (callback lặp: không cộng tiền lần hai)` : base, result === "SUCCESS" ? "green" : "amber")
    }
  }
  return (
    <tr>
      <Td className="font-mono font-semibold">{code ?? "-"}</Td>
      <Td className="font-mono text-xs">{r.provider_ref}</Td>
      <Td>{r.verify_hint ? <span className="font-mono text-sm" title="2 ký tự cuối của mã — để đối chiếu khi khách gọi; mã đầy đủ chỉ hiện lúc phát hành">…{r.verify_hint}</span> : "-"}</Td>
      <Td>{vnd(r.amount)}</Td>
      <Td><Badge tone={statusTone(r.status)}>{REQUEST_STATUS_LABEL[r.status] ?? r.status}</Badge></Td>
      <Td className="text-xs text-slate-500">{fmtDate(r.created_at)}</Td>
      <Td>
        <div className="flex flex-wrap gap-1">
          <Button variant="secondary" disabled={act.busy || !open} onClick={() => cb("SUCCESS")}>Giả lập SUCCESS</Button>
          <Button variant="secondary" disabled={act.busy || !open} onClick={() => cb("FAILED")}>Giả lập FAILED</Button>
          <Button variant="secondary" disabled={act.busy || !open} onClick={() => cb("PENDING")}>Giả lập PENDING</Button>
        </div>
        {act.error && <div className="mt-1 max-w-xs"><Alert>{act.error}</Alert></div>}
      </Td>
    </tr>
  )
}

export default function Payments() {
  const [flash, setFlash] = useState<{ msg: string; tone: "green" | "amber" } | null>(null)
  const [issued, setIssued] = useState<PaymentRequestWithVerify | null>(null)   // mã rõ: chỉ trong bộ nhớ trang này
  const [issuedCase, setIssuedCase] = useState<string | undefined>(undefined)
  const approved = useLoad(() => api.get<Proposal[]>("/proposals?status=APPROVED"), [])
  const reqs = useLoad(() => api.get<PaymentRequestWithVerify[]>("/payment-requests"), [])
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const code = (id: string) => cases.data?.find((c) => c.id === id)?.code
  const reload = () => { approved.reload(); reqs.reload(); cases.reload() }

  // Đề xuất thu nợ đã duyệt mà chưa có payment request nào.
  const issuedProposalIds = new Set(reqs.data?.map((r) => r.proposal_id))
  const ready = approved.data?.filter((p) => p.type === "collect_remaining" && !issuedProposalIds.has(p.id)) ?? []
  const caseOfProposal = (id: string) => approved.data?.find((p) => p.id === id)?.case_id

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Thanh toán thử (mô phỏng)</h1>
      <Alert dismissKey="payments-mock" tone="amber">
        Đây là môi trường giả lập. <b>Tạo payment request không có nghĩa là đã thu tiền.</b> Chỉ khi có callback SUCCESS (đã xác minh) thì khoản mới được ghi nhận và số dư mới giảm. PENDING và FAILED không bao giờ được tính là đã thu.
      </Alert>
      <Alert tone="blue">
        Gửi kèm <b>mã xác minh</b> (hoặc QR / đường dẫn) trong mọi thư đòi tiền: khách tự mở trang công khai <span className="font-mono">/verify</span> để kiểm tra yêu cầu là thật hay giả mạo, không cần đăng nhập. Mã chỉ hiện <b>một lần</b> lúc phát hành; danh sách chỉ giữ 2 ký tự cuối để đối chiếu khi khách gọi.
      </Alert>
      {flash && <Alert tone={flash.tone}>{flash.msg}</Alert>}
      {issued && <OneTimeCode r={issued} caseId={issuedCase} caseCode={issuedCase ? code(issuedCase) : undefined} onClose={() => setIssued(null)} />}
      {(approved.loading || reqs.loading) && !approved.data && <SkeletonTable rows={4} cols={5} />}
      {approved.error && <Alert>{approved.error}</Alert>}
      {reqs.error && <Alert>{reqs.error}</Alert>}

      <Card title="Đề xuất thu nợ đã duyệt, chờ phát hành payment request">
        {ready.length === 0 ? <Empty>Không có đề xuất đã duyệt nào cần phát hành.</Empty> : (
          <Table head={["Hồ sơ", "Số tiền", "Lý do", ""]}>
            {ready.map((p) => <Issue key={p.id} p={p} code={code(p.case_id)} onDone={(m, r) => { setFlash({ msg: m, tone: "amber" }); setIssued(r); setIssuedCase(p.case_id); reload() }} />)}
          </Table>
        )}
      </Card>

      <Card title="Payment request">
        {reqs.data && reqs.data.length === 0 ? <Empty>Chưa có payment request.</Empty> : (
          <Table head={["Hồ sơ", "Mã tham chiếu", "Mã xác minh (gợi ý)", "Số tiền", "Trạng thái", "Tạo lúc", "Giả lập callback"]}>
            {reqs.data?.map((r) => {
              const cid = caseOfProposal(r.proposal_id)
              return <RequestRow key={r.id} r={r} code={cid ? code(cid) : undefined} onDone={(m, tone) => { setFlash({ msg: m, tone }); reload() }} />
            })}
          </Table>
        )}
      </Card>
    </div>
  )
}
