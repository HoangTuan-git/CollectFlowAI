// Thanh cuộn ẩn toàn hệ thống (CSS ở index.css, khối "Thanh cuộn ẩn"):
// - phần tử đang cuộn ⇒ gắn .is-scrolling ~900ms (cuộn trang ⇒ gắn lên <html>)
// - chuột sát mép phải cửa sổ (vùng thanh cuộn của trang) ⇒ <html>.sb-near
// Phần tử con cuộn riêng thì hiện khi rê chuột vào chính nó (CSS :hover), không cần JS.
const timers = new WeakMap<Element, number>()

export function installScrollbars() {
  const root = document.documentElement
  document.addEventListener("scroll", (e) => {
    const el = e.target === document ? root : (e.target as Element)
    if (!(el instanceof Element)) return
    el.classList.add("is-scrolling")
    window.clearTimeout(timers.get(el))
    timers.set(el, window.setTimeout(() => el.classList.remove("is-scrolling"), 900))
  }, { capture: true, passive: true })
  let near = false
  window.addEventListener("pointermove", (e) => {
    const n = e.pointerType === "mouse" && e.clientX >= root.clientWidth - 14 && e.clientX <= window.innerWidth
    if (n !== near) { near = n; root.classList.toggle("sb-near", n) }
  }, { passive: true })
}
