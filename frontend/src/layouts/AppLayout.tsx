import { useEffect, useState, type ReactNode } from "react"
import { NavLink, Outlet, useLocation } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { ROLE_LABEL, displayName } from "@/components/format"
import Logo from "@/components/Logo"
import { useTheme } from "@/theme/ThemeContext"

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
  settings: I(<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>),
  sun: I(<><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>),
  moon: I(<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />),
  out: I(<><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3" /><path d="M10 17l-5-5 5-5M5 12h11" /></>),
  menu: I(<path d="M4 7h16M4 12h16M4 17h16" />),
  close: I(<path d="M6 6l12 12M18 6L6 18" />),
}

interface Item { to: string; label: string; icon: ReactNode; admin?: boolean }
const ITEMS: Item[] = [
  { to: "/", label: "Tổng quan", icon: ICON.home },
  { to: "/cases", label: "Hồ sơ công nợ", icon: ICON.cases },
  { to: "/agent", label: "AI Agent Workspace", icon: ICON.agent },
  { to: "/approvals", label: "Phê duyệt", icon: ICON.approve },
  { to: "/payments", label: "Thanh toán thử", icon: ICON.pay },
  { to: "/admin/policies", label: "Chính sách", icon: ICON.policy, admin: true },
  { to: "/admin/data-sources", label: "Nguồn dữ liệu", icon: ICON.data, admin: true },
  { to: "/admin/audit", label: "Nhật ký", icon: ICON.audit, admin: true },
  { to: "/admin/settings", label: "Cài đặt", icon: ICON.settings, admin: true },
]

export default function AppLayout() {
  const { user, logout } = useAuth()
  const { dark, toggle } = useTheme()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const isAdmin = user?.role === "admin"
  // Ẩn menu theo vai trò chỉ để tiện dùng; backend vẫn chặn quyền.
  const items = ITEMS.filter((i) => !i.admin || isAdmin)
  useEffect(() => { setOpen(false) }, [pathname])
  useEffect(() => { document.title = "GlauxFlow" }, [])

  const nav = (
    <nav className="flex-1 space-y-0.5 overflow-y-auto px-3" aria-label="Điều hướng chính">
      {items.map((i, k) => (
        <div key={i.to}>
          {i.admin && !items[k - 1]?.admin && <div className="px-3 pb-1.5 pt-5 text-[11px] font-semibold uppercase tracking-wider text-muted">Quản trị</div>}
          <NavLink
            to={i.to}
            end={i.to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition ${isActive ? "bg-accent-soft font-semibold text-fg" : "text-muted hover:bg-slate-100 hover:text-fg"}`}
          >
            {({ isActive }) => (<><span className={isActive ? "text-accent" : ""}>{i.icon}</span>{i.label}</>)}
          </NavLink>
        </div>
      ))}
    </nav>
  )
  const brand = (
    <div>
      <Logo height={28} />
      <div className="mt-1 pl-0.5 text-[11px] text-muted">Thu hồi công nợ B2B · demo</div>
    </div>
  )
  const foot = (
    <div className="border-t border-line p-3">
      <div className="flex items-center gap-2.5 rounded-xl px-2 py-1.5">
        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-on-accent">{displayName(user?.full_name).split(" ").pop()?.[0]?.toUpperCase() ?? "?"}</div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-fg">{user?.full_name}</div>
          <div className="text-xs text-muted">{user ? ROLE_LABEL[user.role] : ""}</div>
        </div>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <button onClick={toggle} className="flex items-center justify-center gap-1.5 rounded-lg border border-line px-2 py-1.5 text-xs text-muted transition hover:bg-slate-100 hover:text-fg" aria-label={dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}>
          {dark ? ICON.sun : ICON.moon}{dark ? "Sáng" : "Tối"}
        </button>
        <button onClick={logout} className="flex items-center justify-center gap-1.5 rounded-lg border border-line px-2 py-1.5 text-xs text-muted transition hover:bg-slate-100 hover:text-fg">
          {ICON.out}Đăng xuất
        </button>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-canvas text-fg">
      {/* máy tính: thanh bên cố định */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-line bg-surface lg:flex">
        <div className="px-5 pb-4 pt-5">{brand}</div>
        {nav}
        {foot}
      </aside>

      {/* màn hình hẹp: thanh trên + ngăn kéo */}
      <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-surface/90 px-4 backdrop-blur lg:hidden">
        {brand}
        <button onClick={() => setOpen(true)} className="rounded-lg p-2 text-fg hover:bg-slate-100" aria-label="Mở menu" aria-expanded={open}>{ICON.menu}</button>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85%] flex-col bg-surface shadow-2xl">
            <div className="flex items-center justify-between px-5 pb-4 pt-4">
              {brand}
              <button onClick={() => setOpen(false)} className="rounded-lg p-2 text-fg hover:bg-slate-100" aria-label="Đóng menu">{ICON.close}</button>
            </div>
            {nav}
            {foot}
          </aside>
        </div>
      )}

      <main className="min-w-0 flex-1 px-4 pb-10 pt-20 sm:px-6 lg:px-8 lg:pt-7">
        <div className="mx-auto max-w-7xl">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
