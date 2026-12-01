"""M1: identity-service (đăng nhập, JWT RS256 qua JWKS, người dùng) + llm-gateway (lối ra duy nhất tới Gemini)."""
import time


def _poll(fn, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.5)
    return False


def test_login_and_me_served_by_identity(api, staff):
    me = api.get("/me", headers=staff).json()
    assert me["email"] == "staff@demo.local" and me["role"] == "finance_staff"
    assert api.post("/auth/login", json={"email": "staff@demo.local", "password": "sai-mat-khau"}).status_code == 401


def test_monolith_accepts_identity_token_rejects_garbage(api, staff):
    assert api.get("/cases", headers=staff).status_code == 200
    assert api.get("/cases", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_identity_denial_reaches_monolith_audit_via_redis(api, staff, admin):
    def n_forbidden():
        return sum(1 for x in api.get("/audit-logs", headers=admin).json() if x["action"] == "forbidden")
    before = n_forbidden()
    assert api.get("/admin/users", headers=staff).status_code == 403       # identity từ chối + ghi audit.recorded
    ok = _poll(lambda: n_forbidden() > before)
    assert ok, "sự kiện audit.recorded từ identity chưa tới audit_logs của monolith"


def test_admin_user_change_propagates_to_monolith_replica(api, admin):
    import uuid
    email = f"[test]-{uuid.uuid4().hex[:6]}@demo.local"
    u = api.post("/admin/users", headers=admin, json={"email": email, "password": "matkhau-123", "full_name": "[TEST] NV",
                                                      "role": "finance_staff", "approval_limit": 1000}).json()
    tok = api.post("/auth/login", json={"email": email, "password": "matkhau-123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert api.get("/cases", headers=h).json() == []                     # chưa được giao hồ sơ nào
    api.patch(f"/admin/users/{u['id']}", headers=admin, json={"active": False})
    assert api.get("/me", headers=h).status_code == 401                   # identity chặn ngay
    assert _poll(lambda: api.get("/cases", headers=h).status_code == 401), "monolith chưa nhận user.upserted (active=false)"


def test_llm_status_via_gateway_without_key(api, admin, staff):
    st = api.get("/admin/status", headers=admin).json()
    assert st["llm"]["configured"] is False and "unreachable" not in st["llm"]   # monolith → llm-gateway bằng token dịch vụ OK
    r = api.post("/cases/CF-1002/investigate", headers=staff, json={"mode": "llm"}).json()
    assert r["status"] == "failed" and r["result"]["proposal_id"] is None
