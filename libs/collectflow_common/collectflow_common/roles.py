"""Danh mục VAI TRÒ người dùng (K15 — tách biệt nhiệm vụ). Chỉ là hằng số + phép thử vai trò, không chứa nghiệp vụ.

- `finance_staff` — Nhân viên tài chính: làm việc trên hồ sơ CỦA MÌNH, duyệt trong hạn mức.
- `manager`       — "Quản trị" (Kế toán trưởng / Giám đốc — hiển thị "Quản trị" từ K22): nghiệp vụ cấp cao trên MỌI hồ sơ,
                    duyệt trong hạn mức RIÊNG, duyệt chuyển cấp, nhập dữ liệu, chính sách, phân công, nhật ký nghiệp vụ.
- `admin`         — Quản trị HỆ THỐNG (IT): người dùng, trạng thái hệ thống, đồ thị/chỉ mục, nhật ký hệ thống & bảo mật.
                    K22 — quyền TỐI THIỂU: KHÔNG có quyền nghiệp vụ tài chính nào và KHÔNG xem dữ liệu nghiệp vụ (hồ sơ,
                    số dư, đề xuất, thanh toán, tài liệu) — đọc theo phạm vi hồ sơ như một người không phụ trách hồ sơ nào.

Không vai trò nào được vượt hạn mức duyệt (luật ở Rule Engine `ledger_service/engine.py::check_approval`)."""
from __future__ import annotations

ADMIN = "admin"
MANAGER = "manager"
STAFF = "finance_staff"
ROLES = (ADMIN, MANAGER, STAFF)

FINANCE_ROLES = (MANAGER, STAFF)        # được làm nghiệp vụ tài chính (trong phạm vi hồ sơ)
SEE_ALL_ROLES = (MANAGER,)              # xem được mọi hồ sơ (K22: admin KHÔNG xem dữ liệu nghiệp vụ)
DATA_ROLES = (MANAGER,)                 # nhập dữ liệu CSV / mở hồ sơ quá hạn / tài liệu nghiệp vụ (K22: dữ liệu tiền ⇒ không cho IT)
AUDIT_ROLES = (ADMIN, MANAGER)          # xem nhật ký — K22: mỗi vai trò một PHẦN (report_service.routes.audit_scope)

LABELS = {ADMIN: "Quản trị hệ thống", MANAGER: "Quản trị", STAFF: "Nhân viên tài chính"}


def sees_all(role: str | None) -> bool:
    return role in SEE_ALL_ROLES


def is_finance(role: str | None) -> bool:
    return role in FINANCE_ROLES


def is_manager(role: str | None) -> bool:
    return role == MANAGER


def is_admin(role: str | None) -> bool:
    return role == ADMIN
