import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react"
import { api, loadSession, saveSession, setUnauthorizedHandler, type Session } from "@/api/client"
import type { LoginOut } from "@/api/types"

interface Ctx {
  session: Session | null
  user: Session["user"] | null
  login: (email: string, password: string) => Promise<void>
  logout: () => void
}
const AuthCtx = createContext<Ctx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => loadSession())

  const logout = useCallback(() => {
    saveSession(null)
    setSession(null)
  }, [])
  useEffect(() => setUnauthorizedHandler(logout), [logout])

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post<LoginOut>("/auth/login", { email, password })
    const s: Session = { token: r.access_token, user: r.user }
    saveSession(s)
    setSession(s)
  }, [])

  const value = useMemo(() => ({ session, user: session?.user ?? null, login, logout }), [session, login, logout])
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>
}

export function useAuth(): Ctx {
  const c = useContext(AuthCtx)
  if (!c) throw new Error("useAuth ngoài AuthProvider")
  return c
}
