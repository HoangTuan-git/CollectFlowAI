// Thư giải trình gửi khách (chủ dự án 03/12): bản nháp do hệ thống điền ⇒ nhân viên ĐỌC, sửa nếu cần, bấm "Duyệt và gửi email"
// ⇒ xác nhận ⇒ case-service xếp hàng và gửi tới email liên hệ ĐÃ LƯU của khách (không gõ địa chỉ ở đây). Agent không bao giờ gửi.
// Khoá chống gửi trùng sinh một lần cho mỗi bản nháp: bấm hai lần / mạng gửi lại vẫn chỉ MỘT thư.
import { useEffect, useState } from "react"
import { api } from "@/api/client"
import type { OutgoingLetter, ThuGiaiTrinh } from "@/api/types"
import { Alert, Button, inputCls, errText } from "@/components/ui"
import { fmtDate } from "@/components/format"

// bản nháp của lượt chạy cũ còn tên cũ ⇒ hiển thị/gửi bằng tên hiện tại
const brand = (s: string) => s.replace(/CollectFlow/g, "GlauxFlow")
const newKey = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`).replace(/[^a-zA-Z0-9]/g, "").slice(0, 40)
export const LETTER_STATUS: Record<string, string> = { QUEUED: "Đang chờ gửi", SENDING: "Đang gửi", SENT: "Đã gửi", FAILED: "Gửi thất bại" }

/** Gửi email một thư ĐÃ DUYỆT ở luồng P4 (agent-service). Khoá chống gửi trùng = id thư ⇒ mỗi thư đã duyệt gửi tối đa MỘT
 *  email, bấm lại / mở trang khác vẫn thấy đúng thư đã gửi. Nội dung gửi = đúng nội dung đã duyệt (không sửa ở đây). */
export function EmailSend({ caseId, letterId, runId, subject, body }: { caseId: string; letterId: string; runId: string | null; subject: string; body: string }) {
  const key = `p4${letterId.replace(/[^a-zA-Z0-9]/g, "")}`.slice(0, 64)
  const [letter, setLetter] = useState<OutgoingLetter | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.get<OutgoingLetter[]>(`/cases/${caseId}/emails`).then((ls) => { const m = ls.find((l) => l.idempotency_key === key); if (m) setLetter(m) }, () => undefined)
  }, [caseId, key])
  useEffect(() => {
    if (!letter || letter.status === "SENT" || letter.status === "FAILED") return
    let n = 0
    const id = window.setInterval(async () => {
      n += 1
      try { const cur = (await api.get<OutgoingLetter[]>(`/cases/${caseId}/emails`)).find((l) => l.id === letter.id); if (cur) setLetter(cur) } catch { /* lượt sau */ }
      if (n > 40) window.clearInterval(id)
    }, 3000)
    return () => window.clearInterval(id)
  }, [letter, caseId])

  async function send() {
    setBusy(true); setErr(null)
    try {
      setLetter(await api.post<OutgoingLetter>(`/cases/${caseId}/emails`, { subject: brand(subject).trim(), body: brand(body).trim(), idempotency_key: key, agent_run_id: runId }))
      setConfirm(false)
    } catch (e) { setErr(errText(e)) } finally { setBusy(false) }
  }

  return (
    <div className="space-y-2">
      {letter ? (
        <Alert tone={letter.status === "SENT" ? "green" : letter.status === "FAILED" ? "red" : "blue"} closable={false}>
          {letter.status === "SENT" ? <>Đã gửi email tới <b>{letter.to}</b>{letter.cc ? <>, CC <b>{letter.cc}</b></> : null} lúc {fmtDate(letter.sent_at ?? letter.approved_at)}.</>
            : letter.status === "FAILED" ? <>Gửi email thất bại sau {letter.attempts} lần thử. Vui lòng báo quản trị kiểm tra máy chủ email.</>
            : <>{LETTER_STATUS[letter.status] ?? letter.status} tới <b>{letter.to}</b>…</>}
        </Alert>
      ) : confirm ? (
        <div className="rounded-xl border border-line bg-fg/[0.03] p-3 text-sm">
          <p>Gửi thư đã duyệt này tới <b>email liên hệ đã lưu</b> của khách, <b>CC cho bạn</b>? Khách trả lời sẽ về email của bạn. Sau khi gửi không thu hồi được.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button disabled={busy} onClick={send}>{busy ? "Đang gửi…" : "Xác nhận gửi"}</Button>
            <Button variant="secondary" disabled={busy} onClick={() => setConfirm(false)}>Huỷ</Button>
          </div>
        </div>
      ) : (
        <Button onClick={() => { setErr(null); setConfirm(true) }}>Gửi email cho khách</Button>
      )}
      {err && <Alert>{err}</Alert>}
    </div>
  )
}

export default function LetterComposer({ thu, caseId, runId }: { thu?: ThuGiaiTrinh; caseId: string; runId: string }) {
  const [subject, setSubject] = useState(() => brand(thu?.tieu_de ?? ""))
  const [body, setBody] = useState(() => brand(thu?.noi_dung ?? ""))
  const [key] = useState(newKey)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [letter, setLetter] = useState<OutgoingLetter | null>(null)
  const [copied, setCopied] = useState(false)

  // thư đã gửi từ bản nháp của lượt chạy này (mở lại lượt cũ) ⇒ hiện trạng thái, không cho gửi lại
  useEffect(() => {
    if (!caseId) return
    api.get<OutgoingLetter[]>(`/cases/${caseId}/emails`).then((ls) => {
      const mine = ls.find((l) => l.agent_run_id === runId)
      if (mine) setLetter(mine)
    }, () => undefined)
  }, [caseId, runId])

  // theo dõi tới khi gửi xong hoặc thất bại (tối đa ~2 phút)
  useEffect(() => {
    if (!letter || letter.status === "SENT" || letter.status === "FAILED") return
    let n = 0
    const id = window.setInterval(async () => {
      n += 1
      try {
        const ls = await api.get<OutgoingLetter[]>(`/cases/${caseId}/emails`)
        const cur = ls.find((l) => l.id === letter.id)
        if (cur) setLetter(cur)
      } catch { /* thử lại lượt sau */ }
      if (n > 40) window.clearInterval(id)
    }, 3000)
    return () => window.clearInterval(id)
  }, [letter, caseId])

  if (!thu) return <p className="text-sm text-slate-500">Lượt chạy này không có thư giải trình.</p>
  if (!thu.san_sang) return <Alert tone="amber">{thu.ghi_chu.join(" ") || "Chưa đủ bằng chứng để soạn thư."}</Alert>

  const locked = !!letter
  const empty = !subject.trim() || !body.trim()
  async function send() {
    setBusy(true); setErr(null)
    try {
      setLetter(await api.post<OutgoingLetter>(`/cases/${caseId}/emails`, { subject: subject.trim(), body: body.trim(), idempotency_key: key, agent_run_id: runId }))
      setConfirm(false)
    } catch (e) { setErr(errText(e)) } finally { setBusy(false) }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(`${subject}\n\n${body}`); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { /* bỏ qua */ }
  }

  return (
    <div className="space-y-3">
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-semibold text-slate-600">Tiêu đề</span>
        <input className={inputCls} value={subject} maxLength={200} readOnly={locked} onChange={(e) => setSubject(e.target.value.replace(/[\r\n]/g, " "))} />
      </label>
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-semibold text-slate-600">Nội dung {locked ? "" : "(sửa được)"}</span>
        <textarea className={`${inputCls} min-h-[18rem] font-sans leading-relaxed`} value={body} maxLength={10000} readOnly={locked} onChange={(e) => setBody(e.target.value)} />
      </label>

      {letter ? (() => {
        const test = !!letter.delivered_to && letter.delivered_to !== letter.to
        const dest = test ? <><b>{letter.delivered_to}</b> (chế độ thử nghiệm — thư gốc gửi {letter.to})</>
          : <><b>{letter.to}</b>{letter.cc ? <>, CC <b>{letter.cc}</b></> : null}</>
        return (
          <Alert tone={letter.status === "SENT" ? "green" : letter.status === "FAILED" ? "red" : "blue"} closable={false}>
            {letter.status === "SENT" ? <>Đã gửi tới {dest} lúc {fmtDate(letter.sent_at ?? letter.approved_at)}.</>
              : letter.status === "FAILED" ? <>Gửi thất bại sau {letter.attempts} lần thử. Vui lòng báo quản trị kiểm tra máy chủ email.</>
              : <>Đã duyệt lúc {fmtDate(letter.approved_at)} — {LETTER_STATUS[letter.status] ?? letter.status} tới {dest}…</>}
          </Alert>
        )
      })() : confirm ? (
        <div className="rounded-xl border border-line bg-fg/[0.03] p-3 text-sm">
          <p>Gửi thư này tới <b>email liên hệ đã lưu</b> của khách, <b>CC cho bạn</b>? Khách trả lời sẽ về email của bạn. Sau khi gửi không sửa hay thu hồi được.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button disabled={busy} onClick={send}>{busy ? "Đang gửi…" : "Xác nhận gửi"}</Button>
            <Button variant="secondary" disabled={busy} onClick={() => setConfirm(false)}>Quay lại sửa</Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={empty} onClick={() => { setErr(null); setConfirm(true) }}>Duyệt và gửi email</Button>
          <Button variant="secondary" onClick={copy}>{copied ? "Đã sao chép" : "Sao chép"}</Button>
        </div>
      )}
      {err && <Alert>{err}</Alert>}

      <ul className="list-disc pl-5 text-xs text-slate-500">
        {thu.ghi_chu.map((g, i) => <li key={i}>{brand(g)}</li>)}
      </ul>
      {thu.can_cu.length > 0 && (
        <details className="text-xs text-slate-600">
          <summary className="cursor-pointer">Căn cứ số liệu trong thư ({thu.can_cu.length})</summary>
          <ul className="mt-1 space-y-0.5">
            {thu.can_cu.map((c, i) => <li key={i}><span className="font-medium">{c.gia_tri}</span></li>)}
          </ul>
        </details>
      )}
    </div>
  )
}
