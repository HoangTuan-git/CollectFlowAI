// Chuyển động khi cuộn cho trang chủ (tham khảo Foresee): cuộn mượt Lenis, hiện dần .rv, đếm số,
// tiến độ cuộn qua section ghim. Không GSAP; chỉ IntersectionObserver + một vòng rAF khi cuộn.
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react"
import Lenis from "lenis"

const MQ = "(prefers-reduced-motion: reduce)"
const osReduced = () => window.matchMedia(MQ).matches
export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const ease = (t: number) => 1 - Math.pow(1 - t, 3)

let lenisRef: Lenis | null = null

/**
 * Chế độ chuyển động của trang chủ, đặt ở `<html data-motion>`:
 * - "full": đủ cả (Lenis, trượt lên, nghiêng 3D, thẻ lơ lửng).
 * - "soft": cho máy bật "giảm chuyển động" (Windows tắt Animation effects…): vẫn hiện dần, đếm số, màn hình sản phẩm
 *   "diễn" tại chỗ; bỏ cuộn mượt chiếm bánh xe, nghiêng 3D, rung, chuyển động lặp vô hạn có dịch chuyển.
 * Mặc định theo hệ điều hành; người xem tự chọn ở footer (lưu localStorage, chỉ là tiện ích theo trình duyệt).
 */
export type MotionMode = "full" | "soft"
const KEY = "glauxflow.motion"
const readPref = (): MotionMode | null => {
  try { const v = localStorage.getItem(KEY); return v === "full" || v === "soft" ? v : null } catch { return null }
}

export function useMotionMode() {
  const [pref, setPref] = useState<MotionMode | null>(readPref)
  const [os, setOs] = useState(osReduced)
  useEffect(() => {
    const mq = window.matchMedia(MQ)
    const on = () => setOs(mq.matches)
    mq.addEventListener("change", on)
    return () => mq.removeEventListener("change", on)
  }, [])
  const mode: MotionMode = pref ?? (os ? "soft" : "full")
  // layout effect: gắn trước khung vẽ đầu tiên, máy "soft" không loé bản nghiêng 3D
  useLayoutEffect(() => {
    const html = document.documentElement
    html.dataset.motion = mode
    return () => { delete html.dataset.motion }
  }, [mode])
  const choose = (m: MotionMode) => { setPref(m); try { localStorage.setItem(KEY, m) } catch { /* trình duyệt chặn lưu: vẫn đổi trong phiên */ } }
  return { mode, choose, os }
}

/** Cuộn mượt cho cả trang trong lúc component sống (chỉ ở chế độ "full"). */
export function useLenis(enabled = true) {
  useEffect(() => {
    if (!enabled) return
    const lenis = new Lenis({ lerp: 0.085, smoothWheel: true, wheelMultiplier: 0.9, touchMultiplier: 1.4 })
    lenisRef = lenis
    let id = 0
    const raf = (t: number) => { lenis.raf(t); id = requestAnimationFrame(raf) }
    id = requestAnimationFrame(raf)
    return () => { cancelAnimationFrame(id); lenis.destroy(); lenisRef = null }
  }, [enabled])
}

/** Cuộn tới một phần tử (qua Lenis nếu đang bật). */
export function scrollToId(id: string) {
  const el = document.getElementById(id)
  if (!el) return
  if (lenisRef) lenisRef.scrollTo(el, { offset: -24, duration: 1.2 })
  else el.scrollIntoView({ behavior: document.documentElement.dataset.motion === "soft" ? "auto" : "smooth", block: "start" })
}

/** Mọi phần tử .rv trong root: hiện khi lọt 25% vào màn hình; anh em lệch nhịp 80ms. Kiểu hiện (trượt hay chỉ mờ) do CSS theo data-motion. */
export function useReveal(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const els = [...(root.current?.querySelectorAll<HTMLElement>(".rv") ?? [])]
    els.forEach((el) => {
      const i = el.parentElement ? [...el.parentElement.children].filter((c) => c.classList.contains("rv")).indexOf(el) : 0
      if (i > 0) el.style.transitionDelay = `${Math.min(i, 5) * 80}ms`
    })
    if (!("IntersectionObserver" in window)) { els.forEach((el) => el.classList.add("in")); return }
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return
      e.target.classList.add("in")
      io.unobserve(e.target)
    }), { threshold: 0.25 })
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [root])
}

/** Số đếm từ 0 lên khi lọt vào màn hình. */
export function useCountUp(target: number, dur = 1400) {
  const ref = useRef<HTMLSpanElement>(null)
  // đếm số không dịch chuyển gì trên màn hình ⇒ giữ ở cả hai chế độ
  const [v, setV] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let id = 0
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return
      io.disconnect()
      const t0 = performance.now()
      const tick = (now: number) => {
        const k = clamp((now - t0) / dur)
        setV(Math.round(target * ease(k)))
        if (k < 1) id = requestAnimationFrame(tick)
      }
      id = requestAnimationFrame(tick)
    }, { threshold: 0.5 })
    io.observe(el)
    return () => { io.disconnect(); cancelAnimationFrame(id) }
  }, [target, dur])
  return { ref, v }
}

/**
 * Tiến độ cuộn 0..1 của một phần tử: với section ghim (cao hơn màn hình) là quãng đã cuộn qua phần ghim;
 * với phần tử thường là quãng nó đi từ đáy lên giữa màn hình. Gọi `onP` mỗi khung có cuộn, không render lại.
 */
export function useScrollProgress(ref: RefObject<HTMLElement | null>, onP: (p: number) => void, mode: "pin" | "enter" = "pin") {
  const cb = useRef(onP)
  cb.current = onP
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let id = 0
    const calc = () => {
      id = 0
      const r = el.getBoundingClientRect()
      const vh = window.innerHeight
      const p = mode === "pin"
        ? clamp(-r.top / Math.max(1, r.height - vh))
        : clamp((vh - r.top) / (vh * 0.6 + Math.min(r.height, vh) * 0.4))
      cb.current(p)
    }
    const on = () => { if (!id) id = requestAnimationFrame(calc) }
    calc()
    window.addEventListener("scroll", on, { passive: true })
    window.addEventListener("resize", on)
    return () => { window.removeEventListener("scroll", on); window.removeEventListener("resize", on); cancelAnimationFrame(id) }
  }, [ref, mode])
}

/** Thanh điều hướng: ẩn khi cuộn xuống, hiện lại khi cuộn lên; đặc hơn khi đã qua hero. */
export function useNavHide() {
  const [hide, setHide] = useState(false)
  const [solid, setSolid] = useState(false)
  useEffect(() => {
    let last = window.scrollY
    const on = () => {
      const y = window.scrollY
      if (y < 120) setHide(false)
      else if (y > last + 2) setHide(true)
      else if (y < last - 2) setHide(false)
      setSolid(y > 640)
      last = y
    }
    window.addEventListener("scroll", on, { passive: true })
    return () => window.removeEventListener("scroll", on)
  }, [])
  return { hide, solid }
}
