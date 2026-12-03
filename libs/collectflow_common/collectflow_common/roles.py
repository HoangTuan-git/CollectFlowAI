"""Danh mục VAI TRÒ người dùng (K15 — tách biệt nhiệm vụ). Chỉ là hằng số + phép thử vai trò, không chứa nghiệp vụ.

- `finance_staff` — Nhân viên tài chính: làm việc trên hồ sơ CỦA MÌNH, duyệt trong hạn mức.
- `manager`       — Kế toán trưởng / Giám đốc: nghiệp vụ cấp cao trên MỌI hồ sơ, duyệt trong hạn mức RIÊNG, duyệt chuyển cấp.
- `admin`         — Quản trị HỆ THỐNG (IT): người dùng, cấu hình, tích hợp dữ liệu; KHÔNG có bất kỳ quyền nghiệp vụ tài chính
                    nào (không điều tra/đề xuất/duyệt/phát hành/ghi phản hồi). Xem dữ liệu CHỈ ĐỌC để hỗ trợ.

Không vai trò nào được vượt hạn mức duyệt (luật ở Rule Engine `ledger_service/engine.py::check_approval`)."""
from __future__ import annotations

ADMIN = "admin"
MANAGER = "manager"
STAFF = "finance_staff"
ROLES = (ADMIN, MANAGER, STAFF)

FINANCE_ROLES = (MANAGER, STAFF)        # được làm nghiệp vụ tài chính (trong phạm vi hồ sơ)
SEE_ALL_ROLES = (ADMIN, MANAGER)        # xem được mọi hồ sơ (admin: CHỈ ĐỌC)
DATA_ROLES = (ADMIN, MANAGER)           # nhập dữ liệu CSV / mở hồ sơ quá hạn
AUDIT_ROLES = (ADMIN, MANAGER)          # xem nhật ký kiểm toán

LABELS = {ADMIN: "Quản trị hệ thống", MANAGER: "Kế toán trưởng", STAFF: "Nhân viên tài chính"}


def sees_all(role: str | None) -> bool:
    return role in SEE_ALL_ROLES


def is_finance(role: str | None) -> bool:
    return role in FINANCE_ROLES


def is_manager(role: str | None) -> bool:
    return role == MANAGER


def is_admin(role: str | None) -> bool:
    return role == ADMIN
