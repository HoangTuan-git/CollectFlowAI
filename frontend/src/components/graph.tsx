// Graph RAG trên giao diện (docs/07 §8.6–8.7, PDF §9.3): trích dẫn có đường đi trên đồ thị, sơ đồ đồ thị hồ sơ.
// Chỉ HIỂN THỊ dữ liệu tool đã trả — không tự suy diễn. Văn bản khách/tài liệu luôn gắn nhãn "không đáng tin".
import type { GraphOut, RetrievalHit, RetrievalOut, ToolTrace } from "@/api/types"
import { DOC_KIND_LABEL, NODE_LABEL, REL_LABEL, RETRIEVAL_MODE_LABEL } from "./format"
import { Badge } from "./ui"

const RETRIEVAL_TOOLS = ["retrieve_policy", "search_case_documents"] as const

export function PathChain({ path }: { path?: RetrievalHit["path"] }) {
  if (!path?.length) return null
  return (
    <div className="flex flex-wrap items-center gap-1 text-xs text-slate-500">
      {path.map((p, i) => (
        <span key={i} className="flex items-center gap-1">
          {i > 0 && <span className="text-slate-400">→</span>}
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
            {NODE_LABEL[p.label] ?? p.label}{p.ten && p.ten !== p.label && p.ten !== "hồ sơ" ? ` ${p.ten}` : ""}
          </span>
        </span>
      ))}
    </div>
  )
}

function Hit({ h }: { h: RetrievalHit }) {
  const where = [h.doc_code, h.version, h.section, h.page ? `trang ${h.page}` : null].filter(Boolean).join(" · ")
  return (
    <li className="space-y-1 rounded-md border border-slate-200 p-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-mono font-semibold">{where || "(không mã)"}</span>
        {h.title && <span className="text-slate-600">{h.title}</span>}
        {h.source_type === "response" && <Badge tone="amber">Phản hồi khách</Badge>}
        {h.nhan && <Badge tone="amber">Không đáng tin: chỉ là căn cứ để xác minh</Badge>}
        {h.cosine != null && <span className="ml-auto text-xs text-slate-400">tương đồng {h.cosine.toFixed(2)}{h.hops != null ? ` · cách hồ sơ ${h.hops} bước` : ""}</span>}
      </div>
      <p className="text-sm text-slate-700">{h.text}</p>
      <PathChain path={h.path} />
    </li>
  )
}

export function CitationsPanel({ traces }: { traces: ToolTrace[] }) {
  const calls = traces.filter((t) => (RETRIEVAL_TOOLS as readonly string[]).includes(t.tool) && t.ok && t.output)
  if (!calls.length) return <p className="text-sm text-slate-500">Lượt chạy này không truy xuất chính sách hay văn bản.</p>
  return (
    <div className="space-y-4">
      {calls.map((t) => {
        const out = t.output as RetrievalOut
        const q = (t.args as { query?: string } | null)?.query
        return (
          <div key={t.id} className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium">{t.tool === "retrieve_policy" ? "Chính sách" : "Văn bản của hồ sơ"}</span>
              {q && <span className="text-slate-500">"{q}"</span>}
              {out.che_do && <Badge tone={out.che_do === "graph_rag" ? "violet" : "gray"}>{RETRIEVAL_MODE_LABEL[out.che_do] ?? out.che_do}</Badge>}
            </div>
            {out.results?.length ? <ul className="space-y-2">{out.results.map((h, i) => <Hit key={i} h={h} />)}</ul>
              : <p className="text-sm text-slate-500">Không có căn cứ phù hợp ({out.ly_do ?? "rỗng"}) — hệ thống không bịa nguồn.</p>}
          </div>
        )
      })}
    </div>
  )
}

// Sơ đồ đồ thị hồ sơ: xếp tầng theo loại nút (đọc từ trái sang phải), cạnh nối theo quan hệ.
const LAYERS: string[][] = [
  ["Customer"], ["Contract", "PolicyDocument"], ["Invoice", "PolicyVersion", "Staff"],
  ["DebtCase"], ["Payment", "PaymentRequest", "Agreement", "Dispute"],
  ["CustomerResponse", "Evidence", "Document", "Proposal", "AgentRun"],
]
const COLORS: Record<string, string> = {
  DebtCase: "#4f46e5", Invoice: "#0891b2", Contract: "#0d9488", Customer: "#475569", Payment: "#16a34a",
  PaymentRequest: "#65a30d", Agreement: "#ca8a04", Dispute: "#dc2626", CustomerResponse: "#ea580c", Evidence: "#9333ea",
  Document: "#7c3aed", PolicyDocument: "#2563eb", PolicyVersion: "#3b82f6", Proposal: "#db2777", AgentRun: "#64748b",
}

function nodeName(n: GraphOut["nodes"][number]): string {
  const v = (n.code ?? n.invoice_no ?? n.provider_ref ?? n.version ?? n.title ?? n.type ?? n.channel ?? n.ref_type) as string | undefined
  return v ? String(v) : NODE_LABEL[n.label] ?? n.label
}

export function GraphView({ g }: { g: GraphOut }) {
  if (!g.nodes?.length) return <p className="text-sm text-slate-500">Chưa có đồ thị cho hồ sơ này ({g.ly_do ?? "trống"}).</p>
  const colW = 190, rowH = 44, padX = 16, padY = 28
  const pos = new Map<string, { x: number; y: number }>()
  let maxRows = 1
  LAYERS.forEach((labels, col) => {
    const items = g.nodes.filter((n) => labels.includes(n.label))
    items.forEach((n, row) => pos.set(n.id, { x: padX + col * colW, y: padY + row * rowH }))
    maxRows = Math.max(maxRows, items.length)
  })
  const others = g.nodes.filter((n) => !pos.has(n.id))
  others.forEach((n, row) => pos.set(n.id, { x: padX + LAYERS.length * colW, y: padY + row * rowH }))
  const width = padX * 2 + (LAYERS.length + (others.length ? 1 : 0)) * colW
  const height = padY * 2 + Math.max(maxRows, others.length) * rowH
  return (
    <div className="space-y-2">
      <div className="overflow-x-auto rounded-md border border-slate-200 bg-surface">
        <svg width={width} height={height} role="img" aria-label="Đồ thị quan hệ của hồ sơ">
          {g.edges.map((e, i) => {
            const a = pos.get(e.from), b = pos.get(e.to)
            if (!a || !b) return null
            return (
              <g key={i}>
                <line x1={a.x + 150} y1={a.y + 12} x2={b.x} y2={b.y + 12} stroke="#cbd5e1" strokeWidth={1.2} />
                <title>{`${REL_LABEL[e.rel] ?? e.rel} · nguồn ${e.src ?? "?"}`}</title>
              </g>
            )
          })}
          {g.nodes.map((n) => {
            const p = pos.get(n.id)!
            return (
              <g key={n.id} transform={`translate(${p.x},${p.y})`}>
                <rect width={150} height={24} rx={6} fill={COLORS[n.label] ?? "#64748b"} opacity={0.92} />
                <text x={8} y={16} fontSize={11} fill="white">{`${NODE_LABEL[n.label] ?? n.label}: ${nodeName(n)}`.slice(0, 24)}</text>
                <title>{JSON.stringify(n, null, 1)}</title>
              </g>
            )
          })}
        </svg>
      </div>
      <p className="text-xs text-slate-500">
        {g.nodes.length} nút · {g.edges.length} cạnh. Mỗi cạnh có nguồn phát sinh (rê chuột để xem). Đồ thị KHÔNG chứa số tiền hay trạng thái thanh toán — số dư chỉ lấy từ dữ liệu giao dịch đã xác minh.
      </p>
    </div>
  )
}

export function graphFromTraces(traces: ToolTrace[]): GraphOut | null {
  const t = [...traces].reverse().find((x) => x.tool === "query_case_graph" && x.ok && x.output)
  return t ? (t.output as GraphOut) : null
}

export function DocKindBadge({ kind }: { kind: string }) {
  return <Badge tone={kind === "contract_text" || kind === "appendix" ? "blue" : "gray"}>{DOC_KIND_LABEL[kind] ?? kind}</Badge>
}
