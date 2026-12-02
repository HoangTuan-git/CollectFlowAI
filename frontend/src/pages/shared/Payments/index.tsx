import { useState } from "react"
import { QRCodeSVG } from "qrcode.react"
import { api } from "@/api/client"
import type { CallbackOut, CaseSummary, PaymentRequestWithVerify, Proposal } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Table, Td, statusTone, useAction, useLoad, SkeletonTable } from "@/components/ui"
import { REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

function Issue({ p, code, onDone }: { p: Proposal; code?: string; onDone: (m: string) => void }) {
  const act = useAction()
  async function go() {
    const r = await act.run(() => api.post<PaymentRequestWithVerify>("/payment-requests", { proposal_id: p.id }))
    if (r) onDone(`Đã phát hành payment request ${r.provider_ref}${r.verify_code ? ` (mã xác minh cho khách: ${r.verify_code})` : ""}. Lưu ý: CHƯA thu được tiền cho tới khi callback SUCCESS.`)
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

/** Mã xác minh cho khách: hiện mã + QR tới trang công khai /xac-minh/{mã} + nút sao chép đường dẫn. */
function VerifyCell({ r }: { r: PaymentRequestWithVerify }) {
  const [copied, setCopied] = useState(false)
  const [showQr, setShowQr] = useState(false)
  if (!r.verify_code || !r.verify_url) return <span className="text-xs text-slate-400">-</span>
  const url = r.verify_url
  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      window.prompt("Sao chép đường dẫn xác minh:", url)
    }
  }
  return (
    <div className="space-y-1">
      <div className="font-mono text-sm font-semibold tracking-wider">{r.verify_code}</div>
      <div className="flex flex-wrap gap-1">
        <Button variant="ghost" onClick={copy}>{copied ? "Đã chép" : "Chép link"}</Button>
        <Button variant="ghost" onClick={() => setShowQr((v) => !v)}>{showQr ? "Ẩn QR" : "QR"}</Button>
      </div>
      {showQr && (
        <div className="inline-block rounded border border-slate-200 bg-white p-2">
          <QRCodeSVG value={url} size={112} marginSize={1} title={`QR xác minh ${r.verify_code}`} />
          <a href={url} target="_blank" rel="noreferrer" className="mt-1 block max-w-[112px] truncate text-[10px] text-indigo-600 hover:underline">{url}</a>
        </div>
      )}
    </div>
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
      <Td><VerifyCell r={r} /></Td>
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
        Gửi kèm <b>mã xác minh</b> (hoặc QR / đường dẫn) trong mọi tin nhắn đòi tiền: khách mở trang công khai <span className="font-mono">/xac-minh</span> để tự kiểm tra yêu cầu là thật hay giả mạo, không cần đăng nhập.
      </Alert>
      {flash && <Alert tone={flash.tone}>{flash.msg}</Alert>}
      {(approved.loading || reqs.loading) && !approved.data && <SkeletonTable rows={4} cols={5} />}
      {approved.error && <Alert>{approved.error}</Alert>}
      {reqs.error && <Alert>{reqs.error}</Alert>}

      <Card title="Đề xuất thu nợ đã duyệt, chờ phát hành payment request">
        {ready.length === 0 ? <Empty>Không có đề xuất đã duyệt nào cần phát hành.</Empty> : (
          <Table head={["Hồ sơ", "Số tiền", "Lý do", ""]}>
            {ready.map((p) => <Issue key={p.id} p={p} code={code(p.case_id)} onDone={(m) => { setFlash({ msg: m, tone: "amber" }); reload() }} />)}
          </Table>
        )}
      </Card>

      <Card title="Payment request">
        {reqs.data && reqs.data.length === 0 ? <Empty>Chưa có payment request.</Empty> : (
          <Table head={["Hồ sơ", "Mã tham chiếu", "Mã xác minh (cho khách)", "Số tiền", "Trạng thái", "Tạo lúc", "Giả lập callback"]}>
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
