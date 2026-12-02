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

  return <div ref={el} className={className} style={{ width: size, ...style }} />
}

/** Ảnh tĩnh cận mặt (danh sách, avatar, toast). Không chạy JS, không tốn CPU. */
export function GlauxFace({ expression, size = 22, className = "" }: { expression: GlauxExpression; size?: number; className?: string }) {
  return <img src={`/glaux/glaux-${expression}-face.svg`} width={size} height={Math.round((size * 418) / 512)} alt="" aria-hidden="true" className={`inline-block shrink-0 ${className}`} />
}
