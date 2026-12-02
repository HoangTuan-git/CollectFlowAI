// Trang "Về GlauxFlow" (/about, công khai): câu chuyện từ cái tên — nguồn: bản viết của chủ dự án
// ("câu chuyện từ cái tên GlauxFlow.txt", 02/12). Bản gốc viết "GlauxCheck"; tên hiển thị đã chốt là GlauxFlow nên đổi theo.
// Rà sự thật trước khi đăng (AGENTS: chỉ nói thứ hệ thống ĐANG làm được):
// - "soi bill" = tool chỉ-đọc inspect_receipts + đối chiếu ở case-service; biên lai KHÔNG BAO GIỜ tính là đã thu.
// - "khách kiểm tra yêu cầu là thật" = cổng công khai /verify (mã xác minh in trong tin nhắn).
// - KHÔNG có tính năng tự phát hiện khách chuyển nhầm vào tài khoản giả ⇒ viết là khách TỰ kiểm tra được trước khi chuyển.
// - "Glaux Shield" là tên gọi lớp an toàn trong câu chuyện, không phải một module riêng trong code.
import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"
import Logo from "@/components/Logo"
import ThemeSwitch from "@/components/ThemeSwitch"
import { GlauxStill } from "@/components/Glaux"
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

export default function About() {
  const root = useRef<HTMLDivElement>(null)
  const [menu, setMenu] = useState(false)
  const { solid } = useNavHide()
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
      <nav className={`lp-nav ${solid ? "solid" : ""}`} aria-label="Điều hướng trang Về GlauxFlow">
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
              <h1 className="rv"><span className="grad">Tiền chỉ an toàn trong tay người </span><span className="hl">nhìn rõ</span><span className="grad"> nó.</span></h1>
              <p className="ab-lead rv">GlauxFlow ra đời từ niềm tin rằng mỗi đồng tiền đều cần được nhìn thấu trước khi được đòi.</p>
              <p className="ab-slogan rv"><i aria-hidden="true" />Minh bạch từng giao dịch.</p>
            </div>
            <figure className="ab-coin rv" aria-label="Đồng bạc Athens có hình con cú">
              <div className="ab-coin-face">
                <span className="ab-coin-ring" aria-hidden="true" />
                <GlauxStill expression="idle" size={150} />
                <b aria-hidden="true">ΑΘΕ</b>
              </div>
              <figcaption>Cú trên mặt đồng bạc Athens: tiền đi cùng trí tuệ.</figcaption>
            </figure>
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
              <h2 className="h2 rv"><span className="grad-x">Công nợ của doanh nghiệp hôm nay vẫn được xử lý trong bóng tối.</span></h2>
              <p className="ab-p rv">Hợp đồng nằm một nơi, hoá đơn một nơi, giao dịch một nơi, tin nhắn của khách lại ở một nơi khác. Không ai nhìn thấy toàn cảnh. Vì vậy:</p>
              <ul className="ab-list">{MISTAKES.map((m) => <li key={m} className="rv">{m}</li>)}</ul>
            </div>
            <div className="ab-scatter rv" aria-hidden="true">
              {SOURCES.map((s) => (
                <div key={s.t} className="ab-src" style={{ left: s.x, top: s.y, rotate: `${s.r}deg` }}><b>{s.t}</b><small>{s.d}</small></div>
              ))}
              <span className="ab-q">?</span>
            </div>
          </div>
          <div className="lp-wrap">
            <p className="ab-big rv">Đó không phải là thiếu dữ liệu.<br /><span className="hl">Đó là thiếu một đôi mắt nhìn được trong bóng tối.</span></p>
          </div>
        </section>

        {/* ---------- cách nghĩ khác ---------- */}
        <section className="sec" id="cach-lam">
          <div className="lp-wrap">
            <div className="eyebrow rv">Cách GlauxFlow nghĩ khác</div>
            <h2 className="h2 rv" style={{ maxWidth: "20ch" }}><span className="grad-x">Không phải cỗ máy đòi nợ. Là con cú của phòng tài chính.</span></h2>
            <div className="ab-cards">
              <article className="ab-card spot rv" onPointerMove={spotlight}>
                <span className="ab-tag">Trợ lý AI điều tra</span>
                <h3>Nhìn toàn bộ hồ sơ trước khi đề xuất</h3>
                <p>Trước khi bất kỳ yêu cầu thanh toán nào được gửi đi, trợ lý AI của GlauxFlow nhìn vào toàn bộ hồ sơ: giao dịch nào đã thành công, giao dịch nào còn đang chờ, điều khoản nào đang có hiệu lực, khách hàng đã phản hồi gì.</p>
                <p>Nó không tin lời khẳng định, nó tin bằng chứng. Mỗi đề xuất đều kèm căn cứ, để người có thẩm quyền thấy rõ vì sao nên thu, thu bao nhiêu, hoặc vì sao chưa nên thu.</p>
              </article>
              <article className="ab-card spot rv" onPointerMove={spotlight}>
                <span className="ab-tag">Glaux Shield</span>
                <h3>Canh chừng những gì ẩn trong bóng tối</h3>
                <ul>
                  <li>Đối chiếu từng biên lai khách gửi lên với giao dịch thật. Ảnh chuyển khoản không bao giờ được tính là đã thu.</li>
                  <li>Cho khách tự kiểm tra một yêu cầu thanh toán là thật hay giả mạo trước khi chuyển tiền.</li>
                  <li>Không để bất kỳ đoạn văn bản nào, kể cả trong hợp đồng hay tin nhắn, ra lệnh cho AI.</li>
                </ul>
              </article>
            </div>
            <p className="ab-motto rv"><span className="grad">Con cú nhìn thấy.</span> <span className="hl">Con người quyết định.</span></p>
          </div>
        </section>

        {/* ---------- cho doanh nghiệp / cho khách ---------- */}
        <section className="sec" id="loi-ich">
          <div className="lp-wrap ab-duo">
            <article className="ab-for rv">
              <div className="eyebrow">Với doanh nghiệp</div>
              <h3>Thấy sự thật đằng sau từng khoản</h3>
              <p>Không chỉ một danh sách công nợ quá hạn: khoản nào cần thu ngay, khoản nào đang chờ xác minh, khoản nào đang tranh chấp và cần rà soát. Nhân viên tài chính không còn phải lục lại từng sao kê, từng phụ lục; họ nhận một hồ sơ đã được soi rõ và chỉ còn việc quyết định.</p>
            </article>
            <article className="ab-for rv">
              <div className="eyebrow">Với khách hàng</div>
              <h3>Không còn bị đòi nhầm</h3>
              <p>Không còn những lần bị nhắc một khoản đã trả. Mỗi yêu cầu thanh toán đều có căn cứ đứng sau, kèm mã xác minh để khách tự kiểm tra là thật do doanh nghiệp phát hành. Khi có kẻ giả danh, khách có cách nhận ra trước khi tiền đi sai chỗ.</p>
              <Link to="/verify" className="ab-link">Xác minh một yêu cầu thanh toán →</Link>
            </article>
          </div>
        </section>

        {/* ---------- kết ---------- */}
        <section className="cta">
          <div className="lp-wrap">
            <GlauxStill expression="idle" size={64} className="rv" />
            <blockquote className="ab-close rv">
              {/* div, không p: `.cta p` của trang chủ ép cỡ chữ 16px */}
              <div className="h2"><span className="grad">“Tiền chỉ an toàn trong tay người nhìn rõ nó.”</span></div>
              <footer>GlauxFlow · Minh bạch từng giao dịch.</footer>
            </blockquote>
            <div className="ab-ctas rv">
              <Link to="/login" className="btn-pill btn-light">Dùng thử bản demo ↗</Link>
              <Link to="/" className="btn-pill btn-ghost">Về trang chủ</Link>
            </div>
          </div>
        </section>
      </main>
      <Footer />
    </div>
  )
}
