/**
 * <Glaux /> — linh vật cú của GlauxFlow (bọc thư viện SVG thuần ở src/vendor/glaux, bản 1.3.0).
 * Chuyển từ integrations/react/Glaux.jsx sang TypeScript. Kế hoạch dùng: docs/10_linh_vat_glaux.md.
 *
 * Nguyên tắc (docs/10 §9.6): mỗi màn hình chỉ MỘT Glaux động; chỗ khác dùng <GlauxFace> (ảnh SVG tĩnh).
 * Mascot chỉ minh hoạ — luôn kèm dòng chữ trạng thái. Không đặt Glaux trong hộp thoại duyệt tiền.
 */
import { useEffect, useRef, type CSSProperties } from "react"
import { useTheme } from "@/theme/ThemeContext"
import GlauxMascot, { type GlauxExpression, type GlauxInstance, type GlauxAction } from "@/vendor/glaux/glaux-mascot.mjs"

export type { GlauxExpression, GlauxAction }

interface Props {
  /** trạng thái ứng dụng / agent / tên biểu cảm (xem docs/10 §6) */
  state?: string
  /** nếu có: bỏ qua state, hiện đúng biểu cảm này */
  expression?: GlauxExpression
  size?: number
  theme?: "light" | "dark"
  framing?: "full" | "face"
  follow?: boolean
  blink?: boolean
  animate?: boolean
  interactive?: boolean
  /** đổi object để hiện lại bong bóng */
  say?: { text: string; ms?: number }
  /** đổi giá trị `n` để phát lại cùng một động tác */
  play?: { action: GlauxAction; n: number }
  label?: string
  onPoke?: () => void
  className?: string
  style?: CSSProperties
}

export default function Glaux({
  state = "idle", expression, size = 64, theme: themeProp, framing = "full", follow = true, blink = true,
  animate = true, interactive = true, say, play, label = "Glaux, trợ lý AI của GlauxFlow", onPoke, className, style,
}: Props) {
  // không truyền theme ⇒ theo chế độ sáng/tối của ứng dụng (§9.7: nền tối dùng quầng sáng thay bóng đổ)
  const { dark } = useTheme()
  const theme = themeProp ?? (dark ? "dark" : "light")
  const el = useRef<HTMLDivElement>(null)
  const g = useRef<GlauxInstance | null>(null)
  const poke = useRef(onPoke)
  poke.current = onPoke

  useEffect(() => {
    if (!el.current) return
    const inst = GlauxMascot.create(el.current, {
      expression: expression || "idle", theme, framing, follow, blink, animate, interactive, label,
      onPoke: () => poke.current?.(),
    })
    if (!expression) inst.setState(state as never)
    g.current = inst
    return () => { inst.destroy(); g.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [animate, framing, interactive])

  useEffect(() => {
    const inst = g.current
    if (!inst) return
    if (expression) inst.setExpression(expression)
    else inst.setState(state as never)
  }, [state, expression])

  useEffect(() => {
    g.current?.set("follow", follow).set("blink", blink).set("theme", theme)
  }, [follow, blink, theme])

  useEffect(() => { if (say && g.current) g.current.say(say.text, say.ms) }, [say])
  useEffect(() => { if (play && g.current) g.current.play(play.action) }, [play])

  // Động tác định kỳ cho 3 trạng thái (chủ dự án 02/12): chuyển động nền của thư viện chỉ nhấp nhô ~1,5px nên
  // nhìn như đứng yên. CHỜ: cứ 6–8 s vẫy tay / gật / nhún (luân phiên) · LÀM VIỆC: gật đầu mỗi 2,4 s · HOÀN THÀNH:
  // thư viện tự nhảy một cái. Tắt khi người dùng bật giảm chuyển động hoặc khi Glaux là ảnh tĩnh.
  const mode = expression ? (expression === "idle" ? "idle" : expression === "focus" ? "working" : "") : state === "idle" ? "idle" : state === "working" ? "working" : ""
  useEffect(() => {
    if (!animate || !mode || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return
    const IDLE: GlauxAction[] = ["wave", "nod", "squish"]
    let i = 0
    let t = 0
    const next = () => {
      const inst = g.current
      if (inst && !document.hidden) inst.play(mode === "working" ? "nod" : IDLE[i++ % IDLE.length])
      t = window.setTimeout(next, mode === "working" ? 2400 : 6000 + Math.random() * 2000)
    }
    t = window.setTimeout(next, mode === "working" ? 600 : 1800)
    return () => window.clearTimeout(t)
  }, [mode, animate])

  // contain: mỗi khung vẽ của Glaux không kéo bố cục / vẽ lại cả trang (đo 02/12: giảm ~10% CPU).
  // Glaux CÓ bong bóng thoại (prop `say`) thì bỏ "paint": paint-containment cắt mọi thứ vẽ tràn khung, mà bong bóng
  // nằm phía trên đầu Glaux ⇒ bị cắt mất nửa trên (lỗi 03/12 ở đồng xu trang /about).
  return <div ref={el} className={className} style={{ width: size, contain: say ? "layout style" : "layout paint style", ...style }} />
}

/**
 * Glaux TOÀN THÂN, đứng yên (chủ dự án 02/12: trang nghiệp vụ dùng hình toàn thân, không dùng bản cắt cận mặt).
 * Vẽ một lần bằng thư viện (animate: false) nên đúng theme: nền tối có quầng sáng, nền sáng có bóng đổ.
 * Đổi biểu cảm/theme ⇒ vẽ lại (key).
 */
export function GlauxStill({ expression = "idle", size = 24, theme, className = "", label }: { expression?: GlauxExpression; size?: number; theme?: "light" | "dark"; className?: string; label?: string }) {
  const { dark } = useTheme()
  const t = theme ?? (dark ? "dark" : "light")
  return (
    <span className={`inline-block shrink-0 ${className}`} aria-hidden={label ? undefined : true}>
      <Glaux key={`${expression}-${t}`} expression={expression} size={size} theme={t} animate={false} interactive={false} follow={false} blink={false} label={label ?? "Glaux"} />
    </span>
  )
}

/** @deprecated dùng GlauxStill (toàn thân). Giữ lại cho chỗ cần avatar rất nhỏ. */
export function GlauxFace({ expression, size = 22, className = "" }: { expression: GlauxExpression; size?: number; className?: string }) {
  return <img src={`/glaux/glaux-${expression}-face.svg`} width={size} height={Math.round((size * 418) / 512)} alt="" aria-hidden="true" className={`inline-block shrink-0 ${className}`} />
}
