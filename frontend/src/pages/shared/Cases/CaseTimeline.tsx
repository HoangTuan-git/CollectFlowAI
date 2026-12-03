// Dòng thời gian của hồ sơ dạng timeline dọc, tối giản: chấm nhỏ + đường mảnh, không icon/màu theo loại (chủ dự án 03/12). Backend (case-service) trả `summary` có mã thô
// (SUCCESS, collect_remaining, PENDING_APPROVAL…) ⇒ ở đây dựng lại câu tiếng Việt từ chính bản ghi trong CaseDetail
// (tra theo ref_id); không tra được thì mới dùng summary gốc. Chỉ HIỂN THỊ — không tính tiền, không đổi dữ liệu.
import type { ReactNode } from "react"
import type { CaseDetail, TimelineItem } from "@/api/types"
import { Empty } from "@/components/ui"
import { LETTER_STATUS } from "../AgentWorkspace/LetterComposer"
import { ACTION_LABEL, PAYMENT_STATUS_LABEL, PROPOSAL_STATUS_LABEL, REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

const CHANNEL: Record<string, string> = { email: "Email", phone: "Điện thoại", portal: "Cổng khách hàng", sms: "SMS", zalo: "Zalo" }
const EVIDENCE: Record<string, string> = { note: "Ghi chú", payment: "Giao dịch", contract: "Hợp đồng", document: "Tài liệu", receipt: "Biên lai" }
const PROVIDER: Record<string, string> = { bank: "ngân hàng", momo: "MoMo", cash: "tiền mặt" }
const DECISION: Record<string, string> = { APPROVED: "Đã duyệt", REJECTED: "Từ chối" }

type Kind = "response" | "evidence" | "proposal" | "approval" | "payment_request" | "payment" | "letter"
const KIND: Record<Kind, string> = {
  response: "Phản hồi của khách", evidence: "Chứng cứ", proposal: "Đề xuất xử lý",
  approval: "Phê duyệt", payment_request: "Yêu cầu thanh toán", payment: "Giao dịch", letter: "Thư gửi khách",
}

interface Row { title: string; body?: ReactNode; status?: string; amount?: number | null }

function describe(t: TimelineItem, d: CaseDetail): Row {
  const title = KIND[t.kind as Kind] ?? "Sự kiện"
  switch (t.kind) {
    case "response": {
      const r = d.responses.find((x) => x.id === t.ref_id)
      if (!r) break
      return { title: `${title} · ${CHANNEL[r.channel] ?? r.channel}`, body: <span className="line-clamp-2">“{r.text}”</span>,
        status: r.claims_paid ? "Khách báo đã trả (chưa xác minh)" : undefined }
    }
    case "evidence": {
      const e = d.evidence.find((x) => x.id === t.ref_id)
      if (!e) break
      return { title: `${title} · ${EVIDENCE[e.ref_type] ?? e.ref_type}`, body: e.note || undefined }
    }
    case "proposal": {
      const p = d.proposals.find((x) => x.id === t.ref_id)
      if (!p) break
      return { title: `${title}: ${ACTION_LABEL[p.type] ?? p.type}`, amount: p.amount,
        status: PROPOSAL_STATUS_LABEL[p.status] ?? p.status }
    }
    case "approval": {
      const code = /([A-Z_]+)\s*$/.exec(t.summary)?.[1] ?? ""
      const dc = DECISION[code]
      return { title, status: dc, body: dc ? undefined : t.summary }
    }
    case "payment_request": {
      const r = d.payment_requests.find((x) => x.id === t.ref_id)
      if (!r) break
      return { title: `${title} ${r.provider_ref}`, amount: r.amount, status: REQUEST_STATUS_LABEL[r.status] ?? r.status }
    }
    case "letter": {
      const m = /^Thư gửi khách: (.*) \(([A-Z]+)\)$/s.exec(t.summary)
      if (!m) break
      return { title, body: m[1], status: LETTER_STATUS[m[2]] ?? m[2] }
    }
    case "payment": {
      const p = d.payments.find((x) => x.id === t.ref_id)
      if (!p) break
      return { title: `${title} qua ${PROVIDER[p.provider] ?? p.provider}`, amount: p.amount,
        status: PAYMENT_STATUS_LABEL[p.status] ?? p.status }
    }
  }
  return { title, body: t.summary }
}

export default function CaseTimeline({ d }: { d: CaseDetail }) {
  if (!d.timeline.length) return <Empty>Chưa có sự kiện.</Empty>
  // mới nhất ở trên cùng
  const items = [...d.timeline].reverse()
  return (
    <ol>
      {items.map((t, i) => {
        const r = describe(t, d)
        const last = i === items.length - 1
        return (
          <li key={`${t.ref_id ?? i}-${t.at}`} className="relative flex gap-3 pb-4 last:pb-0">
            {!last && <span aria-hidden="true" className="absolute left-[3.5px] top-3 bottom-0 w-px bg-line" />}
            <span aria-hidden="true" className={`relative mt-1.5 h-2 w-2 shrink-0 rounded-full ${i === 0 ? "bg-accent" : "bg-muted/50"}`} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                <span className="font-medium text-fg">{r.title}</span>
                {r.amount != null && <span className="text-fg">{vnd(r.amount)}</span>}
                {r.status && <span className="text-muted">· {r.status}</span>}
                <time className="ml-auto whitespace-nowrap text-xs text-muted" dateTime={t.at}>{fmtDate(t.at)}</time>
              </div>
              {r.body && <div className="mt-0.5 text-sm text-muted">{r.body}</div>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
