"""identity-service (M1): đăng nhập, JWT RS256 kiểm bằng JWKS, quản lý người dùng (403 + audit), token dịch vụ, API nội bộ."""
from sqlalchemy import select

from collectflow_common.auth import JwtVerifier
from collectflow_common.ids import det_id
from identity_service.models import Outbox, User
from tests.conftest import PW, login


def _verifier(client):
    doc = client.get("/.well-known/jwks.json").json()
    return JwtVerifier("http://identity/.well-known/jwks.json", http_get=lambda url: doc)


def test_login_issues_rs256_token_verifiable_by_jwks(client):
    r = client.post("/api/auth/login", json={"email": "Staff@demo.local ", "password": PW}).json()
    assert r["user"]["role"] == "finance_staff" and r["user"]["approval_limit"] == 5_000_000
    p = _verifier(client).principal(r["access_token"])
    assert p.id == det_id("user", "staff@demo.local") and p.role == "finance_staff" and not p.is_service
    assert client.get("/api/me", headers={"Authorization": f"Bearer {r['access_token']}"}).json()["email"] == "staff@demo.local"


def test_wrong_password_401_and_audited(client, db):
    assert client.post("/api/auth/login", json={"email": "staff@demo.local", "password": "sai"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "khong@co", "password": "x"}).status_code == 401
    acts = [r.envelope["data"]["action"] for r in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    assert acts.count("login_failed") == 2


def test_staff_cannot_manage_users_and_denial_is_audited(client, db):
    h = login(client, "staff@demo.local")
    assert client.get("/api/admin/users", headers=h).status_code == 403
    assert client.post("/api/admin/users", headers=h, json={"email": "x@y", "password": "12345678", "full_name": "X",
                                                            "role": "admin"}).status_code == 403
    rows = [r.envelope["data"] for r in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    assert sum(1 for d in rows if d["action"] == "forbidden") == 2


def test_admin_crud_emits_user_events_without_password(client, db):
    h = login(client, "admin@demo.local")
    u = client.post("/api/admin/users", headers=h, json={"email": "[TEST]-a@demo.local", "password": "12345678",
                                                         "full_name": "[TEST] A", "role": "finance_staff",
                                                         "approval_limit": 1000}).json()
    assert client.patch(f"/api/admin/users/{u['id']}", headers=h, json={"approval_limit": 2000}).json()["approval_limit"] == 2000
    ev = [r.envelope for r in db.scalars(select(Outbox).where(Outbox.type == "user.upserted", Outbox.aggregate_id == u["id"]))]
    assert ev and ev[-1]["data"]["approval_limit"] == 2000
    assert all("password_hash" not in e["data"] for e in ev)
    assert client.post("/api/admin/users", headers=h, json={"email": "[test]-a@demo.local", "password": "12345678",
                                                            "full_name": "X", "role": "admin"}).status_code == 409
    assert client.patch(f"/api/admin/users/{u['id']}", headers=h, json={"approval_limit": -1}).status_code == 422


def test_deactivated_user_token_stops_working(client, db):
    h_admin = login(client, "admin@demo.local")
    h = login(client, "staff2@demo.local")
    sid = det_id("user", "staff2@demo.local")
    client.patch(f"/api/admin/users/{sid}", headers=h_admin, json={"active": False})
    assert client.get("/api/me", headers=h).status_code == 401
    assert client.post("/api/auth/login", json={"email": "staff2@demo.local", "password": PW}).status_code == 401


def test_service_token_scopes_and_internal_users(client):
    bad = client.post("/api/internal/token", json={"client_id": "case", "client_secret": "sai"})
    assert bad.status_code == 401
    over = client.post("/api/internal/token", json={"client_id": "case", "client_secret": "bi-mat-test-case",
                                                    "scope": "ledger:payments:write"})
    assert over.status_code == 401                                   # xin scope không được phép
    tok = client.post("/api/internal/token", json={"client_id": "case", "client_secret": "bi-mat-test-case",
                                                   "scope": "identity:users:read"}).json()["access_token"]
    p = _verifier(client).principal(tok)
    assert p.is_service and p.scopes == {"identity:users:read"} and p.id == "svc:case"
    hs = {"Authorization": f"Bearer {tok}"}
    sid = det_id("user", "staff@demo.local")
    one = client.get(f"/api/internal/users/{sid}", headers=hs).json()
    assert one["approval_limit"] == 5_000_000 and "password_hash" not in one
    by_email = client.get("/api/internal/users", headers=hs, params={"emails": "staff@demo.local,admin@demo.local"}).json()
    assert {u["email"] for u in by_email} == {"staff@demo.local", "admin@demo.local"}
    # token NGƯỜI DÙNG không đọc được API nội bộ; token dịch vụ không dùng được route người dùng
    assert client.get(f"/api/internal/users/{sid}", headers=login(client, "admin@demo.local")).status_code == 403
    assert client.get("/api/me", headers=hs).status_code == 401


def test_seed_upsert_keeps_existing_id(db):
    from identity_service import service
    old = db.scalar(select(User).where(User.email == "staff@demo.local")).id
    service.upsert_seed_user(db, "id-khac", "staff@demo.local", "pw2-xyz", "NV", "finance_staff", 1)
    db.commit()
    assert db.scalar(select(User).where(User.email == "staff@demo.local")).id == old


def test_admin_resets_password_min_length(client, db):
    """03/12: nút "Đặt lại mật khẩu" ở trang Cài đặt — mật khẩu tối thiểu 8 ký tự (cả lúc tạo), mật khẩu cũ hết dùng,
    nhật ký ghi có đổi mật khẩu nhưng KHÔNG lưu mật khẩu."""
    h = login(client, "admin@demo.local")
    sid = det_id("user", "staff2@demo.local")
    assert client.patch(f"/api/admin/users/{sid}", headers=h, json={"password": "ngan"}).status_code == 422
    assert client.post("/api/admin/users", headers=h, json={"email": "[TEST]-b@demo.local", "password": "1234567",
                                                            "full_name": "[TEST] B", "role": "finance_staff"}).status_code == 422
    assert client.patch(f"/api/admin/users/{sid}", headers=h, json={"password": "MatKhauMoi-2026"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "staff2@demo.local", "password": PW}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "staff2@demo.local", "password": "MatKhauMoi-2026"}).status_code == 200
    rows = [r.envelope["data"] for r in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    upd = [d for d in rows if d["action"] == "update" and d["entity_id"] == sid]
    assert upd and upd[-1]["after"]["password_changed"] is True and "MatKhauMoi" not in str(rows)


def test_k15_roles_manager_exists_and_only_admin_manages_users(client, db):
    """K15 tách biệt nhiệm vụ: 3 vai trò; CHỈ quản trị hệ thống quản lý người dùng — Kế toán trưởng (quyền tài chính
    cao nhất) không tự tạo tài khoản/đổi hạn mức được; admin tạo được tài khoản vai trò `manager`."""
    r = client.post("/api/auth/login", json={"email": "manager@demo.local", "password": PW}).json()
    assert r["user"]["role"] == "manager" and r["user"]["approval_limit"] == 100_000_000
    hm = {"Authorization": f"Bearer {r['access_token']}"}
    assert client.get("/api/admin/users", headers=hm).status_code == 200        # XEM danh bạ (phân công) — được
    assert client.post("/api/admin/users", headers=hm, json={"email": "[TEST]-y@demo.local", "password": "12345678",
                                                             "full_name": "[TEST] Y", "role": "manager"}).status_code == 403
    mid = det_id("user", "manager@demo.local")
    assert client.patch(f"/api/admin/users/{mid}", headers=hm, json={"approval_limit": 10**12}).status_code == 403
    ha = login(client, "admin@demo.local")
    u = client.post("/api/admin/users", headers=ha, json={"email": "[TEST]-m@demo.local", "password": "12345678",
                                                          "full_name": "[TEST] M", "role": "manager",
                                                          "approval_limit": 50_000_000})
    assert u.status_code == 201 and u.json()["role"] == "manager"
    assert client.post("/api/admin/users", headers=ha, json={"email": "[TEST]-x@demo.local", "password": "12345678",
                                                             "full_name": "[TEST] X", "role": "ke_toan"}).status_code == 422


def test_k15_demo_seed_has_three_roles_admin_limit_zero():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py").read_text(encoding="utf-8")
    assert '("manager@demo.local", "Kế toán trưởng (demo)", "manager", 100_000_000)' in src
    assert '("admin@demo.local", "Quản trị hệ thống (demo)", "admin", 0)' in src
