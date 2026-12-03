"""audit-report-service (M5): audit tập trung từ mọi service qua Redis, nhận lặp không ghi hai lần; K22: Quản trị xem phần
nghiệp vụ, quản trị hệ thống xem phần hệ thống & bảo mật."""
from collectflow_common.broker import InMemoryBroker
from collectflow_common.events import Envelope, stream_of
from report_service.consumer import make_consumer
from report_service.db import SessionLocal
from report_service.models import AuditLog
from tests.keys import token


def _h(sub, role):
    return {"Authorization": f"Bearer {token(sub, role)}"}


def test_audit_from_many_services_exactly_once(client, db):
    b = InMemoryBroker()
    evs = [Envelope("audit.recorded", "approval", "p1", {"action": "approve_blocked", "entity": "proposal", "entity_id": "p1"},
                    actor_id="u1"),
           Envelope("audit.recorded", "identity", "u2", {"action": "login", "entity": "user", "entity_id": "u2"}, actor_id="u2"),
           Envelope("user.upserted", "identity", "u2", {"id": "u2"})]                     # không phải audit ⇒ bỏ qua
    for e in evs:
        b.publish(stream_of(e.producer), e.to_fields())
    b.publish(stream_of("approval"), evs[0].to_fields())                                  # giao lặp
    make_consumer(SessionLocal, b).run_once()
    assert db.query(AuditLog).count() == 2
    rows = client.get("/api/audit-logs", headers=_h("a", "admin")).json() +         client.get("/api/audit-logs", headers=_h("m", "manager")).json()                   # K22: mỗi vai trò một phần
    assert {r["action"] for r in rows} == {"approve_blocked", "login"} and {r["producer"] for r in rows} == {"approval", "identity"}
    assert client.get("/api/audit-logs", params={"action": "login"}, headers=_h("a", "admin")).json()[0]["entity_id"] == "u2"


def test_staff_forbidden_and_denial_recorded(client, db):
    assert client.get("/api/audit-logs", headers=_h("s", "finance_staff")).status_code == 403
    assert client.get("/api/audit-logs").status_code == 401
    assert db.query(AuditLog).filter_by(action="forbidden", actor_id="s").count() == 1


def test_listens_to_every_service_that_owns_data():
    """D15 M4: thiếu stream của một service ⇒ audit của nó mất âm thầm (lỗi tìm ra ở cụm test M4)."""
    from report_service.consumer import PRODUCERS
    want = {"case", "ledger", "customer", "identity", "document", "approval", "payment", "agent", "kg-rag", "llm-gateway"}
    assert want <= set(PRODUCERS) and "monolith" not in PRODUCERS


def test_k15_manager_reads_audit_logs(client, db):
    """K15: nhật ký kiểm toán — quản trị hệ thống + Kế toán trưởng; nhân viên tài chính không."""
    assert client.get("/api/audit-logs", headers=_h("m", "manager")).status_code == 200
    assert client.get("/api/audit-logs", headers=_h("a", "admin")).status_code == 200


def _log(db, producer, entity, action, **kw):
    from collectflow_common.ids import new_id
    db.add(AuditLog(id=new_id(), producer=producer, entity=entity, action=action, **kw))


def test_k22_audit_split_business_vs_system(client, db):
    """K22: Quản trị thấy NGHIỆP VỤ + thay đổi người dùng (giám sát admin) + truy cập hồ sơ người khác; quản trị hệ thống
    thấy HỆ THỐNG & BẢO MẬT (đăng nhập, sai mật khẩu, thay đổi người dùng, mọi lượt bị từ chối) — không thấy nghiệp vụ."""
    _log(db, "approval", "proposal", "approve")
    _log(db, "ledger", "payments", "import")
    _log(db, "payment", "payment_request", "issue")
    _log(db, "identity", "user", "login")
    _log(db, "identity", "user", "login_failed")
    _log(db, "identity", "user", "update", before={"role": "finance_staff"}, after={"role": "manager"})
    _log(db, "case", "debt_case", "forbidden_case_access")
    _log(db, "document", "document", "forbidden")
    db.commit()

    def seen(role):
        rows = client.get("/api/audit-logs", headers=_h("x", role)).json()
        return {(r["entity"], r["action"]): r["category"] for r in rows}

    mgr, adm = seen("manager"), seen("admin")
    assert mgr == {("proposal", "approve"): "nghiep_vu", ("payments", "import"): "nghiep_vu",
                   ("payment_request", "issue"): "nghiep_vu", ("user", "update"): "nguoi_dung",
                   ("debt_case", "forbidden_case_access"): "bao_mat"}
    assert adm == {("user", "login"): "bao_mat", ("user", "login_failed"): "bao_mat", ("user", "update"): "nguoi_dung",
                   ("debt_case", "forbidden_case_access"): "bao_mat", ("document", "forbidden"): "bao_mat"}
    # lọc theo entity/action vẫn nằm TRONG phần của vai trò
    assert client.get("/api/audit-logs", params={"entity": "proposal"}, headers=_h("a", "admin")).json() == []
    assert client.get("/api/audit-logs", params={"action": "login"}, headers=_h("m", "manager")).json() == []
