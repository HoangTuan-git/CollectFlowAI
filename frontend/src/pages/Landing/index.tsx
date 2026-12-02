// Trang chủ khi chưa đăng nhập: giới thiệu hệ thống + ô đăng nhập ngay ở hero.
// Bố cục: Figma MOMO-CONTEST (web 1:1249, mobile 1:1801) · chuyển động: Foresee · footer: Hebbia.
import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"
import Logo from "@/components/Logo"
import Hero from "./Hero"
import { Cta, Faq, Features, Footer, Guarantees, Pains, Roles, Stats } from "./Sections"
import { scrollToId, useLenis, useMotionMode, useNavHide, useReveal } from "./motion"
import "./landing.css"
import "./landing-v2.css"

const LINKS = [
  { id: "features", t: "Tính năng" },
  { id: "roles", t: "Dành cho ai" },
  { id: "guard", t: "An toàn tiền" },
  { id: "faq", t: "Hỏi đáp" },
]

export default function Landing() {
  const root = useRef<HTMLDivElement>(null)
  const [menu, setMenu] = useState(false)
  const { solid } = useNavHide()
  const motion = useMotionMode()
  useLenis(motion.mode === "full")
  useReveal(root)
  // trang chủ luôn tối: thanh địa chỉ / thanh cuộn của trình duyệt theo nền tối
  useEffect(() => {
    const prev = document.documentElement.style.colorScheme
    document.documentElement.style.colorScheme = "dark"
    document.title = "GlauxFlow · Thu hồi công nợ B2B có căn cứ"
    return () => { document.documentElement.style.colorScheme = prev; document.title = "GlauxFlow" }
  }, [])
  const go = (id: string) => { setMenu(false); scrollToId(id) }

  return (
    <div className="lp" ref={root}>
      {/* menu luôn ghim trên cùng (không ẩn khi cuộn xuống) */}
      <nav className={`lp-nav ${solid ? "solid" : ""}`} aria-label="Điều hướng trang chủ">
        <button type="button" className="lp-brand" style={{ background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0 }} onClick={() => go("top")} aria-label="GlauxFlow, về đầu trang">
          <Logo tone="dark" height={24} />
        </button>
        <div className="lp-links">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <Link to="/login" className="btn-pill btn-light" onClick={() => setMenu(false)}>Đăng nhập</Link>
          <button type="button" className="lp-menu" aria-label={menu ? "Đóng menu" : "Mở menu"} aria-expanded={menu} onClick={() => setMenu(!menu)}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">{menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
          </button>
        </div>
      </nav>
      {menu && <div className="lp-sheet">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}</div>}

      <main>
        <Hero />
        <Pains />
        <Features />
        <Roles />
        <Guarantees />
        <Stats />
        <Faq />
        <Cta />
      </main>
      <Footer motion={motion.mode} onMotion={motion.choose} />
    </div>
  )
}
