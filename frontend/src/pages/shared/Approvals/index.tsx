import { useState } from "react"
import { Link } from "react-router-dom"
import { api } from "@/api/client"
import type { CaseSummary, Proposal } from "@/api/types"
import { useAuth } from "@/auth/AuthContext"
import { Alert, Button, Card, Empty, Pager, inputCls, useAction, useLoad, usePaged, SkeletonList } from "@/components/ui"
import { ProposalCard } from "@/components/domain"
import { vnd } from "@/components/format"

function Decision({ p, onDone }: { p: Proposal; onDone: (msg: string) => void }) {
  const [note, setNote] = useState("")
  const act = useAction()
  async function decide(kind: "approve" | "reject") {
    const r = await act.run(() => api.post<Proposal>(`/proposals/${p.id}/${kind}`, { note: note || null }))
    if (r) onDone(kind === "approve" ? "Đã duyệt đề xuất." : "Đã từ chối đề xuất.")
  }
  return (
    <div className="space-y-2 border-t border-slate-100 pt-2">
      <input className={inputCls} placeholder="Ghi chú (tuỳ chọn)" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex gap-2">
        <Button disabled={act.busy} onClick={() => decide("approve")}>Duyệt</Button>
        <Button variant="danger" disabled={act.busy} onClick={() => decide("reject")}>Từ chối</Button>
      </div>
      {/* Lỗi 403 (vượt hạn mức) / 409 (dữ liệu đã đổi) do backend trả, hiện nguyên văn. */}
      {act.error && <Alert>Không thực hiện được: {act.error}</Alert>}
    </div>
  )
}

export default function Approvals() {
  const { user } = useAuth()
  const [flash, setFlash] = useState<string | null>(null)
  const pending = useLoad(() => api.get<Proposal[]>("/proposals?status=PENDING_APPROVAL"), [])
  const cases = useLoad(() => api.get<CaseSummary[]>("/cases"), [])
  const code = (id: string) => cases.data?.find((c) => c.id === id)?.code
  const pg = usePaged(pending.data ?? [], 5)

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
      <h1 className="text-xl font-bold">Phê duyệt</h1>
      <Alert dismissKey="approvals-limit" tone="blue">
        Hạn mức duyệt của bạn: <b>{vnd(user?.approval_limit)}</b>{user?.role === "manager" ? " (Kế toán trưởng: duyệt được cả đề xuất chuyển cấp)" : ""}. Không vai trò nào duyệt vượt hạn mức. Hệ thống kiểm tra lại Rule Engine trên dữ liệu mới nhất ngay lúc duyệt; vượt hạn mức hoặc dữ liệu đã đổi sẽ bị từ chối.
      </Alert>
      </div>
      {flash && <Alert tone="green">{flash}</Alert>}
      {pending.loading && <SkeletonList n={3} />}
      {pending.error && <Alert>{pending.error}</Alert>}
      {pending.data && (
        <Card title={`Hàng đợi chờ duyệt (${pending.data.length})`}>
          {pending.data.length === 0 ? <Empty>Không có đề xuất nào đang chờ duyệt.</Empty> : (
            <div className="space-y-3">
              {pg.items.map((p) => (
                <ProposalCard key={p.id} p={p} caseCode={code(p.case_id)}>
                  <Link to={`/cases/${p.case_id}`} className="text-sm text-indigo-700 hover:underline">Xem hồ sơ</Link>
                  <Decision p={p} onDone={(m) => { setFlash(m); pending.reload() }} />
                </ProposalCard>
              ))}
              <Pager {...pg} unit="đề xuất" />
            </div>
          )}
        </Card>
      )}
      <p className="text-sm text-slate-500">Sau khi duyệt đề xuất thu nợ, vào <Link className="text-indigo-700 hover:underline" to="/payments">Thanh toán</Link> để phát hành yêu cầu thanh toán.</p>
    </div>
  )
}
