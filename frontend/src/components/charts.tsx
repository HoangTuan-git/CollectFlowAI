// Biểu đồ nhẹ cho trang Tổng quan (HTML/SVG thuần, không thêm thư viện). Theo skill dataviz:
// - một chuỗi ⇒ một màu (accent), không chú giải; nhiều hạng mục ⇒ màu phân loại theo THỨ TỰ CỐ ĐỊNH (--viz-1..5),
//   đã chạy validate_palette (sáng: đạt, cảnh báo tương phản ⇒ luôn có chú giải kèm số; tối trên #1b1f25: đạt hết).
// - thanh mảnh, đầu bo 4px neo ở đường gốc, khe 2px giữa các đoạn; chữ dùng màu chữ, không dùng màu chuỗi.
// - rê chuột ⇒ tooltip từng thanh; mỗi biểu đồ có bảng ẩn cho trình đọc màn hình.
import { useEffect, useState, type MouseEvent, type ReactNode } from "react"
import { Link } from "react-router-dom"

/**
 * Hiệu ứng "chạy" khi biểu đồ/số vừa hiện: trả về k từ 0 → 1 (ease-out) trong `dur` ms, bắt đầu sau `delay` ms.
 * Máy bật giảm chuyển động ⇒ k = 1 ngay. Chỉ dùng cho TRÌNH BÀY: số thật luôn là giá trị đích (bảng ẩn đọc số đích).
 */
export function useTween(dur = 900, delay = 0) {
  const reduce = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  const [k, setK] = useState(reduce ? 1 : 0)
  useEffect(() => {
    if (reduce) return
    let id = 0
    const t0 = performance.now() + delay
    const tick = (now: number) => {
      const u = Math.min(1, Math.max(0, (now - t0) / dur))
      setK(1 - Math.pow(1 - u, 3))
      if (u < 1) id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [dur, delay, reduce])
  return k
}
/** Số đếm lên tới `value` (hiển thị theo `fmt`). */
export function CountUp({ value, fmt = (v) => String(Math.round(v)), dur = 1100, delay = 0 }: { value: number; fmt?: (v: number) => string; dur?: number; delay?: number }) {
  const k = useTween(dur, delay)
  return <span aria-label={fmt(value)}><span aria-hidden="true">{fmt(value * k)}</span></span>
}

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
    // sr-only đặt ở DIV bọc, KHÔNG đặt trên <table>: bảng bỏ qua height 1px/overflow hidden nên vẫn cao đủ các dòng,
    // thò xuống dưới và kéo dài vùng cuộn của trang (lỗi 03/12: Tổng quan cuộn thừa ~200 px dưới đáy).
    <div className="sr-only">
      <table>
        <caption>{caption}</caption>
        <tbody>{rows.map((r) => <tr key={r.key}><th scope="row">{r.label}</th><td>{fmt(r.value)}</td></tr>)}</tbody>
      </table>
    </div>
  )
}

/** Cột đứng, một chuỗi (vd. dư nợ theo tuổi nợ). Nhãn giá trị trên đầu cột (ít cột ⇒ ghi hết vẫn gọn). */
export function Columns({ data, fmt, short, caption, height = 180 }: { data: Datum[]; fmt: (v: number) => string; short: (v: number) => string; caption: string; height?: number }) {
  const t = useTip()
  const k = useTween(1000, 150)
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <div data-viz className="relative">
      <div className="flex items-end gap-3 border-b border-line px-1" style={{ height }} aria-hidden="true">
        {data.map((d) => (
          <div key={d.key} className="flex h-full flex-1 flex-col items-center justify-end"
            onMouseMove={(e) => t.show(e, <><b>{d.label}</b> · {fmt(d.value)}{d.hint ? <span className="text-muted"> · {d.hint}</span> : null}</>)} onMouseLeave={t.hide}>
            <span className="mb-1 text-xs font-semibold text-fg" style={{ opacity: Math.min(1, k * 2) }}>{d.value ? short(d.value * k) : "0"}</span>
            <div className="viz-col w-full max-w-14 rounded-t-[4px] bg-accent hover:brightness-110" style={{ height: `${(d.value / max) * (height - 26) * k}px`, minHeight: d.value ? 3 : 0 }} />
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
  const k = useTween(1000, 250)
  const max = Math.max(1, ...data.map((d) => d.value))
  if (!data.length) return <p className="text-sm text-muted">Chưa có dữ liệu.</p>
  return (
    <div data-viz className="relative">
      <ul className="space-y-2.5" aria-hidden="true">
        {data.map((d) => {
          const row = (
            <>
              <div className="mb-1 flex justify-between gap-3 text-sm"><span className="truncate">{d.label}</span><span className="shrink-0 font-semibold tabular-nums">{fmt(d.value * k)}</span></div>
              <div className="h-2 rounded-[4px] bg-fg/[0.06]"><div className="h-2 rounded-[4px] bg-accent" style={{ width: `${(d.value / max) * 100 * k}%` }} /></div>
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

/**
 * Vành khuyên (SVG thuần, không hook) — dùng chung cho trang Tổng quan và bản thu nhỏ ở trang chủ.
 * Cung vẽ bằng stroke-dasharray trên vòng tròn, khe 2 đơn vị giữa các cung (dataviz: khe 2px giữa các phần), bắt đầu ở 12 giờ.
 */
export function DonutSvg({ values, rest = 0, active = -1, size = 150, thick = 16, onHover, children }: {
  values: number[]; /** phần chưa quét (hiệu ứng), không vẽ */ rest?: number; active?: number; size?: number; thick?: number; onHover?: (i: number) => void; children?: ReactNode
}) {
  const total = values.reduce((a, b) => a + b, 0) + rest || 1
  const r = 50 - thick / 2 - 2, C = 2 * Math.PI * r, gap = values.filter((v) => v > 0).length > 1 ? 2 : 0
  let acc = 0
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle cx="50" cy="50" r={r} fill="none" stroke="currentColor" strokeOpacity="0.06" strokeWidth={thick} />
        {values.map((v, i) => {
          const len = (v / total) * C, off = acc
          acc += len
          if (v <= 0) return null
          return (
            <circle key={i} cx="50" cy="50" r={r} fill="none" stroke={`var(--viz-${i + 1})`} strokeWidth={active === i ? thick + 4 : thick}
              strokeDasharray={`${Math.max(len - gap, 0.5)} ${C}`} strokeDashoffset={-off} className="transition-[stroke-width,opacity] duration-200"
              style={{ opacity: active >= 0 && active !== i ? 0.45 : 1, cursor: onHover ? "pointer" : undefined }}
              onMouseEnter={onHover && (() => onHover(i))} onMouseLeave={onHover && (() => onHover(-1))} />
          )
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">{children}</div>
    </div>
  )
}

/** Biểu đồ tròn (vành khuyên) phần-trên-tổng + chú giải kèm % và số; rê vào cung hoặc dòng chú giải ⇒ tâm hiện mục đó. Tối đa 5 mục, còn lại gộp "Khác". */
export function Donut({ data, caption, unit = "" }: { data: Datum[]; caption: string; unit?: string }) {
  const [hi, setHi] = useState(-1)
  const k = useTween(1100, 200)
  const sorted = [...data].filter((d) => d.value > 0)
  const shown = sorted.length > 5 ? [...sorted.slice(0, 4), { key: "_other", label: "Khác", value: sorted.slice(4).reduce((s, d) => s + d.value, 0) }] : sorted
  const total = shown.reduce((s, d) => s + d.value, 0)
  if (!total) return <p className="text-sm text-muted">Chưa có dữ liệu.</p>
  const pct = (v: number) => `${Math.round((v / total) * 100)}%`
  const cur = hi >= 0 ? shown[hi] : null
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <DonutSvg values={shown.map((d) => d.value * k)} rest={total * (1 - k)} active={hi} onHover={k < 1 ? undefined : setHi} size={156}>
        <div aria-hidden="true">
          <div className="text-3xl font-bold tracking-tight tabular-nums">{cur ? cur.value : Math.round(total * k)}</div>
          <div className="max-w-[92px] truncate text-xs text-muted">{cur ? `${cur.label} · ${pct(cur.value)}` : unit || "tổng"}</div>
        </div>
      </DonutSvg>
      <ul className="w-full min-w-0 flex-1 divide-y divide-line text-sm" aria-hidden="true">
        {shown.map((d, i) => (
          <li key={d.key} onMouseEnter={() => setHi(i)} onMouseLeave={() => setHi(-1)}
            className={`flex cursor-default items-center gap-2.5 rounded-md px-1 py-2 transition ${hi === i ? "bg-fg/[0.05]" : ""}`}>
            <i className="h-2.5 w-2.5 shrink-0 rounded-[3px]" style={{ background: `var(--viz-${i + 1})` }} />
            <span className="min-w-0 flex-1 truncate">{d.label}</span>
            <span className="w-10 text-right text-xs text-muted tabular-nums">{pct(d.value)}</span>
            <span className="w-7 text-right font-semibold tabular-nums">{d.value}</span>
          </li>
        ))}
      </ul>
      <SrTable caption={caption} rows={shown} fmt={(v) => `${v}${unit ? ` ${unit}` : ""} (${pct(v)})`} />
    </div>
  )
}
