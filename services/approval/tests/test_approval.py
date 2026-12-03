"""approval-service (M3) — luật chuyển từ monolith tests/test_api.py (TC-10, đổi dữ liệu giữa lúc tạo và lúc duyệt,
sai trạng thái, chỉ Kế toán trưởng duyệt chuyển cấp — K15, phạm vi staff) + bất biến mới của D15 (agent không duyệt được, service phụ
thuộc sập ⇒ không duyệt, B5 lưu đủ, sự kiện không mang tiền)."""
from sqlalchemy import select

from approval_service.models import Approval, Outbox
from tests.conftest import hdr
from tests.keys import KID, PRIV


def _new(client, h, case="CF-1012", type_="collect_remaining", amount=2_500_000):
    r = client.post("/api/proposals", headers=h, json={"case_id": case, "type": type_, "amount": amount, "reason": "thu"})
    assert r.status_code == 201, r.text
    return r.json()


def _events(db, t):
    return [r.envelope["data"] for r in db.scalars(select(Outbox).where(Outbox.type == t).order_by(Outbox.seq))]


def test_non_collect_proposal_drops_amount(client, staff_h):
    assert _new(client, staff_h, type_="stop_reminder", amount=999)["amount"] is None   # Rule Engine chuẩn hoá


def test_full_approve_records_b5_and_advances_case(client, db, staff_h, fakes):
    p = _new(client, staff_h)
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).json()["status"] == "PENDING_APPROVAL"
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h, json={"note": "ok"}).json()
    assert r["status"] == "APPROVED"
    a = db.scalar(select(Approval))
    assert (a.approver_id, a.approver_role, a.approver_limit) == ("u-staff", "finance_staff", 5_000_000)
    assert (a.policy_code, a.policy_version, a.policy_version_id) == ("POL-01", "v1", "pv-POL-01")
    assert (a.before_status, a.after_status) == ("PENDING_APPROVAL", "APPROVED") and a.rule_result["status"] == "PASS"
    assert fakes["core"].advanced == [("case-12", "PROPOSED", "u-staff")]
    dec = _events(db, "approval.decided")[-1]
    assert dec["decision"] == "APPROVED" and dec["policy"]["code"] == "POL-01"
    for g in _events(db, "graph.upsert"):
        assert "amount" not in g["node"]                                  # B10


def test_tc10_staff_over_limit_403_and_audit(client, db, staff_h):
    p = _new(client, staff_h, amount=6_000_000)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    assert r.status_code == 403
    assert any(e["action"] == "approve_blocked" for e in _events(db, "audit.recorded"))


def test_fresh_limit_from_identity_not_token(client, staff_h, fakes):
    """Token không mang quyết định hạn mức: identity vừa hạ hạn mức ⇒ 403; identity sập ⇒ 503, không duyệt."""
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    fakes["identity"].down = True
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 503
    fakes["identity"].down = False
    fakes["identity"].limits["u-staff"] = ("finance_staff", 0)
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 403


def test_approve_rechecks_rules_on_fresh_snapshot(client, staff_h, fakes):
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    fakes["core"].approval_block["inv-12"] = "Đã có giao dịch SUCCESS mới ⇒ số dư đổi."
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    assert r.status_code == 409 and "số dư đổi" in r.json()["detail"]


def test_open_request_blocks_submit(client, staff_h, fakes):
    p = _new(client, staff_h)
    fakes["core"].block["inv-12"] = "Hóa đơn có yêu cầu thanh toán đang mở."
    r = client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    assert r.status_code == 409 and "đang mở" in r.json()["detail"]


def test_wrong_state_and_escalate_only_manager(client, staff_h, admin_h, manager_h):
    p = _new(client, staff_h)
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 409    # còn DRAFT
    e = _new(client, staff_h, case="CF-1008", type_="escalate_approval", amount=None)
    client.post(f"/api/proposals/{e['id']}/submit", headers=staff_h)
    assert client.post(f"/api/proposals/{e['id']}/approve", headers=staff_h).status_code == 403
    assert client.post(f"/api/proposals/{e['id']}/approve", headers=admin_h).status_code == 403     # K15: IT không duyệt
    assert client.post(f"/api/proposals/{e['id']}/approve", headers=manager_h).json()["status"] == "APPROVED"


def test_staff2_cannot_see_or_use_others_proposal(client, staff_h, staff2_h):
    p = _new(client, staff_h)
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff2_h).status_code == 404
    assert client.get("/api/proposals", headers=staff2_h).json() == []
    assert len(client.get("/api/proposals", headers=staff_h).json()) == 1


def test_agent_cannot_approve_or_reject(client, staff_h):
    """Lớp chặn hạ tầng (docs/08 §6.3): mọi lời gọi duyệt mang X-Agent-Run-Id bị 403."""
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    agent_h = {**staff_h, "X-Agent-Run-Id": "run-1"}
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=agent_h).status_code == 403
    assert client.post(f"/api/proposals/{p['id']}/reject", headers=agent_h).status_code == 403
    created = client.post("/api/proposals", headers=agent_h, json={"case_id": "CF-1012", "type": "stop_reminder",
                                                                   "reason": "x"}).json()
    assert created["agent_run_id"] == "run-1"                            # agent ĐƯỢC tạo đề xuất (ghi vết lượt chạy)


def test_reject_and_monolith_down(client, staff_h, fakes):
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    assert client.post(f"/api/proposals/{p['id']}/reject", headers=staff_h, json={"note": "không"}).json()["status"] == "REJECTED"
    fakes["core"].down = True
    assert client.post("/api/proposals", headers=staff_h, json={"case_id": "CF-1012", "type": "stop_reminder",
                                                               "reason": "x"}).status_code == 503


def test_internal_api_for_payment_service(client, staff_h):
    from collectflow_common import auth
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    svc = {"Authorization": f"Bearer {auth.sign(PRIV, KID, {'typ': 'service', 'sub': 'svc:payment', 'scope': 'approval:read'}, 5)}"}
    one = client.get(f"/api/internal/proposals/{p['id']}", headers=svc).json()
    assert one["status"] == "APPROVED" and one["invoice_id"] == "inv-12" and one["approved"]["approver_id"] == "u-staff"
    assert client.get(f"/api/internal/proposals/{p['id']}", headers=staff_h).status_code == 403
    by_case = client.get("/api/internal/proposals", params={"case_id": "case-12"}, headers=svc).json()
    assert len(by_case["proposals"]) == 1 and by_case["approvals"][0]["decision"] == "APPROVED"
    assert client.get("/api/internal/proposals/pending-count", headers=svc).json()["count"] == 0


# ---------- K15: ma trận quyền (admin = quản trị HỆ THỐNG, manager = Kế toán trưởng)
def test_k15_admin_has_no_financial_action_on_proposals(client, db, staff_h, admin_h):
    """Admin XEM được (chỉ đọc) nhưng không tạo/gửi/duyệt/từ chối — kể cả số tiền nhỏ; mỗi lần bị chặn có audit."""
    r = client.post("/api/proposals", headers=admin_h, json={"case_id": "CF-1012", "type": "stop_reminder", "reason": "x"})
    assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]
    p = _new(client, staff_h, amount=1_000)
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=admin_h).status_code == 403
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=admin_h).status_code == 403
    assert client.post(f"/api/proposals/{p['id']}/reject", headers=admin_h).status_code == 403
    assert client.get(f"/api/proposals/{p['id']}", headers=admin_h).json()["status"] == "PENDING_APPROVAL"
    assert len(client.get("/api/proposals", headers=admin_h).json()) == 1                 # xem mọi đề xuất (chỉ đọc)
    assert sum(1 for e in _events(db, "audit.recorded") if e["action"] == "forbidden") >= 4
    assert db.scalar(select(Approval)) is None


def test_k15_manager_sees_all_and_approves_within_own_limit(client, db, staff_h, manager_h, fakes):
    """Kế toán trưởng: thấy và duyệt hồ sơ của nhân viên khác; vượt hạn mức RIÊNG ⇒ 403 như mọi người duyệt."""
    assert len(client.get("/api/proposals", headers=manager_h).json()) == 0
    p = _new(client, staff_h, amount=60_000_000)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    assert client.get("/api/proposals", headers=manager_h).json()[0]["id"] == p["id"]
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=manager_h)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    a = db.scalar(select(Approval))
    assert (a.approver_role, a.approver_limit) == ("manager", 100_000_000)
    big = _new(client, staff_h, case="CF-1008", amount=150_000_000)
    client.post(f"/api/proposals/{big['id']}/submit", headers=staff_h)
    assert client.post(f"/api/proposals/{big['id']}/approve", headers=manager_h).status_code == 403
    assert client.post(f"/api/proposals/{big['id']}/reject", headers=manager_h).status_code == 403
    m = _new(client, manager_h, case="CF-1009", type_="stop_reminder", amount=None)         # manager tự tạo trên hồ sơ người khác
    assert m["status"] == "DRAFT"


def test_k15_role_changed_to_admin_after_token_cannot_approve(client, staff_h, fakes):
    """Vai trò TƯƠI từ identity: token còn ghi finance_staff nhưng identity đã đổi sang admin ⇒ 403."""
    p = _new(client, staff_h)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    fakes["identity"].limits["u-staff"] = ("admin", 10**12)
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]
