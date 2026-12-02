import type { ReactNode } from "react"
import { useTheme, type ThemePref } from "@/theme/ThemeContext"

// Công tắc sáng/tối chỉ bằng hình ẩn dụ (không chữ): mặt trời = sáng · mặt trăng = tối · vòng nửa sáng nửa tối = theo máy.
// Chữ chỉ nằm ở aria-label/title cho trình đọc màn hình và khi rê chuột. Dùng chung cho app, trang chủ, đăng nhập.
const S = { width: 15, height: 15, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true }
const OPTS: { v: ThemePref; label: string; icon: ReactNode }[] = [
  { v: "light", label: "Giao diện sáng", icon: <svg {...S}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg> },
  { v: "dark", label: "Giao diện tối", icon: <svg {...S}><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" /></svg> },
  { v: "system", label: "Theo hệ điều hành", icon: <svg {...S}><circle cx="12" cy="12" r="8.5" /><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor" stroke="none" /></svg> },
]

/** Viên 3 nấc có núm trượt; màu theo token giao diện nên dùng được ở mọi trang. */
export default function ThemeSwitch({ className = "" }: { className?: string }) {
  const { pref, setPref } = useTheme()
  const idx = OPTS.findIndex((o) => o.v === pref)
  return (
    <div role="radiogroup" aria-label="Chế độ giao diện" className={`theme-switch ${className}`}>
      <span className="ts-thumb" style={{ transform: `translateX(${idx * 100}%)` }} aria-hidden="true" />
      {OPTS.map((o) => (
        <button key={o.v} type="button" role="radio" aria-checked={pref === o.v} aria-label={o.label} title={o.label}
          className={pref === o.v ? "on" : ""} onClick={() => setPref(o.v)}>{o.icon}</button>
      ))}
    </div>
  )
}

/** Chỉ hình của chế độ đang áp dụng (cho thanh dọc khi thu gọn). */
export function ThemeGlyph() {
  const { pref } = useTheme()
  return OPTS.find((o) => o.v === pref)!.icon
}
