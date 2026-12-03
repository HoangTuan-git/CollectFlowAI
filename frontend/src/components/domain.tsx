import type { ReactNode } from "react"
import type { AgentResult, Proposal, ToolTrace } from "@/api/types"
import { ACTION_LABEL, MODE_LABEL, MODE_TIP, PROPOSAL_STATUS_LABEL, fmtDate, vnd } from "./format"
import { Badge, statusTone } from "./ui"
import { GlauxStill } from "./Glaux"

export function RuleResultView({ status, reasons }: { status?: string; reasons?: string[] }) {
  if (!status) return <span className="text-sm text-slate-500">Chưa có kết quả Rule Engine</span>
  const label = { PASS: "Đạt", BLOCK: "BỊ CHẶN", REQUIRE_APPROVAL: "Cần phê duyệt" }[status] ?? status
  return (
    <div className="text-sm">
      <Badge tone={statusTone(status)}>{label}</Badge>
      {reasons && reasons.length > 0 && (
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-slate-600">
          {reasons.map((r, i) => <li key={i}>{r}</li>)}
        </ul>
      )}
    </div>
  )
}

export function ProposalCard({ p, caseCode, children }: { p: Proposal; caseCode?: string; children?: ReactNode }) {
  return (
    <div className="space-y-2 rounded-md border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-2">
        {caseCode && <span className="font-mono text-sm font-semibold">{caseCode}</span>}
        <span className="text-sm font-medium">{ACTION_LABEL[p.type] ?? p.type}</span>
        {p.amount != null && <span className="text-sm text-slate-700">{vnd(p.amount)}</span>}
        <Badge tone={statusTone(p.status)}>{PROPOSAL_STATUS_LABEL[p.status] ?? p.status}</Badge>
        <span className="ml-auto text-xs text-slate-400">{fmtDate(p.created_at)}</span>
      </div>
      <p className="text-sm text-slate-700">{p.reason}</p>
      <RuleResultView status={p.rule_result?.status} reasons={p.rule_result?.reasons} />
      {p.agent_run_id && <div className="text-xs text-slate-500">Do AI Agent tạo (lượt chạy {p.agent_run_id.slice(0, 8)})</div>}
      {children}
    </div>
  )
}

const EVIDENCE_GROUP: Record<string, string> = {
  payment: "Giao dịch", payment_request: "Yêu cầu thanh toán", agreement: "Thỏa thuận", dispute: "Tranh chấp",
  response: "Phản hồi khách (không đáng tin)", evidence: "Chứng cứ", policy: "Chính sách", document: "Văn bản hồ sơ (không đáng tin)",
}

export function AgentResultView({ r }: { r: AgentResult }) {
  const act = r.recommended_action
  const dev = act?.deviation
  const groups = new Map<string, NonNullable<AgentResult["evidence_refs"]>>()
  for (const e of r.evidence_refs ?? []) {
    const k = e.type ?? "khac"
    groups.set(k, [...(groups.get(k) ?? []), e])
  }
  return (
    <div className="space-y-3 text-sm">
      {r.stopped_reason && ["timeout", "max_steps", "error", "blocked"].includes(r.stopped_reason) && !r.proposal_id && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-900">
          Lượt chạy dừng giữa chừng ({({ timeout: "hết thời gian — thường do giới hạn số lượt gọi AI mỗi phút", max_steps: "agent đã dùng hết số bước cho phép", error: "gặp lỗi hệ thống", blocked: "bị chặn bởi kiểm tra an toàn" } as Record<string, string>)[r.stopped_reason] ?? "lý do khác"}). Chưa có đề xuất; hãy chạy lại sau khoảng một phút.
        </div>
      )}
      {dev && (
        <div className="rounded-md border border-violet-200 bg-violet-50 p-2 text-violet-900">
          Agent đề xuất <b>thận trọng hơn</b> Rule Engine: {ACTION_LABEL[dev.from as keyof typeof ACTION_LABEL] ?? dev.from} → {ACTION_LABEL[dev.to as keyof typeof ACTION_LABEL] ?? dev.to}, vì văn bản hồ sơ {dev.docs.join(", ")} mâu thuẫn với dữ liệu hệ thống. Văn bản chỉ là căn cứ để xác minh; số dư và trạng thái thanh toán không đổi.
        </div>
      )}
      {r.answer && (
        <div className="rounded-xl bg-indigo-50 p-3 text-slate-800">
          <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-indigo-700"><GlauxStill size={18} />Glaux trả lời</div>
          <p>{r.answer}</p>
        </div>
      )}
      <Section title="Kết luận (finding)">
        <List items={r.finding} />
      </Section>
      <Section title="Hành động đề xuất">
        {act?.type ? (
          <div>
            <span className="font-medium">{ACTION_LABEL[act.type as keyof typeof ACTION_LABEL] ?? act.type}</span>
            {act.amount != null && <span> - {vnd(act.amount)}</span>}
            <List items={act.conditions} />
          </div>
        ) : (
          <span className="text-slate-500">Không có</span>
        )}
      </Section>
      <Section title="Kết quả guardrail (nguyên văn từ Rule Engine)">
        <RuleResultView status={r.guardrail_result?.status} reasons={r.guardrail_result?.reasons} />
      </Section>
      <Section title="Căn cứ (evidence_refs)">
        {groups.size ? (
          <div className="space-y-2">
            {[...groups.entries()].map(([k, items]) => (
              <div key={k}>
                <div className="text-xs font-medium text-slate-600">{EVIDENCE_GROUP[k] ?? k}</div>
                <ul className="list-disc space-y-0.5 pl-5">
                  {items.map((e, i) => (
                    <li key={i}><span className="font-mono text-xs">{e.id}{e.section ? ` ${e.section}` : ""}{e.page ? ` (tr. ${e.page})` : ""}</span> {e.note}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : <span className="text-slate-500">Không có</span>}
      </Section>
      <Section title="Điểm chưa chắc chắn">
        <List items={r.uncertainties} />
      </Section>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</div>
      {children}
    </div>
  )
}
function List({ items }: { items?: string[] }) {
  if (!items?.length) return <span className="text-slate-500">Không có</span>
  return <ul className="list-disc space-y-0.5 pl-5">{items.map((s, i) => <li key={i}>{s}</li>)}</ul>
}

export function ModeBadge({ mode }: { mode: string }) {
  const k = mode === "llm" ? "llm" : "rules"
  return <span title={MODE_TIP[k]} className="inline-flex cursor-help"><Badge tone={k === "llm" ? "violet" : "gray"}>{k === "llm" ? "✦ " : ""}Chế độ {MODE_LABEL[k]}</Badge></span>
}
