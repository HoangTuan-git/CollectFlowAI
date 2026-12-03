// K15 — tách biệt nhiệm vụ. Ẩn/hiện theo vai trò CHỈ để tiện dùng; quyền thật kiểm ở backend (tầng nghiệp vụ từng service).
// finance_staff: nghiệp vụ trên hồ sơ của mình · manager (Kế toán trưởng): nghiệp vụ trên mọi hồ sơ, duyệt chuyển cấp,
// duyệt chính sách/tài liệu, phân công · admin (Quản trị hệ thống): người dùng, cấu hình, dữ liệu — KHÔNG quyền tài chính.
import { useAuth } from "@/auth/AuthContext"
import type { Role } from "@/api/types"

export const isFinance = (r?: string | null) => r === "finance_staff" || r === "manager"
export const isManager = (r?: string | null) => r === "manager"
export const isSysAdmin = (r?: string | null) => r === "admin"
export const seesAll = (r?: string | null) => r === "admin" || r === "manager"

/** Người dùng hiện tại được làm thao tác GHI nghiệp vụ (phản hồi, chứng cứ, đề xuất, điều tra…)? admin ⇒ chỉ xem. */
export function useCanWrite(): boolean {
  const { user } = useAuth()
  return isFinance(user?.role)
}

export function useRole(): Role | undefined {
  return useAuth().user?.role
}
