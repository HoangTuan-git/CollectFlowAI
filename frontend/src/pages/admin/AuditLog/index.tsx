import { useState } from "react"
import { api, qs } from "@/api/client"
import type { AuditCategory, AuditLog as Log } from "@/api/types"
import { useRole } from "@/auth/roles"
import { Alert, Badge, Card, Empty, Table, Td, inputCls, useLoad, SkeletonTable } from "@/components/ui"
import { fmtDate } from "@/components/format"

const CAT: Record<AuditCategory, { label: string; tone: "blue" | "gray" | "red" | "amber" }> = {
  nghiep_vu: { label: "Nghiệp vụ", tone: "blue" }, nguoi_dung: { label: "Người dùng", tone: "amber" },
  bao_mat: { label: "Bảo mật", tone: "red" }, he_thong: { label: "Hệ thống", tone: "gray" },
}
// K22: mỗi vai trò một phần nhật ký (backend lọc) — Quản trị: nghiệp vụ + giám sát thay đổi người dùng; quản trị hệ thống: hệ thống & bảo mật
const INTRO: Record<string, { title: string; note: string }> = {
  manager: { title: "Nhật ký nghiệp vụ", note: "Hồ sơ, đề xuất, phê duyệt, thanh toán, thư, tài liệu, nhập dữ liệu, phân công — kèm mọi thay đổi người dùng/vai trò/hạn mức do quản trị hệ thống thực hiện để giám sát." },
  admin: { title: "Nhật ký hệ thống & bảo mật", note: "Đăng nhập, đăng nhập sai, thay đổi người dùng, các lượt truy cập bị chặn. Nội dung nghiệp vụ tài chính không hiển thị ở đây." },
}

export default function AuditLog() {
  const intro = INTRO[useRole() ?? ""] ?? INTRO.manager
  const [entity, setEntity] = useState("")
  const [action, setAction] = useState("")
  const [applied, setApplied] = useState({ entity: "", action: "" })
  const { data, error, loading } = useLoad(() => api.get<Log[]>(`/audit-logs${qs({ ...applied, limit: "200" })}`), [applied])
  const bad = (a: string) => a.includes("forbidden") || a.includes("blocked") || a.includes("failed")

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">{intro.title}</h1>
        <p className="text-sm text-slate-500">{intro.note}</p>
      </div>
      <Card>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setApplied({ entity: entity.trim(), action: action.trim() }) }}>
          <input className={`${inputCls} max-w-[200px]`} placeholder="Đối tượng (entity)" value={entity} onChange={(e) => setEntity(e.target.value)} />
          <input className={`${inputCls} max-w-[200px]`} placeholder="Hành động (action)" value={action} onChange={(e) => setAction(e.target.value)} />
          <button className="rounded-lg bg-accent px-3.5 py-2 text-sm font-semibold text-on-accent hover:opacity-90">Lọc</button>
        </form>
      </Card>
      {loading && <SkeletonTable rows={10} cols={5} />}
      {error && <Alert>{error}</Alert>}
      {data && (
        <Card title={`${data.length} bản ghi mới nhất`}>
          {data.length === 0 ? <Empty>Không có bản ghi.</Empty> : (
            <Table head={["Thời điểm", "Loại", "Hành động", "Đối tượng", "Người thực hiện", "Chi tiết"]}>
              {data.map((l) => (
                <tr key={l.id}>
                  <Td className="whitespace-nowrap text-xs">{fmtDate(l.at)}</Td>
                  <Td>{l.category && CAT[l.category] ? <Badge tone={CAT[l.category].tone}>{CAT[l.category].label}</Badge> : "-"}</Td>
                  <Td><Badge tone={bad(l.action) ? "red" : "gray"}>{l.action}</Badge></Td>
                  <Td className="text-xs">{l.entity}<div className="font-mono text-slate-400">{l.entity_id?.slice(0, 8)}</div></Td>
                  <Td className="font-mono text-xs">{l.actor_id?.slice(0, 8) ?? "-"}</Td>
                  <Td>
                    <details><summary className="cursor-pointer text-xs text-slate-500">Trước / sau</summary>
                      <pre className="mt-1 max-w-md overflow-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs">{JSON.stringify({ before: l.before, after: l.after }, null, 2)}</pre>
                    </details>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </div>
  )
}
