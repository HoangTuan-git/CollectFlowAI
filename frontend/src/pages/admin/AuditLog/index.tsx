import { useState } from "react"
import { api, qs } from "@/api/client"
import type { AuditLog as Log } from "@/api/types"
import { Alert, Badge, Card, Empty, Table, Td, inputCls, useLoad, SkeletonTable } from "@/components/ui"
import { fmtDate } from "@/components/format"

export default function AuditLog() {
  const [entity, setEntity] = useState("")
  const [action, setAction] = useState("")
  const [applied, setApplied] = useState({ entity: "", action: "" })
  const { data, error, loading } = useLoad(() => api.get<Log[]>(`/audit-logs${qs({ ...applied, limit: "200" })}`), [applied])
  const bad = (a: string) => a.includes("forbidden") || a.includes("blocked") || a.includes("failed")

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Nhật ký (audit)</h1>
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
            <Table head={["Thời điểm", "Hành động", "Đối tượng", "Người thực hiện", "Chi tiết"]}>
              {data.map((l) => (
                <tr key={l.id}>
                  <Td className="whitespace-nowrap text-xs">{fmtDate(l.at)}</Td>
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
