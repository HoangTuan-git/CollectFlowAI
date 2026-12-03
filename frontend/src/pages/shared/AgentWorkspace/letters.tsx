// K12/P4 — thư giải trình có luồng duyệt (H04 §4, docs/07 §9.3). Dùng ở Agent Workspace và trang chi tiết hồ sơ.
// Chủ hồ sơ / Kế toán trưởng (K15; quản trị hệ thống chỉ xem): sửa bản nháp (máy chủ KIỂM LẠI mọi số tiền/ngày/mã — lệch ⇒ báo rõ số nào), Duyệt, Từ chối, Sao chép.
// Hệ thống KHÔNG tự gửi thư: chỉ thư APPROVED mới có nút "Gửi email cho khách" (case-service /cases/{id}/emails, 03/12). Thư lưu trên máy chủ không bao giờ có mã xác minh rõ (chỉ câu giữ chỗ).
import { useState } from "react"
import { lettersApi } from "@/api/client"
import type { ExplanationLetter } from "@/api/types"
import { Alert, Badge, Button, Empty, SkeletonText, inputCls, statusTone, useAction, useLoad } from "@/components/ui"
import { fmtDate } from "@/components/format"
import { useCanWrite } from "@/auth/roles"
import { EmailSend } from "./LetterComposer"

const STATUS_LABEL: Record<string, string> = { DRAFT: "Bản nháp", APPROVED: "Đã duyệt", REJECTED: "Đã từ chối" }
const SOURCE_LABEL: Record<string, string> = { template: "Bản mẫu (code điền)", llm: "AI diễn đạt (đã kiểm số)", edited: "Nhân viên đã sửa" }

/** Chia đoạn → câu; mỗi câu kèm các chip căn cứ có giá trị xuất hiện trong câu đó. */
function Annotated({ text, evidence }: { text: string; evidence: ExplanationLetter["evidence"] }) {
  const chips = evidence.filter((e) => !e.nguon.endsWith("customer.name"))
  return (
    <div className="space-y-3 rounded-xl border border-line bg-canvas p-3 text-sm leading-relaxed text-fg">
      {text.split(/\n{2,}/).map((para, i) => (
        <p key={i} className="whitespace-pre-line">
          {para.split(/(?<=[.!?])\s+/).map((s, j) => {
            const hit = chips.filter((c) => s.includes(c.gia_tri))
            return (
              <span key={j}>
                {s}
                {hit.map((c) => (
                  <span key={c.gia_tri + c.nguon} title={`Nguồn: ${c.nguon}`}
                    className="mx-0.5 inline-flex items-center gap-1 rounded-full bg-accent-soft px-1.5 py-0.5 align-middle font-mono text-[10px] text-muted">
                    <span aria-hidden="true">⛁</span>{c.nguon.split(".").slice(-2).join(".")}
                  </span>
                ))}{" "}
              </span>
            )
          })}
        </p>
      ))}
    </div>
  )
}

function LetterItem({ x, onChanged }: { x: ExplanationLetter; onChanged: () => void }) {
  const canWrite = useCanWrite()      // K15: quản trị hệ thống chỉ xem
  const act = useAction()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(x.content)
  const [rejecting, setRejecting] = useState(false)
  const [note, setNote] = useState("")
  const [copied, setCopied] = useState<string | null>(null)
  const isDraft = x.status === "DRAFT"

  async function copy() {
    if (isDraft && !window.confirm("Thư này CHƯA ĐƯỢC DUYỆT. Vẫn sao chép?")) return
    try {
      await navigator.clipboard.writeText(`${x.title}\n\n${x.content}`)
      setCopied(isDraft ? "Đã sao chép bản CHƯA DUYỆT — chỉ dùng để xem trước." : "Đã sao chép. Đọc lại trước khi tự gửi cho khách.")
    } catch {
      setCopied("Trình duyệt không cho sao chép; hãy chọn và sao chép thủ công.")
    }
  }
  async function save() {
    const r = await act.run(() => lettersApi.edit(x.id, draft))
    if (r) { setEditing(false); onChanged() }
  }
  async function approve() {
    const r = await act.run(() => lettersApi.approve(x.id))
    if (r) onChanged()
  }
  async function reject() {
    const r = await act.run(() => lettersApi.reject(x.id, note.trim()))
    if (r) { setRejecting(false); onChanged() }
  }

  return (
    <article className="space-y-2 rounded-2xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-fg">{x.title || "Thư giải trình"}</span>
        <Badge tone={statusTone(x.status)}>{STATUS_LABEL[x.status] ?? x.status}</Badge>
        <Badge tone={x.source === "llm" ? "violet" : x.source === "edited" ? "blue" : "gray"}>{SOURCE_LABEL[x.source] ?? x.source}</Badge>
        <span className="ml-auto text-xs text-muted">Tạo {fmtDate(x.created_at)}{x.decided_at ? ` · ${STATUS_LABEL[x.status]?.toLowerCase()} ${fmtDate(x.decided_at)}` : ""}</span>
      </div>
      {x.source_note && <p className="text-xs text-muted">Dùng bản mẫu vì: {x.source_note}</p>}
      {x.decision_note && <p className="text-xs text-muted">Ghi chú quyết định: {x.decision_note}</p>}
      {isDraft && <Alert tone="amber">Bản nháp — chưa được duyệt. Chỉ gửi cho khách sau khi chủ hồ sơ hoặc Kế toán trưởng duyệt.</Alert>}

      {editing ? (
        <div className="space-y-2">
          <textarea className={`${inputCls} min-h-[260px] font-sans`} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Nội dung thư" />
          <p className="text-xs text-muted">Giữ nguyên mọi số tiền, ngày, mã đã có và câu "{x.facts.cho_ma_xac_minh}". Máy chủ kiểm lại; lệch số sẽ bị từ chối.</p>
          <div className="flex flex-wrap gap-2">
            <Button disabled={act.busy} onClick={save}>Lưu bản sửa</Button>
            <Button variant="secondary" disabled={act.busy} onClick={() => { setEditing(false); setDraft(x.content); act.setError(null) }}>Huỷ</Button>
          </div>
        </div>
      ) : <Annotated text={x.content} evidence={x.evidence} />}

      {rejecting && (
        <div className="flex flex-wrap items-center gap-2">
          <input className={`${inputCls} flex-1`} placeholder="Lý do từ chối (bắt buộc)" value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
          <Button variant="danger" disabled={act.busy || !note.trim()} onClick={reject}>Xác nhận từ chối</Button>
          <Button variant="ghost" disabled={act.busy} onClick={() => setRejecting(false)}>Huỷ</Button>
        </div>
      )}
      {act.error && <Alert>{act.error}</Alert>}

      {!editing && (
        <div className="flex flex-wrap items-center gap-2">
          {canWrite && isDraft && <Button disabled={act.busy} onClick={approve}>Duyệt thư</Button>}
          {canWrite && isDraft && <Button variant="secondary" disabled={act.busy} onClick={() => { setDraft(x.content); setEditing(true) }}>Sửa</Button>}
          {canWrite && isDraft && !rejecting && <Button variant="secondary" disabled={act.busy} onClick={() => setRejecting(true)}>Từ chối</Button>}
          {x.status !== "REJECTED" && <Button variant="secondary" onClick={copy}>{isDraft ? "Sao chép (chưa duyệt)" : "Sao chép"}</Button>}
          {copied && <span className="text-xs text-muted">{copied}</span>}
        </div>
      )}
      {canWrite && !editing && x.status === "APPROVED" && (   /* K15: admin không gửi thư cho khách */
        <EmailSend caseId={x.case_id} letterId={x.id} runId={x.run_id} subject={x.title || "Thư giải trình"} body={x.content} />
      )}
      {x.evidence.length > 0 && (
        <details className="text-xs text-muted">
          <summary className="cursor-pointer">Căn cứ số liệu ({x.evidence.length})</summary>
          <ul className="mt-1 space-y-0.5">
            {x.evidence.map((c, i) => <li key={i}><span className="font-medium text-fg">{c.gia_tri}</span> — <code>{c.nguon}</code></li>)}
          </ul>
        </details>
      )}
    </article>
  )
}

/** Danh sách thư của hồ sơ. `reloadKey` đổi (vd sau một lượt điều tra) ⇒ tải lại. */
export function LettersPanel({ caseRef, reloadKey }: { caseRef: string; reloadKey?: string }) {
  const list = useLoad(() => lettersApi.list(caseRef), [caseRef, reloadKey])
  if (list.loading && !list.data) return <SkeletonText lines={4} />
  if (list.error) return <Alert>{list.error}</Alert>
  const rows = list.data ?? []
  if (rows.length === 0) return <Empty>Chưa có thư giải trình. Chạy điều tra để hệ thống soạn bản nháp.</Empty>
  const active = rows.filter((x) => x.status !== "REJECTED")
  const rejected = rows.filter((x) => x.status === "REJECTED")
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">Hệ thống KHÔNG tự gửi thư: chỉ thư đã duyệt mới có nút gửi email. Mã xác minh không nằm trong thư lưu trên máy chủ — ghép mã bằng nút "Chép thư kèm mã" ở trang Thanh toán ngay sau khi phát hành yêu cầu.</p>
      {active.map((x) => <LetterItem key={x.id + x.status + (x.updated_at ?? "")} x={x} onChanged={list.reload} />)}
      {rejected.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-xs text-muted">Thư đã từ chối ({rejected.length})</summary>
          <div className="mt-2 space-y-3">{rejected.map((x) => <LetterItem key={x.id} x={x} onChanged={list.reload} />)}</div>
        </details>
      )}
    </div>
  )
}
