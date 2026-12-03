import { useEffect } from "react"
import { Link } from "react-router-dom"
import { batchesApi } from "@/api/client"
import { useAuth } from "@/auth/AuthContext"
import { Alert, Card, Empty, Spinner, Table, Td, useLoad } from "@/components/ui"
import { ModeBadge } from "@/components/domain"
import { ACTIVE, BatchBadge, Progress, STOP_REASON_LABEL, fmtUtc } from "./shared"

// K11 — danh sách lô điều tra hàng loạt (của tôi; quản trị thấy mọi lô). Tự làm mới khi còn lô đang chạy.
export default function AgentBatches() {
  const { user } = useAuth()
  const { data, error, loading, reload } = useLoad(() => batchesApi.list(), [])
  const running = (data ?? []).some((b) => ACTIVE.includes(b.status))
  useEffect(() => {
    if (!running) return
    const t = window.setInterval(reload, 4000)
    return () => window.clearInterval(t)
  }, [running, reload])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold">Điều tra hàng loạt</h1>
          <p className="text-sm text-slate-500">
            Lô chạy nền bằng đúng luồng điều tra từng hồ sơ: chỉ tạo và gửi đề xuất, không duyệt, không phát hành thanh toán.
            Tạo lô mới ở trang <Link className="text-indigo-700 hover:underline" to="/cases">Hồ sơ công nợ</Link>.
          </p>
        </div>
      </div>
      {error && <Alert>{error}</Alert>}
      {loading && !data && <Spinner />}
      {data && (
        <Card>
          {data.length === 0 ? (
            <Empty>Chưa có lô nào. Chọn nhiều hồ sơ ở trang Hồ sơ công nợ rồi bấm "Điều tra hàng loạt".</Empty>
          ) : (
            <Table head={["Tạo lúc", "Chế độ", "Trạng thái", "Tiến độ", "Kết quả", ...((user?.role === "admin" || user?.role === "manager") ? ["Người tạo"] : []), ""]}>
              {data.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50">
                  <Td className="whitespace-nowrap">{fmtUtc(b.created_at)}</Td>
                  <Td><ModeBadge mode={b.mode} /></Td>
                  <Td>
                    <BatchBadge s={b.status} />
                    {b.stop_reason && STOP_REASON_LABEL[b.stop_reason] && <div className="mt-1 text-xs text-slate-500">{STOP_REASON_LABEL[b.stop_reason]}</div>}
                  </Td>
                  <Td className="min-w-[200px]"><Progress done={b.finished_count} total={b.total} /></Td>
                  <Td className="whitespace-nowrap text-xs text-slate-600">
                    {b.done_count} xong · {b.failed_count} lỗi/từ chối · {b.skipped_count} bỏ qua
                    {b.mode === "llm" && <div>Lượt mô hình: {b.calls_used}/{b.max_calls ?? "-"}</div>}
                  </Td>
                  {(user?.role === "admin" || user?.role === "manager") && <Td className="font-mono text-xs">{b.user_id.slice(0, 8)}</Td>}
                  <Td><Link className="text-sm font-semibold text-indigo-700 hover:underline" to={`/agent/batches/${b.id}`}>Xem</Link></Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </div>
  )
}
