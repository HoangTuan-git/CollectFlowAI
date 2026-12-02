import { useRef, useState, type FormEvent } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { errText } from "@/components/ui"
import { GlauxStill } from "@/components/Glaux"
import { DonutSvg } from "@/components/charts"
import { scrollToId, usePlayClock, useScrollProgress } from "./motion"

// Dữ liệu trong cửa sổ minh hoạ là dữ liệu giả lập (giống bộ demo), chỉ để giới thiệu bố cục màn hình.
// Bản sao thu nhỏ trang Tổng quan THẬT (pages/shared/Dashboard): cùng bố cục, cùng loại biểu đồ, cùng màu --viz-*.
// Số liệu giả lập, khớp nhau: tổng tuổi nợ = 55 tr = thẻ "Dư nợ quá hạn"; tổng trạng thái = 12 = "Hồ sơ đang mở".
const AGING = [["1–10", 6.2], ["11–20", 9.1], ["21–30", 24.5], ["31–60", 11.0], ["> 60", 4.2]] as const
const STATUS = [["Mới", 7], ["Đang điều tra", 2], ["Đã gia hạn", 1], ["Tranh chấp", 1], ["Đang thanh toán", 1]] as const
// Tên khách ẩn danh (A/B/C/D + ngành) — trang công khai, tránh trùng tên doanh nghiệp có thật bị hiểu là con nợ.
const TOP = [["Khách hàng A · Thương mại", 12.0], ["Khách hàng B · Y tế", 9.0], ["Khách hàng C · Sản xuất", 7.2], ["Khách hàng D · Vận tải", 6.0]] as const
const ACTS = [["Thu phần còn lại", 5], ["Dừng nhắc nợ", 2], ["Yêu cầu chứng cứ", 2], ["Chờ xác minh thanh toán", 2]] as const
const tr = (v: number) => `${v.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} tr`
const Ico = ({ d }: { d: string }) => <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
const IC = {
  home: "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
  cases: "M4 6a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM8 13h8M8 16.5h5",
  agent: "M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4z",
  approve: "M9 12l2 2 4-4M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z",
  pay: "M2.5 5.5h19v13h-19zM2.5 10h19M6.5 15h3",
  clock: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 7.5V12l3 2",
  policy: "M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM14 3v5h5",
}

const VND = (v: number) => `${(Math.round(v / 1000) * 1000).toLocaleString("vi-VN")} đ`

/**
 * Màn hình Tổng quan thu nhỏ. Lọt 30% vào màn hình ⇒ diễn một lần (~2,4 s): số KPI đếm lên, cột tuổi nợ mọc lần lượt,
 * thanh trạng thái quét từ trái + hàng hiện dần, thanh ngang kéo dài. Số trên nhãn chạy cùng nhịp với hình của nó.
 */
function MockDashboard() {
  const body = useRef<HTMLDivElement>(null)
  const at = usePlayClock(body, 2600)
  const kpi = (i: number) => at(i * 110, 1200)
  const KPIS = [
    ["Tổng dư nợ quá hạn", VND(55_000_000 * kpi(0)), "Chỉ trừ giao dịch đã xác minh", IC.pay],
    ["Hồ sơ đang mở", String(Math.round(12 * kpi(1))), "10 hồ sơ đang quá hạn", IC.cases],
    ["Đề xuất chờ duyệt", String(Math.round(1 * kpi(2))), "Bấm để duyệt", IC.approve],
    ["Quá hạn trung bình", `${Math.round(23 * kpi(3))} ngày`, "Trên các hồ sơ còn dư nợ", IC.clock],
  ] as const
  const seg = at(450, 1100)
  return (
    <div className="mw-body" ref={body}>
      <nav className="mw-rail" aria-hidden="true">
        <span className="mw-mark" />
        {[IC.home, IC.cases, IC.agent, IC.approve, IC.pay].map((d, i) => <span key={d} className={i === 0 ? "on" : ""}><Ico d={d} /></span>)}
        <i className="mw-sep" />
        {[IC.policy, IC.clock].map((d) => <span key={d}><Ico d={d} /></span>)}
        <span className="mw-avatar">K</span>
      </nav>
      <div className="mw-main">
        <div className="mw-card mw-hello">
          <GlauxStill expression="idle" size={30} />
          <div><b>Chào Kế toán trưởng</b><small>Có 1 đề xuất đang chờ duyệt.</small></div>
          <span className="mw-btn">Duyệt ngay</span>
        </div>
        <div className="mw-kpis">
          {KPIS.map(([l, v, sub, d]) => (
            <div key={l} className="mw-card mw-kpi"><div><small>{l}</small><i><Ico d={d} /></i></div><b>{v}</b><em>{sub}</em></div>
          ))}
        </div>
        <div className="mw-row">
          <div className="mw-card mw-chart">
            <header>Dư nợ theo tuổi nợ</header>
            <div className="mw-cols">
              {AGING.map(([l, v], i) => {
                const k = at(300 + i * 140, 900)
                return (
                  <div key={l}><em style={{ opacity: Math.min(1, k * 3) }}>{tr(v * k)}</em>
                    <span className="mw-col" style={{ height: `${(v / 24.5) * 100 * k}%` }} /><small>{l} ngày</small></div>
                )
              })}
            </div>
          </div>
          <div className="mw-card mw-status">
            <header>Hồ sơ theo trạng thái</header>
            {/* vành khuyên quét theo nhịp `seg` (phần chưa quét = `rest`, không vẽ) */}
            <div className="mw-donut">
              <DonutSvg values={STATUS.map(([, v]) => v * seg)} rest={12 * (1 - seg)} size={112} thick={15}>
                <div><b>{Math.round(12 * seg)}</b><small>hồ sơ</small></div>
              </DonutSvg>
            </div>
            <ul>{STATUS.map(([l, v], i) => {
              const k = at(600 + i * 120, 700)
              return <li key={l} style={{ opacity: k, transform: `translateX(${(1 - k) * -6}px)` }}><i style={{ background: `var(--viz-${i + 1})` }} />{l}
                <span>{Math.round((v / 12) * 100 * k)}%</span><b>{Math.round(v * k)}</b></li>
            })}</ul>
          </div>
        </div>
        <div className="mw-row two">
          <div className="mw-card mw-bars"><header>Khách hàng dư nợ lớn nhất</header>
            {TOP.map(([l, v], i) => {
              const k = at(900 + i * 130, 1000)
              return <div key={l}><p><span>{l}</span><b>{tr(v * k)}</b></p><i><span style={{ width: `${(v / 12) * 100 * k}%` }} /></i></div>
            })}
          </div>
          <div className="mw-card mw-bars"><header>Hành động Rule Engine khuyến nghị</header>
            {ACTS.map(([l, v], i) => {
              const k = at(1000 + i * 130, 1000)
              return <div key={l}><p><span>{l}</span><b>{Math.round(v * k)} hồ sơ</b></p><i><span style={{ width: `${(v / 5) * 100 * k}%` }} /></i></div>
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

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
        {/* mỗi cụm .nw không bao giờ bị cắt giữa ⇒ màn hẹp chỉ xuống dòng ở dấu phẩy, không rớt lẻ một chữ */}
        <h1><span className="grad nw">Thu hồi công nợ.</span><br /><span className="grad nw">Đúng người,</span><br /><span className="nw"><span className="hl">đúng số</span><span className="grad">, đúng lúc.</span></span></h1>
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
          <div className="win" ref={win} aria-label="Minh hoạ trang Tổng quan của GlauxFlow (dữ liệu giả lập)" role="img">
            <MockDashboard />
          </div>
        </div>
      </div>
    </section>
  )
}
