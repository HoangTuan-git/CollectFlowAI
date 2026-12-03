import { useState, type FormEvent } from "react"
import { Link, Navigate, useNavigate } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { errText } from "@/components/ui"
import Glaux, { type GlauxAction } from "@/components/Glaux"
import Logo from "@/components/Logo"
import ThemeSwitch from "@/components/ThemeSwitch"

// Trang đăng nhập riêng (khi phiên hết hạn hoặc vào thẳng một đường cần đăng nhập). Sáng/tối theo ThemeContext.
// docs/10 §9.5: Glaux 120px, interactive + follow; idle → happy khi đăng nhập thành công.
export default function Login() {
  const { session, login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [owl, setOwl] = useState<{ state: string; play?: { action: GlauxAction; n: number } }>({ state: "idle" })
  // đang gõ mật khẩu ⇒ Glaux nhắm mắt (trừ lúc đang gửi / báo kết quả)
  const [pwFocus, setPwFocus] = useState(false)
  // hiện mật khẩu ⇒ Glaux thôi che mắt (đang cho xem rồi)
  const [showPw, setShowPw] = useState(false)

  if (session && !busy) return <Navigate to="/" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErr(null); setOwl({ state: "thinking" })
    try {
      await login(email.trim(), password)
      setOwl({ state: "happy", play: { action: "hop", n: Date.now() } })
      window.setTimeout(() => nav("/", { replace: true }), 800)
    } catch (e2) {
      setErr(errText(e2))
      setOwl({ state: "meh", play: { action: "headshake", n: Date.now() } })
      setBusy(false)
    }
  }

  const input = "w-full rounded-xl border border-line bg-fg/[0.04] px-3.5 py-2.5 text-sm text-fg placeholder:text-muted/70 outline-none transition focus:border-accent/60 focus:ring-4 focus:ring-accent/10"
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-canvas p-4 text-fg">
      {/* góc trên: trái = về trang chủ, phải = công tắc sáng/tối (cùng dạng viên) */}
      <Link to="/" className="absolute left-4 top-4 z-10 inline-flex h-[30px] items-center gap-1.5 rounded-full border border-line bg-fg/[0.05] px-3.5 text-xs font-semibold text-muted transition hover:border-accent/50 hover:text-fg">
        <span aria-hidden="true">←</span>Về trang chủ
      </Link>
      <ThemeSwitch className="absolute right-4 top-4 z-10" />
      <div aria-hidden className="pointer-events-none absolute inset-0" style={{ background: "radial-gradient(45% 40% at 30% 25%, rgba(58,88,119,.5), transparent 70%), radial-gradient(40% 40% at 75% 80%, rgba(169,195,223,.12), transparent 70%)" }} />
      <form onSubmit={submit} className="relative w-full max-w-md rounded-3xl border border-line bg-surface/80 p-8 shadow-[0_40px_100px_-40px_rgba(0,0,0,.55)] backdrop-blur-xl">
        <div className="flex flex-col items-center text-center">
          <Glaux size={120} state={pwFocus && !showPw && !busy ? "shy" : owl.state} play={owl.play} />
          <h1 className="mt-3"><Link to="/" aria-label="GlauxFlow, về trang chủ"><Logo tone="auto" height={34} /></Link></h1>
          <p className="mt-1 text-sm text-muted">Đăng nhập để quản lý hồ sơ công nợ.</p>
        </div>
        {err && <div role="alert" className="mt-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><span className="min-w-0 flex-1">{err}</span><button type="button" onClick={() => setErr(null)} aria-label="Đóng thông báo" title="Đóng" className="-mr-1 grid h-6 w-6 shrink-0 place-items-center rounded-full text-base leading-none opacity-70 transition hover:bg-black/10 hover:opacity-100">×</button></div>}
        <div className="mt-5 space-y-3">
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted">Email</span>
            <input className={input} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="email@demo.local" />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-muted">Mật khẩu</span>
            <span className="relative block">
              <input className={`${input} pr-11`} type={showPw ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} onFocus={() => setPwFocus(true)} onBlur={() => setPwFocus(false)} />
              {/* mousedown preventDefault: bấm nút không làm ô mật khẩu mất focus */}
              <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? "Ẩn mật khẩu" : "Hiện mật khẩu"} aria-pressed={showPw} title={showPw ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                className="absolute inset-y-0 right-1.5 my-auto grid h-8 w-8 place-items-center rounded-lg text-muted transition hover:bg-fg/[0.06] hover:text-fg">
                <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
                  {showPw && <path d="M3 3l18 18" />}
                </svg>
              </button>
            </span>
          </label>
        </div>
        <button type="submit" disabled={busy} className="mt-6 w-full rounded-full bg-fg px-4 py-2.5 text-sm font-semibold text-canvas transition hover:bg-accent hover:text-on-accent disabled:cursor-wait disabled:opacity-70">
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
    </div>
  )
}
