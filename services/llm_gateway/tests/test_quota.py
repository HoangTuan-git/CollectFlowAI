"""Hạn mức AI theo tháng (03/12): tổng doanh nghiệp + phần chia từng nhân viên; hết ⇒ chặn gọi AI (429 user_quota/company_quota)."""
from datetime import datetime, timedelta

from collectflow_common import auth
from llm_service import quota
from llm_service.models import LlmTaskLog
from tests.keys import PRIV, svc_token
from tests.test_gateway import fake_genai  # noqa: F401


def _svc():
    return {"Authorization": f"Bearer {svc_token()}"}


def _user(uid="u-admin", role="admin"):
    return {"Authorization": f"Bearer {auth.sign(PRIV, 't', {'typ': 'user', 'sub': uid, 'role': role}, 5)}"}


MSG = {"messages": [{"role": "user", "content": "hi"}]}


def test_quota_off_by_default_does_not_block(client, fake_genai):  # noqa: F811
    r = client.post("/api/v1/generate", headers=_svc(), json={**MSG, "user_id": "u1"})
    assert r.status_code == 200
    assert client.get("/api/ai-quota/me", headers=_user("u1", "finance_staff")).json()["enabled"] is False


def test_user_quota_blocks_and_logs_user(client, db, fake_genai):  # noqa: F811
    assert client.put("/api/admin/ai-quota", headers=_user(), json={"monthly_total": 10}).status_code == 200
    assert client.put("/api/admin/ai-quota/users/u1", headers=_user(), json={"monthly_quota": 2}).status_code == 200
    for _ in range(2):
        assert client.post("/api/v1/generate", headers=_svc(), json={**MSG, "user_id": "u1"}).status_code == 200
    r = client.post("/api/v1/generate", headers=_svc(), json={**MSG, "user_id": "u1"})
    assert r.status_code == 429 and r.json()["code"] == "user_quota" and fake_genai.n == 2
    # nhân viên chưa được chia ⇒ 0 lượt; lượt hệ thống (không user_id) chỉ trừ tổng
    assert client.post("/api/v1/generate", headers=_svc(), json={**MSG, "user_id": "u2"}).json()["code"] == "user_quota"
    assert client.post("/api/v1/generate", headers=_svc(), json=MSG).status_code == 200
    me = client.get("/api/ai-quota/me", headers=_user("u1", "finance_staff")).json()
    assert (me["quota"], me["used"], me["remaining"]) == (2, 2, 0)
    s = client.get("/api/admin/ai-quota", headers=_user()).json()
    assert s["used_total"] == 3 and s["used_system"] == 1 and s["allocated"] == 2 and s["unallocated"] == 8


def test_company_quota_blocks_everyone(client, db, fake_genai):  # noqa: F811
    client.put("/api/admin/ai-quota", headers=_user(), json={"monthly_total": 1})
    client.put("/api/admin/ai-quota/users/u1", headers=_user(), json={"monthly_quota": 1})
    assert client.post("/api/v1/generate", headers=_svc(), json=MSG).status_code == 200
    r = client.post("/api/v1/generate", headers=_svc(), json={**MSG, "user_id": "u1"})
    assert r.status_code == 429 and r.json()["code"] == "company_quota"


def test_allocation_cannot_exceed_total_and_total_not_below_allocated(client):
    client.put("/api/admin/ai-quota", headers=_user(), json={"monthly_total": 10})
    client.put("/api/admin/ai-quota/users/u1", headers=_user(), json={"monthly_quota": 6})
    assert client.put("/api/admin/ai-quota/users/u2", headers=_user(), json={"monthly_quota": 5}).status_code == 422
    assert client.put("/api/admin/ai-quota/users/u2", headers=_user(), json={"monthly_quota": 4}).status_code == 200
    assert client.put("/api/admin/ai-quota", headers=_user(), json={"monthly_total": 9}).status_code == 422
    assert client.put("/api/admin/ai-quota/users/u1", headers=_user(), json={"monthly_quota": -1}).status_code == 422


def test_only_admin_users_manage_quota(client):
    assert client.get("/api/admin/ai-quota", headers=_user("s", "finance_staff")).status_code == 403
    assert client.put("/api/admin/ai-quota", headers=_user("s", "finance_staff"), json={"monthly_total": 5}).status_code == 403
    assert client.get("/api/admin/ai-quota", headers=_svc()).status_code == 403
    assert client.get("/api/admin/ai-quota").status_code == 401


def test_usage_counts_only_current_month(db):
    db.add(LlmTaskLog(model="m", status="ok", user_id="u1", at=datetime.utcnow() - timedelta(days=40)))
    db.add(LlmTaskLog(model="m", status="failed", user_id="u1"))
    db.commit()
    assert quota.used(db, "u1") == 1


def test_k15_manager_cannot_manage_ai_quota(client):
    """K15: hạn mức AI là cấu hình HỆ THỐNG ⇒ chỉ admin; Kế toán trưởng (quyền tài chính cao nhất) không."""
    m = _user("u-m", "manager")
    assert client.get("/api/admin/ai-quota", headers=m).status_code == 403
    assert client.put("/api/admin/ai-quota", headers=m, json={"monthly_total": 10}).status_code == 403
    assert client.get("/api/admin/ai-quota", headers=_user()).status_code == 200
