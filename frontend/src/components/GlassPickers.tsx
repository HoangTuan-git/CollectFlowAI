// Dropdown + chọn ngày dạng KÍNH cho toàn hệ thống, KHÔNG phải sửa từng trang.
// Popup gốc của <select> và lịch của <input type="date"> do hệ điều hành vẽ ⇒ CSS không chạm được. Component này gắn một lần
// ở gốc app, bắt thao tác chuột/bàn phím mở popup ở tầng document, chặn popup gốc và hiện popover kính thay vào.
// Chọn xong: đặt giá trị bằng setter gốc của phần tử + phát sự kiện ("change" cho select, "input"+"change" cho date)
// ⇒ onChange của React ở từng trang chạy như cũ.
// - Chạm tay (điện thoại/tablet): giữ bộ chọn gốc của máy (dễ dùng hơn) — chỉ thay khi dùng chuột/bút hoặc bàn phím.
// - <select multiple> / size > 1: không đụng.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"

type Open =
  | { kind: "select"; el: HTMLSelectElement; hi: number }
  | { kind: "date"; el: HTMLInputElement; view: { y: number; m: number } }

const isSelect = (t: EventTarget | null): t is HTMLSelectElement =>
  t instanceof HTMLSelectElement && !t.multiple && t.size <= 1 && !t.disabled
const isDate = (t: EventTarget | null): t is HTMLInputElement =>
  t instanceof HTMLInputElement && t.type === "date" && !t.disabled && !t.readOnly

function setNative(el: HTMLSelectElement | HTMLInputElement, v: string) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, v)
  if (el instanceof HTMLInputElement) el.dispatchEvent(new Event("input", { bubbles: true }))
  el.dispatchEvent(new Event("change", { bubbles: true }))
}

const pad = (n: number) => String(n).padStart(2, "0")
const iso = (y: number, m: number, d: number) => `${y}-${pad(m + 1)}-${pad(d)}`
const parse = (v: string) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v); return m ? { y: +m[1], m: +m[2] - 1, d: +m[3] } : null }
const WD = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

export default function GlassPickers() {
  const [open, setOpen] = useState<Open | null>(null)
  const [pos, setPos] = useState<{ left: number; top: number; width: number; up: boolean } | null>(null)
  const pop = useRef<HTMLDivElement>(null)
  const lastPtr = useRef<string>("mouse")
  const openRef = useRef<Open | null>(null)
  openRef.current = open
  const close = useCallback((refocus = true) => { setOpen((o) => { if (o && refocus) o.el.focus({ preventScroll: true }); return null }) }, [])

  const openFor = useCallback((el: HTMLSelectElement | HTMLInputElement) => {
    if (el instanceof HTMLSelectElement) setOpen({ kind: "select", el, hi: Math.max(0, el.selectedIndex) })
    else {
      const p = parse(el.value), now = new Date()
      setOpen({ kind: "date", el, view: p ? { y: p.y, m: p.m } : { y: now.getFullYear(), m: now.getMonth() } })
    }
  }, [])

  // bắt mở popup ở tầng document
  useEffect(() => {
    const onPtr = (e: PointerEvent) => { lastPtr.current = e.pointerType }
    const onDown = (e: MouseEvent) => {
      if (e.button !== 0 || lastPtr.current === "touch") return
      const t = e.target
      if (isSelect(t)) { e.preventDefault(); t.focus(); if (openRef.current?.el === t) setOpen(null); else openFor(t) }
      else if (isDate(t)) { openFor(t) } // không chặn: vẫn gõ từng phần ngày/tháng/năm được
      else if (pop.current && !pop.current.contains(t as Node)) close(false)
    }
    const onKey = (e: KeyboardEvent) => {
      const t = e.target
      if (isSelect(t) && (e.key === "Enter" || e.key === " " || (e.altKey && e.key === "ArrowDown"))) { e.preventDefault(); openFor(t) }
      else if (isDate(t) && (e.key === " " && !e.ctrlKey || (e.altKey && e.key === "ArrowDown"))) { e.preventDefault(); openFor(t) }
    }
    document.addEventListener("pointerdown", onPtr, true)
    document.addEventListener("mousedown", onDown, true)
    document.addEventListener("keydown", onKey, true)
    return () => { document.removeEventListener("pointerdown", onPtr, true); document.removeEventListener("mousedown", onDown, true); document.removeEventListener("keydown", onKey, true) }
  }, [openFor, close])

  // vị trí: dưới ô, không đủ chỗ thì lật lên; bám theo khi cuộn/đổi cỡ
  useLayoutEffect(() => {
    if (!open) { setPos(null); return }
    let id = 0
    const place = () => {
      id = 0
      const r = open.el.getBoundingClientRect()
      if (r.bottom < 0 || r.top > window.innerHeight) { close(false); return }
      const h = pop.current?.offsetHeight ?? 280
      const up = r.bottom + 6 + h > window.innerHeight && r.top - 6 - h > 0
      const width = open.kind === "date" ? 288 : Math.max(r.width, 180)
      const left = Math.min(Math.max(8, r.left), window.innerWidth - width - 8)
      setPos({ left, top: up ? r.top - 6 - h : r.bottom + 6, width, up })
    }
    place()
    const on = () => { if (!id) id = requestAnimationFrame(place) }
    window.addEventListener("scroll", on, true)
    window.addEventListener("resize", on)
    return () => { window.removeEventListener("scroll", on, true); window.removeEventListener("resize", on); cancelAnimationFrame(id) }
  }, [open, close])

  // bàn phím trong popover
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); close(); return }
      if (open.kind !== "select") return
      const opts = [...open.el.options]
      const step = (d: number) => { let i = open.hi; do { i = Math.min(opts.length - 1, Math.max(0, i + d)) } while (opts[i]?.disabled && i > 0 && i < opts.length - 1); setOpen({ ...open, hi: i }) }
      if (e.key === "ArrowDown") { e.preventDefault(); step(1) }
      else if (e.key === "ArrowUp") { e.preventDefault(); step(-1) }
      else if (e.key === "Home") { e.preventDefault(); setOpen({ ...open, hi: 0 }) }
      else if (e.key === "End") { e.preventDefault(); setOpen({ ...open, hi: opts.length - 1 }) }
      else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); const o = opts[open.hi]; if (o && !o.disabled) setNative(open.el, o.value); close() }
      else if (e.key === "Tab") close(false)
    }
    document.addEventListener("keydown", onKey, true)
    return () => document.removeEventListener("keydown", onKey, true)
  }, [open, close])

  useEffect(() => { pop.current?.querySelector<HTMLElement>("[data-hi='1']")?.scrollIntoView({ block: "nearest" }) }, [open])

  if (!open) return null
  const style = { left: pos?.left ?? -9999, top: pos?.top ?? -9999, width: pos?.width, visibility: pos ? "visible" : "hidden" } as const

  if (open.kind === "select") {
    const opts = [...open.el.options]
    return createPortal(
      <div ref={pop} className={`glass-pop ${pos?.up ? "up" : ""}`} style={style} role="listbox" aria-label={open.el.getAttribute("aria-label") ?? undefined}>
        {opts.map((o, i) => (
          <button key={`${o.value}-${i}`} type="button" role="option" aria-selected={o.selected} disabled={o.disabled} data-hi={i === open.hi ? "1" : undefined}
            className={`glass-opt ${o.selected ? "on" : ""} ${i === open.hi ? "hi" : ""}`}
            onMouseEnter={() => setOpen({ ...open, hi: i })} onClick={() => { setNative(open.el, o.value); close() }}>
            <span className="truncate">{o.label}</span>
            {o.selected && <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg>}
          </button>
        ))}
      </div>,
      document.body,
    )
  }

  // ---------- lịch ----------
  const { y, m } = open.view
  const cur = parse(open.el.value)
  const t = new Date(), today = iso(t.getFullYear(), t.getMonth(), t.getDate())
  const min = open.el.min || "", max = open.el.max || ""
  const first = (new Date(y, m, 1).getDay() + 6) % 7 // thứ Hai = 0
  const days = new Date(y, m + 1, 0).getDate()
  const cells: (number | null)[] = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)]
  while (cells.length % 7) cells.push(null)
  const go = (d: number) => { const nm = m + d; setOpen({ ...open, view: { y: y + Math.floor(nm / 12), m: ((nm % 12) + 12) % 12 } }) }
  const pick = (v: string) => { setNative(open.el, v); close() }
  return createPortal(
    <div ref={pop} className={`glass-pop glass-cal ${pos?.up ? "up" : ""}`} style={style} role="dialog" aria-label="Chọn ngày">
      <div className="cal-head">
        <button type="button" onClick={() => go(-1)} aria-label="Tháng trước">‹</button>
        <b>Tháng {m + 1}, {y}</b>
        <button type="button" onClick={() => go(1)} aria-label="Tháng sau">›</button>
      </div>
      <div className="cal-grid">
        {WD.map((w) => <span key={w} className="cal-wd">{w}</span>)}
        {cells.map((d, i) => {
          if (!d) return <span key={`e${i}`} />
          const v = iso(y, m, d)
          const off = (!!min && v < min) || (!!max && v > max)
          const on = cur && cur.y === y && cur.m === m && cur.d === d
          return <button key={v} type="button" disabled={off} onClick={() => pick(v)} className={`cal-day ${on ? "on" : ""} ${v === today ? "today" : ""}`}>{d}</button>
        })}
      </div>
      <div className="cal-foot">
        <button type="button" onClick={() => { setNative(open.el, ""); close() }}>Xoá</button>
        <button type="button" onClick={() => pick(today)} disabled={(!!min && today < min) || (!!max && today > max)}>Hôm nay</button>
      </div>
    </div>,
    document.body,
  )
}
