import { Navigate, Route, Routes, useLocation } from "react-router-dom"
import { lazy, Suspense, type ReactNode } from "react"
import { useAuth } from "@/auth/AuthContext"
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
function RequireAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user?.role === "admin" ? <>{children}</> : <Navigate to="/" replace />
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
        <Route index element={<Dashboard />} />
        <Route path="cases" element={<CaseList />} />
        <Route path="cases/:id" element={<CaseDetailPage />} />
        <Route path="agent" element={<AgentWorkspace />} />
        {/* K11 — điều tra hàng loạt: danh sách lô + tiến độ từng lô */}
        <Route path="agent/batches" element={<AgentBatches />} />
        <Route path="agent/batches/:id" element={<AgentBatchDetail />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="payments" element={<Payments />} />
        <Route path="admin/policies" element={<RequireAdmin><Policies /></RequireAdmin>} />
        <Route path="admin/data-sources" element={<RequireAdmin><DataSources /></RequireAdmin>} />
        <Route path="admin/audit" element={<RequireAdmin><AuditLog /></RequireAdmin>} />
        <Route path="admin/assignments" element={<RequireAdmin><Assignments /></RequireAdmin>} />
        <Route path="admin/settings" element={<RequireAdmin><Settings /></RequireAdmin>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
