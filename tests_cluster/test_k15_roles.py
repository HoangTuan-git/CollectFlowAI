"""K15 trên CỤM (qua api-gateway): quản trị HỆ THỐNG không có quyền nghiệp vụ tài chính; Kế toán trưởng thấy mọi hồ sơ,
duyệt trong hạn mức RIÊNG; mọi lần bị chặn có audit. Cần seed identity có `manager@demo.local` (seed_demo K15)."""


def test_k15_role_matrix_via_gateway(api, admin, manager, staff):
    assert api.get("/me", headers=manager).json()["role"] == "manager"
    # admin: xem được, không làm nghiệp vụ
    assert api.get("/cases", headers=admin).status_code == 200
    assert api.post("/cases/CF-1006/investigate", headers=admin, json={"mode": "rules"}).status_code == 403
    assert api.post("/cases/CF-1006/responses", headers=admin, json={"text": "[TEST] x", "channel": "email"}).status_code == 403
    assert api.post("/proposals", headers=admin, json={"case_id": "CF-1006", "type": "stop_reminder",
                                                       "reason": "[TEST] k15"}).status_code == 403
    # manager: thấy mọi hồ sơ (kể cả của staff2), không quản lý người dùng / trạng thái hệ thống
    assert len(api.get("/cases", headers=manager).json()) >= len(api.get("/cases", headers=staff).json())
    assert api.get("/admin/users", headers=manager).status_code == 200          # xem danh bạ để phân công
    assert api.patch("/admin/users/x", headers=manager, json={"approval_limit": 1}).status_code == 403
    assert api.get("/admin/status", headers=manager).status_code == 403
    assert api.get("/audit-logs", headers=manager).status_code == 200
    assert api.get("/admin/users", headers=admin).status_code == 200
