// Trang chủ khi chưa đăng nhập: giới thiệu hệ thống + ô đăng nhập ngay ở hero.
// Bố cục: Figma MOMO-CONTEST (web 1:1249, mobile 1:1801) · chuyển động: Foresee · footer: Hebbia.
import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"
import Logo from "@/components/Logo"
import ThemeSwitch from "@/components/ThemeSwitch"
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
  const { hide, solid, bind } = useNavHide(menu)
  const motion = useMotionMode()
  useLenis(motion.mode === "full")
  useReveal(root)
  // sáng/tối theo ThemeContext như toàn hệ thống (color-scheme do index.css đặt theo .dark)
  useEffect(() => {
    document.title = "GlauxFlow · Thu hồi công nợ B2B có căn cứ"
    // tới từ trang khác với #mục (footer trang Về GlauxFlow) ⇒ cuộn tới mục đó sau khi Lenis/bố cục sẵn sàng
    const id = decodeURIComponent(window.location.hash.slice(1))
    if (id) setTimeout(() => scrollToId(id), 120)
    else window.scrollTo(0, 0)
    return () => { document.title = "GlauxFlow" }
  }, [])
  const go = (id: string) => { setMenu(false); scrollToId(id) }

  return (
    <div className="lp" ref={root}>
      {/* menu tự ẩn khi cuộn xuống; cuộn lên hiện ~1,8 s rồi ẩn (useNavHide) */}
      <nav className={`lp-nav ${hide ? "hide" : ""} ${solid ? "solid" : ""}`} aria-label="Điều hướng trang chủ" {...bind}>
        <button type="button" className="lp-brand" style={{ background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0 }} onClick={() => go("top")} aria-label="GlauxFlow, về đầu trang">
          <Logo tone="auto" height={24} />
        </button>
        <div className="lp-links">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}<Link to="/about">Về GlauxFlow</Link></div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <ThemeSwitch className="lp-theme" />
          <Link to="/login" className="btn-pill btn-light" onClick={() => setMenu(false)}>Đăng nhập</Link>
          <button type="button" className="lp-menu" aria-label={menu ? "Đóng menu" : "Mở menu"} aria-expanded={menu} onClick={() => setMenu(!menu)}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">{menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
          </button>
        </div>
      </nav>
      {menu && <div className="lp-sheet">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}<Link to="/about" className="lp-sheet-link" onClick={() => setMenu(false)}>Về GlauxFlow</Link><div className="lp-sheet-theme"><ThemeSwitch /></div></div>}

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
      <Footer />
    </div>
  )
}
