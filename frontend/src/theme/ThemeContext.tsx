import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react"

// Chế độ sáng/tối cho các trang nghiệp vụ. Mặc định theo hệ điều hành; người dùng đổi thì nhớ trong trình duyệt.
// Áp cho TOÀN hệ thống: trang chủ, đăng nhập, app (lớp .dark trên <html>). Chọn bằng components/ThemeSwitch.
export type ThemePref = "system" | "light" | "dark"
const KEY = "gf-theme"

function readPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY)
    return v === "light" || v === "dark" ? v : "system"
  } catch {
    return "system"
  }
}
const mq = () => window.matchMedia("(prefers-color-scheme: dark)")

interface Ctx { pref: ThemePref; dark: boolean; setPref: (p: ThemePref) => void; toggle: () => void }
const ThemeCtx = createContext<Ctx | null>(null)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPrefState] = useState<ThemePref>(readPref)
  const [sysDark, setSysDark] = useState(() => mq().matches)
  useEffect(() => {
    const m = mq()
    const on = (e: MediaQueryListEvent) => setSysDark(e.matches)
    m.addEventListener("change", on)
    return () => m.removeEventListener("change", on)
  }, [])
  const dark = pref === "dark" || (pref === "system" && sysDark)
  useEffect(() => { document.documentElement.classList.toggle("dark", dark) }, [dark])

  const setPref = useCallback((p: ThemePref) => {
    setPrefState(p)
    try { if (p === "system") localStorage.removeItem(KEY); else localStorage.setItem(KEY, p) } catch { /* trình duyệt chặn lưu: vẫn đổi trong phiên */ }
  }, [])
  const toggle = useCallback(() => setPref(dark ? "light" : "dark"), [dark, setPref])
  return <ThemeCtx.Provider value={{ pref, dark, setPref, toggle }}>{children}</ThemeCtx.Provider>
}

export function useTheme() {
  const c = useContext(ThemeCtx)
  if (!c) throw new Error("useTheme phải nằm trong ThemeProvider")
  return c
}
