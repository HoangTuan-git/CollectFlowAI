"""customer-service (D15 M4): nhập CSV khách/hợp đồng (chuyển từ monolith), tra cứu nội bộ, phép chiếu đồ thị có owners
hỏi case-service (không gọi HTTP trong giao dịch ghi; case sập ⇒ chiếu lại sau, không mất)."""
from sqlalchemy import select

from collectflow_common.projq import process
from customer_service import events
from customer_service.models import PRODUCER, Customer, Outbox, Pending
from tests.conftest import STAFF, svc

CUS = "code,name,contact_ref,assigned_staff_email\nKH-T1,[TEST] Một,t@example.invalid,staff@demo.local\nKH-T2,[TEST] Hai,,\n"
CON = "code,customer_code,start_date,end_date\nHD-T1,KH-T1,2026-01-01,\nHD-T2,KH-T2,2026-01-01,2025-01-01\nHD-T3,KH-X,2026-01-01,\n"


def _imp(client, h, entity, text):
    return client.post(f"/api/admin/imports/{entity}", headers=h, files={"file": (f"{entity}.csv", text.encode())})


def test_import_customers_contracts_with_row_errors(client, admin_h, manager_h, db):
    r = _imp(client, manager_h, "customers", CUS + "KH-T3,[TEST] Ba,,nobody@demo.local\n").json()
    assert r["created"] == 2 and r["errors"][0]["row"] == 4 and "nhân viên" in r["errors"][0]["message"]
    assert db.scalar(select(Customer).where(Customer.code == "KH-T1")).assigned_staff_id == STAFF
    r = _imp(client, manager_h, "contracts", CON).json()
    assert r["created"] == 1 and [e["row"] for e in r["errors"]] == [3, 4]
    again = _imp(client, manager_h, "customers", CUS).json()
    assert again["created"] == 0 and "đã tồn tại" in again["errors"][0]["message"]
    assert db.query(Outbox).filter_by(type="audit.recorded").count() == 3


def test_staff_cannot_import(client, staff_h, db):
    assert _imp(client, staff_h, "customers", CUS).status_code == 403
    assert db.query(Outbox).filter_by(type="audit.recorded").count() == 1          # forbidden ghi audit


def test_internal_lookup_by_code_and_id_needs_scope(client, admin_h, manager_h, staff_h):
    _imp(client, manager_h, "customers", CUS)
    _imp(client, manager_h, "contracts", CON)
    r = client.post("/api/internal/lookup", headers=svc("customer:read"), json={"contract_codes": ["HD-T1"]}).json()
    assert r["contracts"][0]["customer_code"] == "KH-T1" and r["customers"][0]["assigned_staff_id"] == STAFF
    c = client.get("/api/internal/contracts/by-code/HD-T1", headers=svc("customer:read")).json()
    assert c["customer_code"] == "KH-T1"
    assert client.get("/api/internal/contracts/by-code/NOPE", headers=svc("customer:read")).status_code == 404
    assert client.post("/api/internal/lookup", headers=svc("case:read"), json={}).status_code == 403
    assert client.post("/api/internal/lookup", headers=staff_h, json={}).status_code == 403


def test_projection_owners_from_case_retry_when_case_down(client, admin_h, manager_h, db, fakes):
    _imp(client, manager_h, "customers", CUS)
    _imp(client, manager_h, "contracts", CON)
    cid = db.scalar(select(Customer.id).where(Customer.code == "KH-T1"))
    fakes["case"].owners_by_customer[cid] = [STAFF]
    fakes["case"].down = True
    assert process(db, Pending, Outbox, PRODUCER, events.project)["processed"] == 0          # case sập ⇒ chưa chiếu
    assert db.query(Outbox).filter_by(type="graph.upsert").count() == 0
    fakes["case"].down = False
    assert process(db, Pending, Outbox, PRODUCER, events.project)["processed"] == 3          # thử lại ⇒ đủ
    ups = [o.envelope["data"] for o in db.query(Outbox).filter_by(type="graph.upsert")]
    node = next(p["node"] for p in ups if p["id"] == cid)
    assert node["owners"] == [STAFF] and not any("amount" in p["node"] for p in ups)
    con = next(p for p in ups if p["label"] == "Contract")
    assert con["edges"][0]["rel"] == "HAS_CONTRACT"


def test_scope_changed_event_reprojects(db, fakes):
    from collectflow_common.events import Envelope
    db.add(Customer(id="cu1", code="KH-Z", name="[TEST] Z"))
    db.commit()
    events.on_scope_changed(db, Envelope("case.scope_changed", "case", "c1", {"customer_id": "cu1", "contract_id": None}))
    db.commit()
    fakes["case"].owners_by_customer["cu1"] = ["u-9"]
    process(db, Pending, Outbox, PRODUCER, events.project)
    up = db.query(Outbox).filter_by(type="graph.upsert").one().envelope["data"]
    assert up["node"]["owners"] == ["u-9"]


def test_graph_export_requires_scope(client, admin_h, manager_h):
    _imp(client, manager_h, "customers", CUS)
    assert client.get("/api/internal/graph/export", headers=svc("customer:read")).status_code == 403
    ex = client.get("/api/internal/graph/export", headers=svc("customer:graph")).json()
    assert {p["label"] for p in ex["projections"]} == {"Customer"}


# ---------- phân công (03/12; K15): người phụ trách mặc định của khách — CHỈ Kế toán trưởng (admin chỉ xem)
def test_manager_lists_and_sets_customer_assignee(client, admin_h, manager_h, staff_h, db):
    _imp(client, manager_h, "customers", "code,name,contact_ref,assigned_staff_email\nKH-P1,Khách P1,a@example.invalid,\n")
    cus = db.scalar(select(Customer).where(Customer.code == "KH-P1"))
    assert client.get("/api/admin/customers", headers=admin_h).status_code == 403    # K22: admin không xem khách
    lst = client.get("/api/admin/customers", headers=manager_h)
    assert lst.status_code == 200 and any(c["code"] == "KH-P1" and c["assigned_staff_id"] is None for c in lst.json())
    assert client.get("/api/admin/customers", headers=staff_h).status_code == 403
    assert client.get("/api/admin/customers", headers=manager_h).status_code == 200
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=admin_h, json={"staff_id": STAFF}).status_code == 403
    r = client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=manager_h, json={"staff_id": STAFF})
    assert r.status_code == 200 and r.json()["assigned_staff_id"] == STAFF
    db.expire_all()
    assert db.get(Customer, cus.id).assigned_staff_id == STAFF
    assert db.scalar(select(Pending).where(Pending.entity_id == cus.id)) is not None          # chiếu lại đồ thị
    audits = [o.envelope["data"] for o in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    assert any(a["action"] == "set_assignee" and a["after"]["assigned_staff_id"] == STAFF for a in audits)
    # người nhận bị khoá / không tồn tại / staff tự đổi ⇒ chặn
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=manager_h, json={"staff_id": "u-khoa"}).status_code == 422
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=manager_h, json={"staff_id": "u-ma"}).status_code == 422
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=staff_h, json={"staff_id": STAFF}).status_code == 403
    assert client.patch("/api/admin/customers/khong-co/assignee", headers=manager_h, json={"staff_id": STAFF}).status_code == 404

    # quản trị hệ thống không được nhận phụ trách hồ sơ (K15)
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=manager_h, json={"staff_id": "u-admin"}).status_code == 422
    assert client.patch(f"/api/admin/customers/{cus.id}/assignee", headers=manager_h, json={"staff_id": "u-manager"}).status_code == 200


def test_k15_manager_can_import_staff_cannot(client, manager_h, staff_h):
    assert _imp(client, manager_h, "customers", CUS).status_code == 200
    assert _imp(client, staff_h, "customers", CUS).status_code == 403