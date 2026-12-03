import { useEffect, useRef, useState, type ReactNode } from "react"
import { Link, NavLink, Outlet, useLocation } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import type { Role } from "@/api/types"
import { ROLE_LABEL, displayName } from "@/components/format"
import Logo, { LogoMark } from "@/components/Logo"
import ThemeSwitch, { ThemeGlyph } from "@/components/ThemeSwitch"

// Icon nét 1.6px, 18px (vẽ tay, không thêm thư viện)
const I = (d: ReactNode) => <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
const ICON = {
  home: I(<><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></>),
  cases: I(<><path d="M4 6a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" /><path d="M8 13h8M8 16.5h5" /></>),
  agent: I(<><path d="M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4z" /><path d="M19 17l.7 1.8L21.5 19.5l-1.8.7L19 22l-.7-1.8-1.8-.7 1.8-.7z" /></>),
  approve: I(<><path d="M9 12l2 2 4-4" /><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z" /></>),
  pay: I(<><rect x="2.5" y="5.5" width="19" height="13" rx="2.5" /><path d="M2.5 10h19M6.5 15h3" /></>),
  policy: I(<><path d="M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></>),
  data: I(<><ellipse cx="12" cy="5.5" rx="7.5" ry="2.5" /><path d="M4.5 5.5v6c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-6M4.5 11.5v6c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-6" /></>),
  audit: I(<><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>),
  assign: I(<><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.6-3.5 3.2-5.5 6.5-5.5s5.9 2 6.5 5.5" /><path d="M16 4.5h5.5M18.75 1.75v5.5" /></>),
  settings: I(<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>),
  out: I(<><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3" /><path d="M10 17l-5-5 5-5M5 12h11" /></>),
  menu: I(<path d="M4 7h16M4 12h16M4 17h16" />),
  close: I(<path d="M6 6l12 12M18 6L6 18" />),
}

// `roles`: vai trò thấy mục (không ghi ⇒ mọi vai trò). K22 — không trùng: Quản trị (manager) có nhóm nghiệp vụ (Chính sách,
// Nguồn dữ liệu, Phân công, Nhật ký nghiệp vụ); quản trị hệ thống (admin) CHỈ có Người dùng & hệ thống + Nhật ký hệ thống.
// `admin: true` = nhóm "Quản trị". Nhãn theo vai trò: `labelFor`.
const FIN: Role[] = ["finance_staff", "manager"]
const MGR: Role[] = ["manager"]
const HIGH: Role[] = ["admin", "manager"]
interface Item { to: string; label: string; icon: ReactNode; admin?: boolean; roles?: Role[]; labelFor?: Partial<Record<Role, string>> }
const ITEMS: Item[] = [
  { to: "/", label: "Tổng quan", icon: ICON.home, roles: FIN },
  { to: "/cases", label: "Hồ sơ công nợ", icon: ICON.cases, roles: FIN },
  { to: "/agent", label: "AI Agent Workspace", icon: ICON.agent, roles: FIN },
  { to: "/agent/batches", label: "Điều tra hàng loạt", icon: ICON.agent, roles: FIN },
  { to: "/approvals", label: "Phê duyệt", icon: ICON.approve, roles: FIN },
  { to: "/payments", label: "Thanh toán", icon: ICON.pay, roles: FIN },
  { to: "/admin/policies", label: "Chính sách", icon: ICON.policy, admin: true, roles: MGR },
  { to: "/admin/data-sources", label: "Nguồn dữ liệu", icon: ICON.data, admin: true, roles: MGR },
  { to: "/admin/assignments", label: "Phân công", icon: ICON.assign, admin: true, roles: MGR },
  { to: "/admin/settings", label: "Người dùng & hệ thống", icon: ICON.settings, admin: true, roles: ["admin"] },
  { to: "/admin/audit", label: "Nhật ký", icon: ICON.audit, admin: true, roles: HIGH,
    labelFor: { manager: "Nhật ký nghiệp vụ", admin: "Nhật ký hệ thống" } },
]

export default function AppLayout() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  // ngăn kéo điện thoại kéo theo ngón tay: drag = độ lệch (px, ≤ 0) so với vị trí mở; null = không kéo
  const [drag, setDrag] = useState<number | null>(null)
  const panel = useRef<HTMLElement>(null)
  const openRef = useRef(open)
  openRef.current = open
  const dragStart = useRef<{ x: number; y: number; open: boolean; axis?: "x" | "y" } | null>(null)
  // tay cầm mép trái (giống NexisHire): lần đầu đủ icon trang đang xem + "›" và nhúc nhích gợi ý; mở menu một lần ⇒ thu mảnh còn "›"
  const [seen, setSeen] = useState(() => { try { return localStorage.getItem("gf-drawer-seen") === "1" } catch { return false } })
  useEffect(() => {
    if (!open || seen) return
    setSeen(true)
    try { localStorage.setItem("gf-drawer-seen", "1") } catch { /* chặn lưu */ }
  }, [open, seen])
  // Ẩn menu theo vai trò chỉ để tiện dùng; backend vẫn chặn quyền.
  const items = ITEMS.filter((i) => !i.roles || (user?.role != null && i.roles.includes(user.role)))   // K15: 3 vai trò
    .map((i) => (user?.role && i.labelFor?.[user.role] ? { ...i, label: i.labelFor[user.role]! } : i))
  const current = items.filter((i) => i.to === "/" ? pathname === "/" : pathname === i.to || pathname.startsWith(i.to + "/"))
    .sort((a, b) => b.to.length - a.to.length)[0]
  useEffect(() => { setOpen(false) }, [pathname])
  useEffect(() => { document.title = "GlauxFlow" }, [])
  // ngăn kéo đang mở/kéo ⇒ đánh dấu <html> để ẩn thanh cuộn nổi của trang (#page-sb, z-index cao nhất) khỏi đè lên menu
  useEffect(() => {
    const on = open || drag !== null
    if (on) document.documentElement.setAttribute("data-drawer-open", "")
    else document.documentElement.removeAttribute("data-drawer-open")
    return () => document.documentElement.removeAttribute("data-drawer-open")
  }, [open, drag])
  // mở ngăn kéo: khoá cuộn trang phía sau + Esc để đóng
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = "hidden"
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false) }
    window.addEventListener("keydown", onKey)
    return () => { document.body.style.overflow = prev; window.removeEventListener("keydown", onKey) }
  }, [open])
  // vuốt: từ mép trái (≤ 24px) sang phải ⇒ kéo ngăn ra; khi đang mở, vuốt sang trái ⇒ kéo vào. Thả quá nửa ⇒ chốt.
  useEffect(() => {
    let cur: number | null = null
    const width = () => panel.current?.offsetWidth ?? 288
    const phone = () => window.matchMedia("(max-width: 767.98px)").matches
    const onStart = (e: TouchEvent) => {
      if (!phone() || e.touches.length !== 1) return
      const t = e.touches[0]
      if (!openRef.current && t.clientX > 24) return
      dragStart.current = { x: t.clientX, y: t.clientY, open: openRef.current }
    }
    const onMove = (e: TouchEvent) => {
      const st = dragStart.current
      if (!st) return
      const t = e.touches[0], dx = t.clientX - st.x, dy = t.clientY - st.y
      if (!st.axis) {
        if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return
        st.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y"
        if (st.axis === "y") { dragStart.current = null; return }
      }
      const w = width()
      cur = Math.max(-w, Math.min(0, st.open ? dx : -w + dx))
      setDrag(cur)
    }
    const onEnd = () => {
      if (dragStart.current && cur !== null) setOpen(cur > -width() / 2)
      dragStart.current = null; cur = null; setDrag(null)
    }
    document.addEventListener("touchstart", onStart, { passive: true })
    document.addEventListener("touchmove", onMove, { passive: true })
    document.addEventListener("touchend", onEnd)
    document.addEventListener("touchcancel", onEnd)
    return () => {
      document.removeEventListener("touchstart", onStart); document.removeEventListener("touchmove", onMove)
      document.removeEventListener("touchend", onEnd); document.removeEventListener("touchcancel", onEnd)
    }
  }, [])

  // rail = thanh dọc thu gọn trên máy tính (chữ ẩn tới khi rê chuột); ngăn kéo mobile luôn hiện chữ
  const nav = (rail: boolean) => (
    <nav className={`no-sb flex-1 space-y-0.5 overflow-y-auto overflow-x-hidden ${rail ? "px-2" : "px-3"}`} aria-label="Điều hướng chính">
      {items.map((i, k) => (
        <div key={i.to}>
          {i.admin && !items[k - 1]?.admin && (rail
            ? <div className="rail-sec relative mx-2 mb-1.5 mt-4 h-4"><span className="rail-line absolute inset-x-0 top-1/2 border-t border-line" /><span className="rail-label relative bg-transparent px-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted">Quản trị</span></div>
            : <div className="px-3 pb-2.5 pt-5 text-[11px] font-semibold uppercase tracking-wider text-muted">Quản trị</div>)}
          <NavLink
            to={i.to}
            end={i.to === "/" || i.to === "/agent"}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl py-2 text-sm transition ${rail ? "px-[16px]" : "px-3"} ${isActive ? "bg-accent-soft font-semibold text-fg" : "text-muted hover:bg-slate-100 hover:text-fg"}`}
          >
            {({ isActive }) => (<><span className={`shrink-0 ${isActive ? "text-accent" : ""}`}>{i.icon}</span><span className={rail ? "rail-label" : ""}>{i.label}</span></>)}
          </NavLink>
        </div>
      ))}
    </nav>
  )
  const brand = (
    <Link to="/" className="block" aria-label="GlauxFlow, về trang chủ">
      <Logo height={28} />
      <div className="mt-1 pl-0.5 text-[11px] text-muted">Thu hồi công nợ B2B · demo</div>
    </Link>
  )
  const initial = displayName(user?.full_name).split(" ").pop()?.[0]?.toUpperCase() ?? "?"
  const foot = (
    <div className="border-t border-line p-3">
      <div className="flex items-center gap-2.5 rounded-xl px-2 py-1.5">
        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-on-accent">{initial}</div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-fg">{user?.full_name}</div>
          <div className="text-xs text-muted">{user ? ROLE_LABEL[user.role] : ""}</div>
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <ThemeSwitch />
        <button onClick={logout} className="flex items-center justify-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-xs text-muted transition hover:bg-slate-100 hover:text-fg">
          {ICON.out}Đăng xuất
        </button>
      </div>
    </div>
  )
  const railBtn = "flex w-full items-center gap-3 rounded-xl px-[16px] py-2 text-sm text-muted transition hover:bg-slate-100 hover:text-fg"
  const railFoot = (
    <div className="rail-foot space-y-0.5 border-t border-line px-2 py-2">
      <div className="rail-me flex items-center gap-3 rounded-xl px-[10px] py-1.5" title={user?.full_name}>
        <div className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-on-accent">{initial}</div>
        <div className="rail-label min-w-0">
          <div className="truncate text-sm font-semibold text-fg">{user?.full_name}</div>
          <div className="text-xs text-muted">{user ? ROLE_LABEL[user.role] : ""}</div>
        </div>
      </div>
      {/* thu gọn: chỉ hình chế độ đang dùng; mở rộng: công tắc 3 nấc */}
      <div className="rail-theme relative flex h-10 items-center px-[17.5px] text-muted">
        <span className="side-mark shrink-0"><ThemeGlyph /></span>
        <ThemeSwitch className="rail-label absolute left-[8px]" />
      </div>
      <button onClick={logout} className={railBtn} title="Đăng xuất">
        <span className="shrink-0">{ICON.out}</span><span className="rail-label">Đăng xuất</span>
      </button>
    </div>
  )

  return (
    <div className="app-glass relative flex min-h-screen bg-canvas text-fg">
      <div className="app-aura" aria-hidden="true"><i /><i /><i /></div>

      {/* máy tính bảng + máy tính (≥ 768px): thanh dọc nổi, bo tròn, thu gọn chỉ icon; rê chuột thì mở đủ (đè lên nội dung) */}
      <aside className="side-rail fixed bottom-3 left-3 top-3 z-40 hidden flex-col overflow-hidden rounded-3xl border border-line bg-surface md:flex">
        <Link to="/" aria-label="GlauxFlow, về trang chủ" className="rail-brand relative flex h-16 shrink-0 items-center px-[19px]">
          <LogoMark size={30} className="side-mark shrink-0" />
          <div className="rail-label absolute left-[19px] top-1/2 -translate-y-1/2"><Logo height={26} /></div>
        </Link>
        {nav(true)}
        {railFoot}
      </aside>

      {/* điện thoại (< 768px): thanh trên + ngăn kéo trượt từ trái (bấm ☰ hoặc vuốt từ mép trái) */}
      <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-surface px-4 md:hidden">
        {brand}
        <button onClick={() => setOpen(true)} className="rounded-lg p-2 text-fg hover:bg-slate-100" aria-label="Mở menu" aria-expanded={open}>{ICON.menu}</button>
      </div>
      <button type="button" onClick={() => setOpen(true)}
        onTouchStart={(e) => { const t = e.touches[0]; dragStart.current = { x: t.clientX, y: t.clientY, open: false } }}
        aria-label={`Mở menu — đang xem ${current?.label ?? "GlauxFlow"}`} aria-expanded={open}
        className={`drawer-handle fixed left-0 top-[42%] z-[35] flex items-center rounded-r-2xl border border-l-0 border-line bg-surface text-accent shadow-lg transition-opacity md:hidden ${
          open || drag !== null ? "pointer-events-none opacity-0" : "opacity-100"} ${seen ? "gap-0 px-0.5 py-3" : "drawer-handle-hint gap-1.5 py-2.5 pl-2.5 pr-2"}`}>
        {!seen && <span className="flex">{current?.icon ?? ICON.home}</span>}
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
      </button>
      {(() => {
        const w = panel.current?.offsetWidth ?? 288
        const shown = drag !== null ? 1 + drag / w : open ? 1 : 0
        return (
          <div className={`fixed inset-0 z-40 md:hidden ${shown > 0 ? "" : "pointer-events-none"}`} role="dialog" aria-modal="true" aria-label="Menu" aria-hidden={!open} inert={!open && drag === null}>
            <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)}
              style={{ opacity: shown, transition: drag !== null ? "none" : "opacity 0.28s ease" }} />
            <aside ref={panel} className="drawer absolute inset-y-2 left-2 flex w-72 max-w-[85%] flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-2xl"
              style={{
                transform: drag !== null ? `translateX(${drag}px)` : open ? "translateX(0)" : "translateX(calc(-100% - 12px))",
                transition: drag !== null ? "none" : "transform 0.3s cubic-bezier(0.2, 0.7, 0.2, 1)",
              }}>
              <div className="flex items-center justify-between px-5 pb-4 pt-4">
                {brand}
                <button onClick={() => setOpen(false)} className="rounded-lg p-2 text-fg hover:bg-slate-100" aria-label="Đóng menu">{ICON.close}</button>
              </div>
              {nav(false)}
              {foot}
            </aside>
          </div>
        )
      })()}

      <main className="relative z-10 min-w-0 flex-1 px-4 pb-10 pt-20 sm:px-6 md:pl-[100px] md:pr-6 md:pt-7 lg:pr-8">
        <div className="mx-auto max-w-7xl">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
