// Biểu đồ nhẹ cho trang Tổng quan (HTML/SVG thuần, không thêm thư viện). Theo skill dataviz:
// - một chuỗi ⇒ một màu (accent), không chú giải; nhiều hạng mục ⇒ màu phân loại theo THỨ TỰ CỐ ĐỊNH (--viz-1..5),
//   đã chạy validate_palette (sáng: đạt, cảnh báo tương phản ⇒ luôn có chú giải kèm số; tối trên #1b1f25: đạt hết).
// - thanh mảnh, đầu bo 4px neo ở đường gốc, khe 2px giữa các đoạn; chữ dùng màu chữ, không dùng màu chuỗi.
// - rê chuột ⇒ tooltip từng thanh; mỗi biểu đồ có bảng ẩn cho trình đọc màn hình.
import { useState, type MouseEvent, type ReactNode } from "react"
import { Link } from "react-router-dom"

export interface Datum { key: string; label: string; value: number; hint?: string }

function useTip() {
  const [tip, setTip] = useState<{ x: number; y: number; body: ReactNode } | null>(null)
  const show = (e: MouseEvent, body: ReactNode) => {
    const host = (e.currentTarget as HTMLElement).closest("[data-viz]")!.getBoundingClientRect()
    setTip({ x: e.clientX - host.left, y: e.clientY - host.top, body })
  }
  const node = tip && (
    <div className="pointer-events-none absolute z-20 -translate-x-1/2 -translate-y-[calc(100%+12px)] whitespace-nowrap rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-fg shadow-lg"
      style={{ left: tip.x, top: tip.y }}>{tip.body}</div>
  )
  return { show, hide: () => setTip(null), node }
}

function SrTable({ caption, rows, fmt }: { caption: string; rows: Datum[]; fmt: (v: number) => string }) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <tbody>{rows.map((r) => <tr key={r.key}><th scope="row">{r.label}</th><td>{fmt(r.value)}</td></tr>)}</tbody>
    </table>
  )
}

/** Cột đứng, một chuỗi (vd. dư nợ theo tuổi nợ). Nhãn giá trị trên đầu cột (ít cột ⇒ ghi hết vẫn gọn). */
export function Columns({ data, fmt, short, caption, height = 180 }: { data: Datum[]; fmt: (v: number) => string; short: (v: number) => string; caption: string; height?: number }) {
  const t = useTip()
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <div data-viz className="relative">
      <div className="flex items-end gap-3 border-b border-line px-1" style={{ height }} aria-hidden="true">
        {data.map((d) => (
          <div key={d.key} className="flex h-full flex-1 flex-col items-center justify-end"
            onMouseMove={(e) => t.show(e, <><b>{d.label}</b> · {fmt(d.value)}{d.hint ? <span className="text-muted"> · {d.hint}</span> : null}</>)} onMouseLeave={t.hide}>
            <span className="mb-1 text-xs font-semibold text-fg">{d.value ? short(d.value) : "0"}</span>
            <div className="viz-col w-full max-w-14 rounded-t-[4px] bg-accent transition-[height] duration-700 hover:brightness-110" style={{ height: `${(d.value / max) * (height - 26)}px`, minHeight: d.value ? 3 : 0 }} />
          </div>
        ))}
      </div>
      <div className="mt-2 flex gap-3 px-1 text-[11px] text-muted" aria-hidden="true">
        {data.map((d) => <div key={d.key} className="flex-1 text-center">{d.label}</div>)}
      </div>
      {t.node}
      <SrTable caption={caption} rows={data} fmt={fmt} />
    </div>
  )
}

/** Thanh ngang xếp hạng, một chuỗi (vd. top khách theo dư nợ, khuyến nghị Rule Engine). */
export function HBars({ data, fmt, caption, to }: { data: Datum[]; fmt: (v: number) => string; caption: string; to?: (d: Datum) => string }) {
  const t = useTip()
  const max = Math.max(1, ...data.map((d) => d.value))
  if (!data.length) return <p className="text-sm text-muted">Chưa có dữ liệu.</p>
  return (
    <div data-viz className="relative">
      <ul className="space-y-2.5" aria-hidden="true">
        {data.map((d) => {
          const row = (
            <>
              <div className="mb-1 flex justify-between gap-3 text-sm"><span className="truncate">{d.label}</span><span className="shrink-0 font-semibold tabular-nums">{fmt(d.value)}</span></div>
              <div className="h-2 rounded-[4px] bg-fg/[0.06]"><div className="h-2 rounded-[4px] bg-accent transition-[width] duration-700" style={{ width: `${(d.value / max) * 100}%` }} /></div>
            </>
          )
          return (
            <li key={d.key} onMouseMove={(e) => t.show(e, <><b>{d.label}</b> · {fmt(d.value)}{d.hint ? <span className="text-muted"> · {d.hint}</span> : null}</>)} onMouseLeave={t.hide}
              className="rounded-lg px-1 py-0.5 transition hover:bg-fg/[0.04]">
              {to ? <Link to={to(d)} className="block">{row}</Link> : row}
            </li>
          )
        })}
      </ul>
      {t.node}
      <SrTable caption={caption} rows={data} fmt={fmt} />
    </div>
  )
}

/** Một thanh chia đoạn (phần trên tổng) + chú giải kèm số và %. Tối đa 5 hạng mục, phần còn lại gộp "Khác". */
export function Segments({ data, caption, unit = "" }: { data: Datum[]; caption: string; unit?: string }) {
  const t = useTip()
  const sorted = [...data].filter((d) => d.value > 0)
  const shown = sorted.length > 5 ? [...sorted.slice(0, 4), { key: "_other", label: "Khác", value: sorted.slice(4).reduce((s, d) => s + d.value, 0) }] : sorted
  const total = shown.reduce((s, d) => s + d.value, 0)
  if (!total) return <p className="text-sm text-muted">Chưa có dữ liệu.</p>
  const pct = (v: number) => `${Math.round((v / total) * 100)}%`
  return (
    <div data-viz className="relative">
      <div className="mb-3 flex items-baseline gap-2" aria-hidden="true"><span className="text-3xl font-bold tracking-tight tabular-nums">{total}</span><span className="text-sm text-muted">{unit || "tổng"}</span></div>
      <div className="flex h-4 gap-[2px] overflow-hidden rounded-[4px]" aria-hidden="true">
        {shown.map((d, i) => (
          <div key={d.key} className="h-full transition-[flex-grow] duration-700 hover:brightness-110" style={{ flexGrow: d.value, flexBasis: 0, background: `var(--viz-${i + 1})` }}
            onMouseMove={(e) => t.show(e, <><b>{d.label}</b> · {d.value}{unit ? ` ${unit}` : ""} ({pct(d.value)})</>)} onMouseLeave={t.hide} />
        ))}
      </div>
      <ul className="mt-4 divide-y divide-line text-sm" aria-hidden="true">
        {shown.map((d, i) => (
          <li key={d.key} className="flex items-center gap-2.5 py-2">
            <i className="h-2.5 w-2.5 shrink-0 rounded-[3px]" style={{ background: `var(--viz-${i + 1})` }} />
            <span className="min-w-0 flex-1 truncate">{d.label}</span>
            <span className="w-10 text-right text-xs text-muted tabular-nums">{pct(d.value)}</span>
            <span className="w-8 text-right font-semibold tabular-nums">{d.value}</span>
          </li>
        ))}
      </ul>
      {t.node}
      <SrTable caption={caption} rows={shown} fmt={(v) => `${v}${unit ? ` ${unit}` : ""} (${pct(v)})`} />
    </div>
  )
}
