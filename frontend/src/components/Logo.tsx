// Logo GlauxFlow (gốc: D:\MOMO CONTEST\IMG\logo_dark.png, logo_light.png — đã tách nền, cắt sát, cao 160px).
// tone "dark" = bản chữ trắng cho nền tối; "light" = bản chữ than cho nền sáng; "auto" = theo chế độ sáng/tối của app.
import { useTheme } from "@/theme/ThemeContext"

type Tone = "dark" | "light" | "auto"
const RATIO = 745 / 160 // rộng / cao của file logo

function useTone(tone: Tone): "dark" | "light" {
  const { dark } = useTheme()
  return tone === "auto" ? (dark ? "dark" : "light") : tone
}

export default function Logo({ tone = "auto", height = 26, className = "" }: { tone?: Tone; height?: number; className?: string }) {
  const t = useTone(tone)
  return <img src={`/brand/logo-${t}.png`} alt="GlauxFlow" height={height} width={Math.round(height * RATIO)} className={`block select-none ${className}`} draggable={false} />
}

/** Biểu tượng cú tròn (không chữ). */
export function LogoMark({ tone = "auto", size = 28, className = "" }: { tone?: Tone; size?: number; className?: string }) {
  const t = useTone(tone)
  return <img src={`/brand/mark-${t}${size <= 64 ? "-64" : ""}.png`} alt="" aria-hidden="true" width={size} height={size} className={`block select-none ${className}`} draggable={false} />
}
