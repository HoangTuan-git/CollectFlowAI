import { Navigate, Route, Routes, useLocation } from "react-router-dom"
import { lazy, Suspense, type ReactNode } from "react"
import { useAuth } from "@/auth/AuthContext"
import type { Role } from "@/api/types"
import AppLayout from "@/layouts/AppLayout"
import Login from "@/pages/Login"
import Dashboard from "@/pages/shared/Dashboard"
import CaseList from "@/pages/shared/Cases/CaseList"
import CaseDetailPage from "@/pages/shared/Cases/CaseDetail"
import AgentWorkspace from "@/pages/shared/AgentWorkspace"
import Approvals from "@/pages/shared/Approvals"
import Payments from "@/pages/shared/Payments"
import Policies from "@/pages/admin/Policies"
import DataSources from "@/pages/admin/DataSources"
import AuditLog from "@/pages/admin/AuditLog"
import Settings from "@/pages/admin/Settings"
import Assignments from "@/pages/admin/Assignments"
import VerifyPayment, { LegacyVerifyRedirect } from "@/pages/public/VerifyPayment"
import AgentBatches from "@/pages/shared/AgentBatches"
import AgentBatchDetail from "@/pages/shared/AgentBatches/Detail"

// Trang chủ giới thiệu tách gói riêng (Lenis, CSS trang chủ) để trang nghiệp vụ không phải tải.
const Landing = lazy(() => import("@/pages/Landing"))
const About = lazy(() => import("@/pages/Landing/About"))

// "/" khi chưa đăng nhập là trang chủ giới thiệu; các đường khác chưa đăng nhập ⇒ /login.
function Shell() {
  const { session } = useAuth()
  const { pathname } = useLocation()
  if (session) return <AppLayout />
  if (pathname === "/") return <Suspense fallback={<div style={{ minHeight: "100vh", background: "#111316" }} />}><Landing /></Suspense>
  return <Navigate to="/login" replace />
}
// K15: chặn đường dẫn theo vai trò (chỉ để tiện dùng — backend vẫn kiểm quyền ở tầng nghiệp vụ).
function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth()
  return user?.role && roles.includes(user.role) ? <>{children}</> : <Navigate to="/" replace />
}
const FIN: Role[] = ["finance_staff", "manager"]     // nghiệp vụ tài chính (admin = quản trị hệ thống: không)
const MGR: Role[] = ["manager"]                      // K22: nguồn dữ liệu, chính sách, phân công — chỉ Quản trị
const HIGH: Role[] = ["admin", "manager"]            // nhật ký: mỗi vai trò một phần (backend lọc)

// K22: quản trị hệ thống không có trang nghiệp vụ ⇒ trang chủ của admin là Người dùng & hệ thống
function Home() {
  const { user } = useAuth()
  return user?.role === "admin" ? <Navigate to="/admin/settings" replace /> : <Dashboard />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {/* CÔNG KHAI, không đăng nhập: cổng xác minh yêu cầu thanh toán cho khách */}
      <Route path="/verify" element={<VerifyPayment />} />
      <Route path="/xac-minh" element={<LegacyVerifyRedirect />} />
      {/* CÔNG KHAI: trang Về GlauxFlow (câu chuyện từ cái tên), cùng gói lazy với trang chủ */}
      <Route path="/about" element={<Suspense fallback={<div style={{ minHeight: "100vh", background: "#111316" }} />}><About /></Suspense>} />
      <Route path="/xac-minh/:code" element={<LegacyVerifyRedirect />} />
      <Route element={<Shell />}>
        <Route index element={<Home />} />
        <Route path="cases" element={<RequireRole roles={FIN}><CaseList /></RequireRole>} />
        <Route path="cases/:id" element={<RequireRole roles={FIN}><CaseDetailPage /></RequireRole>} />
        <Route path="agent" element={<RequireRole roles={FIN}><AgentWorkspace /></RequireRole>} />
        {/* K11 — điều tra hàng loạt: danh sách lô + tiến độ từng lô */}
        <Route path="agent/batches" element={<RequireRole roles={FIN}><AgentBatches /></RequireRole>} />
        <Route path="agent/batches/:id" element={<RequireRole roles={FIN}><AgentBatchDetail /></RequireRole>} />
        <Route path="approvals" element={<RequireRole roles={FIN}><Approvals /></RequireRole>} />
        <Route path="payments" element={<RequireRole roles={FIN}><Payments /></RequireRole>} />
        <Route path="admin/policies" element={<RequireRole roles={MGR}><Policies /></RequireRole>} />
        <Route path="admin/data-sources" element={<RequireRole roles={MGR}><DataSources /></RequireRole>} />
        <Route path="admin/audit" element={<RequireRole roles={HIGH}><AuditLog /></RequireRole>} />
        <Route path="admin/assignments" element={<RequireRole roles={MGR}><Assignments /></RequireRole>} />
        <Route path="admin/settings" element={<RequireRole roles={["admin"]}><Settings /></RequireRole>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
