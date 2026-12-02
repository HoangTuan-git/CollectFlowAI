// Thanh cuộn toàn hệ thống (CSS ở index.css, khối "Thanh cuộn ẩn"):
// 1) TRANG: thanh gốc của trình duyệt bị ẩn hẳn (nó luôn chiếm một dải bên phải; Chrome đã bỏ `overflow: overlay`).
//    Thay bằng thanh NỔI tự vẽ (#page-sb) đè lên nội dung, không chiếm chỗ; hiện khi đang cuộn hoặc chuột sát mép phải,
//    kéo được; trang không đủ dài thì không hiện.
// 2) VÙNG CUỘN CON (menu, ngăn kéo, bảng…): thanh mảnh trong suốt, hiện khi đang cuộn (.is-scrolling) hoặc rê chuột vào.
const timers = new WeakMap<Element, number>()
const EDGE = 16 // px tính từ mép phải: chuột vào vùng này thì hiện thanh cuộn trang
type LenisLike = { scrollTo: (y: number, o?: { immediate?: boolean; duration?: number }) => void }
// trang chủ dùng Lenis (cuộn mượt): cuộn bằng window.scrollTo sẽ bị Lenis kéo ngược ⇒ giật; có Lenis thì đi qua nó
const scrollPage = (y: number, smooth = false) => {
  const l = (window as unknown as { __gfLenis?: LenisLike }).__gfLenis
  if (l) l.scrollTo(y, smooth ? { duration: 0.6 } : { immediate: true })
  else window.scrollTo({ top: y, behavior: smooth ? "smooth" : "auto" })
}

export function installScrollbars() {
  const root = document.documentElement
  const bar = document.createElement("div")
  bar.id = "page-sb"
  bar.setAttribute("aria-hidden", "true")
  const thumb = document.createElement("div")
  bar.appendChild(thumb)
  document.body.appendChild(bar)

  let raf = 0, hideT = 0, near = false, drag: { y: number; top: number } | null = null
  const metrics = () => {
    const vh = window.innerHeight, docH = root.scrollHeight
    const th = Math.max(36, (vh * vh) / Math.max(docH, 1))
    const max = docH - vh
    return { vh, docH, th, max, top: max > 0 ? (window.scrollY / max) * (vh - 8 - th) : 0 }
  }
  const paint = () => {
    raf = 0
    const m = metrics()
    bar.classList.toggle("none", m.max <= 1)
    thumb.style.height = `${m.th}px`
    thumb.style.transform = `translateY(${m.top}px)`
  }
  const schedule = () => { if (!raf) raf = requestAnimationFrame(paint) }
  const show = (ms = 900) => {
    bar.classList.add("on")
    window.clearTimeout(hideT)
    if (!near && !drag) hideT = window.setTimeout(() => bar.classList.remove("on"), ms)
  }

  document.addEventListener("scroll", (e) => {
    if (e.target === document) { schedule(); show(); return }
    const el = e.target as Element
    if (!(el instanceof Element)) return
    el.classList.add("is-scrolling")
    window.clearTimeout(timers.get(el))
    timers.set(el, window.setTimeout(() => el.classList.remove("is-scrolling"), 900))
  }, { capture: true, passive: true })
  window.addEventListener("resize", schedule)
  new ResizeObserver(schedule).observe(document.body)

  window.addEventListener("pointermove", (e) => {
    if (drag) {
      const m = metrics()
      const ratio = m.max / Math.max(1, m.vh - 8 - m.th)
      scrollPage(Math.min(m.max, Math.max(0, drag.top + (e.clientY - drag.y) * ratio)))
      return
    }
    const n = e.pointerType === "mouse" && e.clientX >= window.innerWidth - EDGE
    if (n !== near) { near = n; bar.classList.toggle("near", n); if (n) show(); else show(600) }
  }, { passive: true })
  thumb.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return
    e.preventDefault(); e.stopPropagation()
    drag = { y: e.clientY, top: window.scrollY }
    bar.classList.add("drag", "on")
    root.classList.add("sb-dragging") // con trỏ "nắm" trên toàn trang + không bôi đen chữ khi kéo lệch khỏi thanh
    thumb.setPointerCapture(e.pointerId)
  })
  // bấm vào rãnh (ngoài núm) ⇒ nhảy một trang về phía đó
  bar.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target === thumb) return
    e.preventDefault()
    const r = thumb.getBoundingClientRect()
    scrollPage(window.scrollY + (e.clientY < r.top ? -1 : 1) * window.innerHeight * 0.9, true)
  })
  const endDrag = () => { if (!drag) return; drag = null; bar.classList.remove("drag"); root.classList.remove("sb-dragging"); show(600) }
  thumb.addEventListener("pointerup", endDrag)
  thumb.addEventListener("pointercancel", endDrag)
  schedule()
}
