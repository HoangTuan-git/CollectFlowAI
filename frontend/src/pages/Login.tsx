import { useState, type FormEvent } from "react"
import { Navigate, useNavigate } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { Alert, Button, Field, inputCls, errText } from "@/components/ui"

export default function Login() {
  const { session, login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  if (session) return <Navigate to="/" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      await login(email.trim(), password)
      nav("/", { replace: true })
    } catch (e2) {
      setErr(errText(e2))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl bg-white p-6 shadow-md">
        <div>
          <h1 className="text-xl font-bold text-slate-900">CollectFlow AI</h1>
          <p className="text-sm text-slate-500">Đăng nhập để quản lý hồ sơ công nợ (dữ liệu giả lập).</p>
        </div>
        {err && <Alert>{err}</Alert>}
        <Field label="Email">
          <input className={inputCls} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Mật khẩu">
          <input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" disabled={busy} className="w-full">{busy ? "Đang đăng nhập..." : "Đăng nhập"}</Button>
      </form>
    </div>
  )
}
