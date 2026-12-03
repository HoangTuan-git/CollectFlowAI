// K15/K22 — tách biệt nhiệm vụ. Ẩn/hiện theo vai trò CHỈ để tiện dùng; quyền thật kiểm ở backend (tầng nghiệp vụ từng service).
// finance_staff: nghiệp vụ trên hồ sơ của mình · manager ("Quản trị"): nghiệp vụ trên mọi hồ sơ, duyệt chuyển cấp, nguồn dữ liệu,
// chính sách/tài liệu, phân công, nhật ký nghiệp vụ · admin (Quản trị hệ thống): người dùng, hạn mức AI, trạng thái hệ thống,
// nhật ký hệ thống — quyền TỐI THIỂU: không quyền tài chính, không xem dữ liệu nghiệp vụ.
import { useAuth } from "@/auth/AuthContext"
import type { Role } from "@/api/types"

export const isFinance = (r?: string | null) => r === "finance_staff" || r === "manager"
export const isManager = (r?: string | null) => r === "manager"
export const isSysAdmin = (r?: string | null) => r === "admin"
export const seesAll = (r?: string | null) => r === "manager"

/** Người dùng hiện tại được làm thao tác GHI nghiệp vụ (phản hồi, chứng cứ, đề xuất, điều tra…)? admin ⇒ chỉ xem. */
export function useCanWrite(): boolean {
  const { user } = useAuth()
  return isFinance(user?.role)
}

export function useRole(): Role | undefined {
  return useAuth().user?.role
}
