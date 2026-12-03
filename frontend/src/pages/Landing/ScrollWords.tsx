import { useEffect, useRef } from "react"

// Chữ sáng dần theo cuộn (kiểu foresee): mỗi từ bắt đầu mờ, khi khối đi từ ~90% xuống ~40% chiều cao màn hình
// các từ lần lượt đậm lên trái → phải theo đúng tiến độ cuộn; cuộn ngược thì mờ lại.
// Giữ cách ngắt dòng của cum(): dấu cách KHÔNG ngắt (U+00A0) giữa hai từ vẫn là U+00A0 ⇒ không xuống dòng giữa cụm.
// Chế độ chuyển động "Nhẹ" (html[data-motion=soft]) ⇒ hiện đủ màu, không chạy.
const DIM = 0.18

export default function ScrollWords({ lines, className = "", as: Tag = "p" }: {
  lines: { text: string; cls?: string }[]; className?: string; as?: "p" | "div"
}) {
  const root = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = root.current
    if (!el) return
    const words = [...el.querySelectorAll<HTMLSpanElement>("[data-w]")]
    const n = words.length
    let id = 0
    const paint = () => {
      id = 0
      if (document.documentElement.dataset.motion === "soft") { words.forEach((w) => { w.style.opacity = "1" }); return }
      const r = el.getBoundingClientRect(), vh = window.innerHeight
      const p = Math.min(1, Math.max(0, (vh * 0.9 - r.top) / (vh * 0.5)))
      words.forEach((w, i) => {
        const k = Math.min(1, Math.max(0, p * (n + 2) - i - 1)) // ~1 từ đang chuyển cùng lúc
        w.style.opacity = String(DIM + (1 - DIM) * k)
      })
    }
    const on = () => { if (!id) id = requestAnimationFrame(paint) }
    paint()
    window.addEventListener("scroll", on, { passive: true })
    window.addEventListener("resize", on)
    return () => { window.removeEventListener("scroll", on); window.removeEventListener("resize", on); cancelAnimationFrame(id) }
  }, [lines])

  return (
    <Tag ref={root as never} className={`scroll-words ${className}`}>
      {lines.map((ln, li) => (
        <span key={li} className={ln.cls}>
          {li > 0 && <br />}
          {ln.text.split(/( | )/).map((tok, i) =>
            tok === " " || tok === " " ? tok : tok ? <span key={i} data-w="" style={{ opacity: DIM, transition: "opacity 0.12s linear" }}>{tok}</span> : null)}
        </span>
      ))}
    </Tag>
  )
}
