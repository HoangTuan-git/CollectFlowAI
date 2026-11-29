import { NavLink, Outlet } from "react-router-dom"
import { useAuth } from "@/auth/AuthContext"
import { ROLE_LABEL } from "@/components/format"

interface Item { to: string; label: string; admin?: boolean }
const ITEMS: Item[] = [
  { to: "/", label: "Tổng quan" },
  { to: "/cases", label: "Hồ sơ công nợ" },
  { to: "/agent", label: "AI Agent Workspace" },
  { to: "/approvals", label: "Phê duyệt" },
  { to: "/payments", label: "Thanh toán thử" },
  { to: "/admin/policies", label: "Chính sách", admin: true },
  { to: "/admin/data-sources", label: "Nguồn dữ liệu", admin: true },
  { to: "/admin/audit", label: "Nhật ký", admin: true },
  { to: "/admin/settings", label: "Cài đặt", admin: true },
]

export default function AppLayout() {
  const { user, logout } = useAuth()
  const isAdmin = user?.role === "admin"
  // Ẩn menu theo vai trò chỉ để tiện dùng; backend vẫn chặn quyền.
  const items = ITEMS.filter((i) => !i.admin || isAdmin)
  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col bg-slate-900 text-slate-200">
        <div className="px-4 py-4">
          <div className="text-lg font-bold text-white">CollectFlow AI</div>
          <div className="text-xs text-slate-400">Thu hồi công nợ B2B (demo)</div>
        </div>
        <nav className="flex-1 space-y-0.5 px-2">
          {items.map((i) => (
            <NavLink
              key={i.to}
              to={i.to}
              end={i.to === "/"}
              className={({ isActive }) => `block rounded-md px-3 py-2 text-sm ${isActive ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              {i.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-800 p-3 text-xs">
          <div className="font-medium text-white">{user?.full_name}</div>
          <div className="text-slate-400">{user ? ROLE_LABEL[user.role] : ""}</div>
          <button onClick={logout} className="mt-2 rounded-md bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700">Đăng xuất</button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-6">
        <Outlet />
      </main>
    </div>
  )
}
