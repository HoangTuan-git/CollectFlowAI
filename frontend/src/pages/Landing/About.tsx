// Trang "Về GlauxFlow" (/about, công khai): câu chuyện từ cái tên — nguồn: bản viết của chủ dự án
// ("câu chuyện từ cái tên GlauxFlow.txt", 02/12). Bản gốc viết "GlauxCheck"; tên hiển thị đã chốt là GlauxFlow nên đổi theo.
// Rà sự thật trước khi đăng (AGENTS: chỉ nói thứ hệ thống ĐANG làm được):
// - "soi bill" = tool chỉ-đọc inspect_receipts + đối chiếu ở case-service; biên lai KHÔNG BAO GIỜ tính là đã thu.
// - "khách kiểm tra yêu cầu là thật" = cổng công khai /verify (mã xác minh in trong tin nhắn).
// - KHÔNG có tính năng tự phát hiện khách chuyển nhầm vào tài khoản giả ⇒ viết là khách TỰ kiểm tra được trước khi chuyển.
// - "Glaux Shield" là tên gọi lớp an toàn trong câu chuyện, không phải một module riêng trong code.
import { useEffect, useRef, useState, type PointerEvent as RPointerEvent } from "react"
import { Link } from "react-router-dom"
import Logo, { LogoMark } from "@/components/Logo"
import { cum } from "@/components/cum"
import ScrollWords from "./ScrollWords"
import ThemeSwitch from "@/components/ThemeSwitch"
import Glaux, { GlauxStill } from "@/components/Glaux"
import { Footer } from "./Sections"
import { scrollToId, spotlight, useLenis, useMotionMode, useNavHide, useReveal } from "./motion"
import "./landing.css"
import "./landing-v2.css"
import "./about.css"

const LINKS = [
  { id: "ten", t: "Nguồn gốc" },
  { id: "van-de", t: "Vấn đề" },
  { id: "cach-lam", t: "Cách làm" },
  { id: "loi-ich", t: "Cho ai" },
]

const SOURCES = [
  { t: "Hợp đồng", d: "phụ lục, điều khoản gia hạn", x: "6%", y: "8%", r: -5 },
  { t: "Hoá đơn", d: "kỳ hạn, số tiền phải thu", x: "58%", y: "0%", r: 4 },
  { t: "Giao dịch", d: "thành công, đang chờ, thất bại", x: "0%", y: "58%", r: 3 },
  { t: "Tin nhắn của khách", d: "“tôi chuyển rồi”, ảnh bill", x: "52%", y: "62%", r: -3 },
]
const MISTAKES = [
  "Đòi một khoản khách đã trả.",
  "Nhắc nợ một khoản đã được gia hạn.",
  "Ghi nhận “đã thu” chỉ vì một tấm ảnh chuyển khoản không ai đối chiếu.",
  "Khách bị kẻ gian giả danh doanh nghiệp lừa chuyển tiền vào một tài khoản lạ.",
]

// Glaux trên trang chỉ tương tác bằng CON TRỎ (chủ dự án chốt 03/12): mắt nhìn theo chuột, đồng xu nghiêng theo chuột.
// Không có bấm-đổi-biểu-cảm / bong bóng thoại. Mỗi màn hình chỉ MỘT Glaux động (docs/10 §9.6).

/** Đồng bạc Athens: Glaux động nhìn theo con trỏ; mặt xu nghiêng 3D + vệt sáng theo vị trí chuột. */
function CoinGlaux() {
  const face = useRef<HTMLDivElement>(null)
  const tilt = (e: RPointerEvent<HTMLDivElement>) => {
    const el = face.current
    if (!el || e.pointerType !== "mouse") return
    const r = el.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5
    el.style.setProperty("--rx", `${(-y * 14).toFixed(2)}deg`)
    el.style.setProperty("--ry", `${(x * 14).toFixed(2)}deg`)
    el.style.setProperty("--gx", `${((x + 0.5) * 100).toFixed(1)}%`)
    el.style.setProperty("--gy", `${((y + 0.5) * 100).toFixed(1)}%`)
  }
  const reset = () => { const el = face.current; if (el) { el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg") } }
  return (
    <figure className="ab-coin rv" aria-label="Đồng bạc Athens có hình con cú">
      <div ref={face} className="ab-coin-face ab-coin-live" onPointerMove={tilt} onPointerLeave={reset}>
        <span className="ab-coin-ring" aria-hidden="true" />
        <span className="ab-coin-glare" aria-hidden="true" />
        <Glaux size={150} state="idle" follow interactive={false} label="Glaux" />
        <b aria-hidden="true">ΑΘΕ</b>
      </div>
      <figcaption>Cú trên mặt đồng bạc Athens: tiền đi cùng trí tuệ.</figcaption>
    </figure>
  )
}

/** Glaux cuối trang: nhìn theo con trỏ. Chỉ thành Glaux ĐỘNG khi lọt vào màn hình, còn lại là ảnh tĩnh
 *  ⇒ không lúc nào có hai Glaux động trên cùng một màn hình (đồng xu ở đầu trang, khối này ở cuối trang). */
function CloseGlaux() {
  const box = useRef<HTMLDivElement>(null)
  const [live, setLive] = useState(false)
  useEffect(() => {
    const el = box.current
    if (!el) return
    const io = new IntersectionObserver(([en]) => setLive(en.isIntersecting), { rootMargin: "80px 0px" })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <div ref={box} className="ab-close-glaux rv">
      {/* 120px như trang đăng nhập: ở 72px mắt chỉ dịch ~0,5px nên nhìn theo chuột gần như không thấy */}
      {live ? <Glaux size={120} state="idle" follow interactive={false} label="Glaux" /> : <GlauxStill expression="idle" size={120} />}
    </div>
  )
}

// Vị trí khi "gom": lưới 2×2 ngay ngắn, chừa khe giữa cho nút; tâm thẻ dùng để vẽ đường nối về giữa (toạ độ %).
const GATHER = [{ x: "0%", y: "7%" }, { x: "56%", y: "7%" }, { x: "0%", y: "69%" }, { x: "56%", y: "69%" }]
const LINK_FROM = [[22, 18], [78, 18], [22, 80], [78, 80]]

/** "Không ai nhìn thấy toàn cảnh": 4 nguồn dữ liệu nằm rải rác trong tối.
 *  Rê chuột ⇒ một quầng sáng đi theo, thẻ nào gần quầng sáng thì rõ lên (cú nhìn trong bóng tối).
 *  Bấm nút giữa ⇒ 4 thẻ dồn về lưới ngay ngắn, có đường nối về giữa = GlauxFlow gom về một hồ sơ; bấm lại ⇒ tản ra. */
function ScatterSources() {
  const box = useRef<HTMLDivElement>(null)
  const cards = useRef<(HTMLDivElement | null)[]>([])
  const [whole, setWhole] = useState(false)
  const light = (e: RPointerEvent<HTMLDivElement>) => {
    const el = box.current
    if (!el || e.pointerType !== "mouse") return
    const r = el.getBoundingClientRect()
    el.style.setProperty("--lx", `${e.clientX - r.left}px`)
    el.style.setProperty("--ly", `${e.clientY - r.top}px`)
    el.classList.add("lit")
    for (const c of cards.current) {
      if (!c) continue
      const b = c.getBoundingClientRect()
      const d = Math.hypot(e.clientX - (b.left + b.width / 2), e.clientY - (b.top + b.height / 2))
      c.style.setProperty("--lit", Math.max(0, Math.min(1, 1.35 - d / 190)).toFixed(2))
    }
  }
  const dark = () => {
    box.current?.classList.remove("lit")
    for (const c of cards.current) c?.style.setProperty("--lit", "0")
  }
  return (
    // .rv nằm ở lớp bọc RIÊNG: useReveal thêm lớp "hiện" bằng classList, nếu đặt chung với className động thì
    // React ghi đè className khi bấm ⇒ mất lớp "hiện" ⇒ cả khối biến mất (lỗi đã gặp 03/12).
    <div className="rv">
    <div ref={box} className={`ab-scatter${whole ? " whole" : ""}`} onPointerMove={light} onPointerLeave={dark}>
      <svg className="ab-links" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {LINK_FROM.map(([x, y], i) => <line key={i} x1={x} y1={y} x2={50} y2={50} pathLength={1} style={{ transitionDelay: whole ? `${0.35 + i * 0.08}s` : "0s" }} />)}
      </svg>
      {SOURCES.map((s, i) => (
        <div key={s.t} ref={(n) => { cards.current[i] = n }} className="ab-src" aria-hidden="true"
          style={whole ? { left: GATHER[i].x, top: GATHER[i].y, rotate: "0deg", transitionDelay: `${i * 0.05}s` } : { left: s.x, top: s.y, rotate: `${s.r}deg` }}>
          <b>{s.t}</b><small>{s.d}</small>
        </div>
      ))}
      <button type="button" className="ab-q" aria-pressed={whole} onClick={() => setWhole((w) => !w)}
        aria-label={whole ? "Tản các nguồn dữ liệu ra lại" : "Gom bốn nguồn dữ liệu về một hồ sơ"}>
        <span className="ab-q-dot" aria-hidden="true">{whole ? <LogoMark size={26} /> : "?"}</span>
        <span className="ab-q-t">{whole ? "Gom về một hồ sơ" : "Nhìn toàn cảnh"}</span>
      </button>
    </div>
    </div>
  )
}

export default function About() {
  const root = useRef<HTMLDivElement>(null)
  const [menu, setMenu] = useState(false)
  const { hide, solid, bind } = useNavHide(menu) // tự ẩn khi cuộn xuống, cuộn lên hiện ~1,8 s (giống trang chủ)
  const motion = useMotionMode()
  useLenis(motion.mode === "full")
  useReveal(root)
  useEffect(() => {
    window.scrollTo(0, 0)
    document.title = "Về GlauxFlow · Câu chuyện từ cái tên"
    return () => { document.title = "GlauxFlow" }
  }, [])
  const go = (id: string) => { setMenu(false); scrollToId(id) }

  return (
    <div className="lp ab" ref={root}>
      <nav className={`lp-nav ${hide ? "hide" : ""} ${solid ? "solid" : ""}`} aria-label="Điều hướng trang Về GlauxFlow" {...bind}>
        <Link to="/" className="lp-brand" aria-label="GlauxFlow, về trang chủ"><Logo tone="auto" height={24} /></Link>
        <div className="lp-links">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <ThemeSwitch className="lp-theme" />
          <Link to="/login" className="btn-pill btn-light">Đăng nhập</Link>
          <button type="button" className="lp-menu" aria-label={menu ? "Đóng menu" : "Mở menu"} aria-expanded={menu} onClick={() => setMenu(!menu)}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">{menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
          </button>
        </div>
      </nav>
      {menu && <div className="lp-sheet">{LINKS.map((l) => <button key={l.id} type="button" onClick={() => go(l.id)}>{l.t}</button>)}<Link to="/" onClick={() => setMenu(false)}>Trang chủ</Link><div className="lp-sheet-theme"><ThemeSwitch /></div></div>}

      <main>
        {/* ---------- mở đầu ---------- */}
        <header className="ab-hero" id="top">
          <div className="hero-bg"><div className="stars" /></div>
          <div className="lp-wrap ab-hero-in">
            <div>
              <div className="eyebrow rv">Về GlauxFlow</div>
              <h1 className="rv"><span className="grad">{cum("Tiền chỉ an toàn|trong tay người")} </span><span className="hl">{cum("nhìn rõ")}</span><span className="grad">{" nó."}</span></h1>
              <p className="ab-lead rv">GlauxFlow ra đời từ niềm tin rằng mỗi đồng tiền đều cần được nhìn thấu trước khi được đòi.</p>
              <p className="ab-slogan rv"><i aria-hidden="true" />{cum("Minh bạch|từng giao dịch.")}</p>
            </div>
            <CoinGlaux />
          </div>
        </header>

        {/* ---------- nguồn gốc cái tên ---------- */}
        <section className="sec" id="ten">
          <div className="lp-wrap">
            <div className="eyebrow rv">Nguồn gốc cái tên</div>
            <div className="ab-name rv" aria-label="Glaux cộng Flow">
              <div className="ab-word"><b>Glaux</b><small>γλαύξ · tiếng Hy Lạp cổ</small><p>Con cú, linh vật của Athena, nữ thần trí tuệ.</p></div>
              <span className="ab-plus" aria-hidden="true">+</span>
              <div className="ab-word"><b>Flow</b><small>dòng chảy</small><p>Dòng chảy của đồng tiền: từ hợp đồng, qua hoá đơn, đến khoản thu về.</p></div>
            </div>
            <div className="ab-story">
              <p className="rv">Ở thành Athens cổ đại, con cú được đúc lên mặt những đồng bạc lưu hành khắp vùng Địa Trung Hải. Đồng tiền ấy phổ biến đến mức người Hy Lạp gọi tiền là <em>“những con cú”</em>.</p>
              <blockquote className="ab-pull rv">
                <span>“Mang cú đến Athens”</span>
                <small>câu nói chỉ một việc thừa thãi, vì ở Athens thì cú, tức là tiền, đã có khắp nơi.</small>
              </blockquote>
              <p className="rv">Người Athens chọn con cú không phải ngẫu nhiên. Cú là loài <b>nhìn rõ trong bóng tối</b>, nơi mọi sinh vật khác đều mù lòa. Đặt con cú lên đồng tiền là gửi gắm một niềm tin: tiền phải đi cùng trí tuệ, và trí tuệ phải nhìn thấu được những gì bị che khuất.</p>
            </div>
          </div>
        </section>

        {/* ---------- vấn đề ---------- */}
        <section className="sec" id="van-de">
          <div className="lp-wrap ab-split">
            <div>
              <div className="eyebrow rv">Vấn đề chúng tôi thấy</div>
              {/* 3 cụm nghĩa = 3 dòng trên máy tính; màn hẹp chỉ xuống dòng TRONG cụm tại chỗ hợp nghĩa (cum) */}
              <h2 className="h2 ab-lines rv">
                <span className="grad-x">{cum("Công nợ|của doanh nghiệp")}</span>
                <span className="grad-x">{cum("hôm nay|vẫn được xử lý")}</span>
                <span className="grad-x">{cum("trong bóng tối.")}</span>
              </h2>
              <p className="ab-p rv">Hợp đồng nằm một nơi, hoá đơn một nơi, giao dịch một nơi, tin nhắn của khách lại ở một nơi khác. Không ai nhìn thấy toàn cảnh. Vì vậy:</p>
              <ul className="ab-list">{MISTAKES.map((m) => <li key={m} className="rv">{m}</li>)}</ul>
            </div>
            <ScatterSources />
          </div>
          <div className="lp-wrap">
            <ScrollWords className="ab-big" lines={[{ text: cum("Đó không phải|là thiếu dữ liệu.") }, { text: cum("Đó là thiếu|một đôi mắt|nhìn được|trong bóng tối."), cls: "hl" }]} />
          </div>
        </section>

        {/* ---------- cách nghĩ khác ---------- */}
        <section className="sec" id="cach-lam">
          <div className="lp-wrap">
            <div className="eyebrow rv">Cách GlauxFlow nghĩ khác</div>
            <h2 className="h2 rv"><span className="grad-x">{cum("Không phải|cỗ máy đòi nợ.")}<br />{cum("Là con cú|của phòng tài chính.")}</span></h2>
            <div className="ab-cards">
              <article className="ab-card spot rv" onPointerMove={spotlight}>
                <span className="ab-tag">Trợ lý AI điều tra</span>
                <h3>{cum("Nhìn toàn bộ hồ sơ|trước khi đề xuất")}</h3>
                <p>Trước khi bất kỳ yêu cầu thanh toán nào được gửi đi, trợ lý AI của GlauxFlow nhìn vào toàn bộ hồ sơ: giao dịch nào đã thành công, giao dịch nào còn đang chờ, điều khoản nào đang có hiệu lực, khách hàng đã phản hồi gì.</p>
                <p>Nó không tin lời khẳng định, nó tin bằng chứng. Mỗi đề xuất đều kèm căn cứ, để người có thẩm quyền thấy rõ vì sao nên thu, thu bao nhiêu, hoặc vì sao chưa nên thu.</p>
              </article>
              <article className="ab-card spot rv" onPointerMove={spotlight}>
                <span className="ab-tag">Glaux Shield</span>
                <h3>{cum("Canh chừng|những gì ẩn|trong bóng tối")}</h3>
                <ul>
                  <li>Đối chiếu từng biên lai khách gửi lên với giao dịch thật. Ảnh chuyển khoản không bao giờ được tính là đã thu.</li>
                  <li>Cho khách tự kiểm tra một yêu cầu thanh toán là thật hay giả mạo trước khi chuyển tiền.</li>
                  <li>Không để bất kỳ đoạn văn bản nào, kể cả trong hợp đồng hay tin nhắn, ra lệnh cho AI.</li>
                </ul>
              </article>
            </div>
            <p className="ab-motto rv"><span className="grad">{cum("Con cú|nhìn thấy.")}</span> <span className="hl">{cum("Con người|quyết định.")}</span></p>
          </div>
        </section>

        {/* ---------- cho doanh nghiệp / cho khách ---------- */}
        <section className="sec" id="loi-ich">
          <div className="lp-wrap ab-duo">
            <article className="ab-for rv">
              <div className="eyebrow">Với doanh nghiệp</div>
              <h3>{cum("Thấy sự thật|đằng sau từng khoản")}</h3>
              <p>Không chỉ một danh sách công nợ quá hạn: khoản nào cần thu ngay, khoản nào đang chờ xác minh, khoản nào đang tranh chấp và cần rà soát. Nhân viên tài chính không còn phải lục lại từng sao kê, từng phụ lục; họ nhận một hồ sơ đã được soi rõ và chỉ còn việc quyết định.</p>
            </article>
            <article className="ab-for rv">
              <div className="eyebrow">Với khách hàng</div>
              <h3>{cum("Không còn|bị đòi nhầm")}</h3>
              <p>Không còn những lần bị nhắc một khoản đã trả. Mỗi yêu cầu thanh toán đều có căn cứ đứng sau, kèm mã xác minh để khách tự kiểm tra là thật do doanh nghiệp phát hành. Khi có kẻ giả danh, khách có cách nhận ra trước khi tiền đi sai chỗ.</p>
              <Link to="/verify" className="ab-link">Xác minh một yêu cầu thanh toán →</Link>
            </article>
          </div>
        </section>

        {/* ---------- kết ---------- */}
        <section className="cta">
          <div className="lp-wrap">
            <CloseGlaux />
            <blockquote className="ab-close rv">
              {/* div, không p: `.cta p` của trang chủ ép cỡ chữ 16px */}
              <div className="h2"><span className="grad">{cum("“Tiền chỉ an toàn|trong tay người|nhìn rõ nó.”")}</span></div>
              <footer>GlauxFlow · Minh bạch từng giao dịch.</footer>
            </blockquote>
            <div className="ab-ctas rv">
              <Link to="/login" className="btn-pill btn-light cta-go">Trải nghiệm ngay<i aria-hidden="true">↗</i></Link>
              <Link to="/" className="btn-pill btn-ghost">Về trang chủ</Link>
            </div>
          </div>
        </section>
      </main>
      <Footer />
    </div>
  )
}
