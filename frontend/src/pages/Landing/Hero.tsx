import { useRef, useState, type FormEvent } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { errText } from "@/components/ui"
import { GlauxStill } from "@/components/Glaux"
import { scrollToId, useScrollProgress } from "./motion"

// Dữ liệu trong cửa sổ minh hoạ là dữ liệu giả lập (giống bộ demo), chỉ để giới thiệu bố cục màn hình.
const ROWS = [
  { face: "idle", code: "HS-0187", who: "Công ty TNHH An Phát", amt: "128.400.000 đ", tag: "Chờ duyệt", tone: "warn" },
  { face: "idle", code: "HS-0192", who: "CP Minh Long", amt: "56.000.000 đ", tag: "Cần chứng từ", tone: "err" },
  { face: "focus", code: "HS-0201", who: "TNHH Hưng Thịnh", amt: "74.900.000 đ", tag: "Đang điều tra", tone: "blue" },
  { face: "success", code: "HS-0175", who: "CP Sao Việt", amt: "31.200.000 đ", tag: "Đã xử lý", tone: "ok" },
] as const

export default function Hero() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const win = useRef<HTMLDivElement>(null)
  useScrollProgress(win, (p) => win.current?.style.setProperty("--p", String(p)), "enter")

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      await login(email.trim(), password)
      // có phiên ⇒ "/" tự chuyển sang khung app (App.tsx Shell)
      nav("/", { replace: true })
    } catch (e2) {
      setErr(errText(e2))
      setBusy(false)
    }
  }

  return (
    <section className="hero" id="top">
      <div className="hero-bg"><div className="stars" /></div>
      <div className="lp-wrap hero-in">
        <aside className="float-card fc-1" aria-hidden="true">
          <header><span><i style={{ background: "#F2A23A" }} />Khách báo đã chuyển khoản</span><em style={{ color: "var(--warn-fg)" }}>CHỜ</em></header>
          Chưa thấy tiền về tài khoản ⇒ tạm dừng nhắc nợ, chờ đối soát.
        </aside>
        <aside className="float-card fc-2" aria-hidden="true">
          <header><span><i style={{ background: "#7FD3AA" }} />Phụ lục gia hạn</span><em>đã ký</em></header>
          Hạn mới 30/11 ⇒ không gửi nhắc nợ sai, giữ quan hệ khách hàng.
        </aside>
        <aside className="float-card fc-3" aria-hidden="true">
          <header><span><i style={{ background: "#A9C3DF" }} />156 triệu</span><em>vượt hạn mức</em></header>
          Chỉ người có hạn mức đủ mới duyệt được; lưu vết người duyệt và căn cứ.
        </aside>

        <button type="button" className="chip-new" onClick={() => scrollToId("features")}>
          <b>B2B</b> Cho đội tài chính – kế toán doanh nghiệp <span aria-hidden="true">→</span>
        </button>
        <h1><span className="grad">Thu hồi công nợ.</span><br /><span className="grad">Đúng người, </span><span className="hl">đúng số</span><span className="grad">, đúng lúc.</span></h1>
        <p className="sub">GlauxFlow xếp hạng hồ sơ quá hạn, đối chiếu hợp đồng và giao dịch thay bạn, rồi gửi yêu cầu thanh toán sau khi được duyệt. Không bao giờ đòi nhầm khoản khách đã trả.</p>

        <form id="login" className="login-pill" onSubmit={submit} aria-label="Đăng nhập">
          <span className="spark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l1.8 6.2L20 10l-6.2 1.8L12 18l-1.8-6.2L4 10l6.2-1.8z" /></svg>
          </span>
          <input type="email" autoComplete="username" required placeholder="email@demo.local" aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <span className="sep" />
          <input type="password" autoComplete="current-password" required placeholder="Mật khẩu" aria-label="Mật khẩu" value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="go" type="submit" disabled={busy}>{busy ? "Đang vào…" : "Đăng nhập"}<i aria-hidden="true">↗</i></button>
        </form>
        {err && <p className="login-err" role="alert">{err}</p>}
        <p className="login-note">Tài khoản demo do quản trị cấp</p>

        <div className="win-stage">
          <div className="win" ref={win} aria-label="Minh hoạ màn hình hồ sơ quá hạn (dữ liệu giả lập)" role="img">
            <div className="win-bar">
              <span className="dots"><i /><i /><i /></span>
              <span>GlauxFlow · Hồ sơ quá hạn</span>
              <span className="search">⌕ Tìm hồ sơ, khách hàng…</span>
            </div>
            <div className="win-body">
              <div className="win-side">
                <div className="on">▦ Tổng quan</div><div>▤ Hồ sơ công nợ</div><div>✦ AI Agent</div><div>✓ Phê duyệt</div><div>◎ Thanh toán thử</div>
              </div>
              <div className="win-main">
                <div className="win-kpis">
                  <div className="win-kpi"><small>Dư nợ quá hạn</small><b>290,5 tr</b></div>
                  <div className="win-kpi"><small>Hồ sơ đang mở</small><b>12</b></div>
                  <div className="win-kpi"><small>Đề xuất chờ duyệt</small><b>1</b></div>
                </div>
                {ROWS.map((r) => (
                  <div className="win-row" key={r.code}>
                    <GlauxStill expression={r.face} size={22} />
                    <span className="code">{r.code}</span>
                    <span>{r.who}</span>
                    <span className="amt">{r.amt}</span>
                    <span className={`tag ${r.tone}`}>{r.tag}</span>
                  </div>
                ))}
              </div>
              <div className="win-agent">
                <div className="agent-head">
                  <GlauxStill expression="idle" size={36} />
                  <div><b>Glaux</b><small>Glaux đã đề xuất, chờ bạn duyệt</small></div>
                </div>
                <ul className="steps">
                  <li><i className="i-ok">✓</i>Đọc hồ sơ và lời khai của khách</li>
                  <li><i className="i-ok">✓</i>Đối chiếu HĐ-0931 và chính sách thu hồi v3.2</li>
                  <li><i className="i-warn">!</i>Khách báo “đã trả 50%”: chưa thấy tiền về</li>
                  <li><i className="i-star">★</i>Phụ lục gia hạn đến 30/11, đã ký</li>
                </ul>
                <div className="propose">
                  <b>Đề xuất chờ duyệt</b>
                  Chờ xác minh, chưa phát hành yêu cầu thanh toán.
                  <div className="acts"><span>Duyệt</span><span>Xem căn cứ</span><span>Từ chối</span></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
