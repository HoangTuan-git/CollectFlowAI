"""audit-report-service (M5): audit tập trung từ mọi service qua Redis, nhận lặp không ghi hai lần, chỉ admin xem."""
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
    rows = client.get("/api/audit-logs", headers=_h("a", "admin")).json()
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
