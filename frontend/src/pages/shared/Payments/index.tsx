import { useState } from "react"
import { api } from "@/api/client"
import type { CallbackOut, CaseSummary, PaymentRequest, Proposal } from "@/api/types"
import { Alert, Badge, Button, Card, Empty, Table, Td, statusTone, useAction, useLoad, SkeletonTable } from "@/components/ui"
import { REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

function Issue({ p, code, onDone }: { p: Proposal; code?: string; onDone: (m: string) => void }) {
  const act = useAction()
  async function go() {
    const r = await act.run(() => api.post<PaymentRequest>("/payment-requests", { proposal_id: p.id }))
    if (r) onDone(`Đã phát hành payment request ${r.provider_ref}. Lưu ý: CHƯA thu được tiền cho tới khi callback SUCCESS.`)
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

function RequestRow({ r, code, onDone }: { r: PaymentRequest; code?: string; onDone: (m: string, tone: "green" | "amber") => void }) {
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
  const reqs = useLoad(() => api.get<PaymentRequest[]>("/payment-requests"), [])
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
          <Table head={["Hồ sơ", "Mã tham chiếu", "Số tiền", "Trạng thái", "Tạo lúc", "Giả lập callback"]}>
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
