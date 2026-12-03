"""ledger-service (D15 M4): nhập CSV sổ (mã hợp đồng hỏi customer), API nội bộ theo scope (staff KHÔNG gọi thẳng — B8),
snapshot hỏi ĐỒNG BỘ case + payment (không trả lời ⇒ 503, không mặc định — docs/08 §3), phép chiếu không mang tiền."""
from sqlalchemy import select

from collectflow_common.projq import process
from ledger_service import events
from ledger_service.models import PRODUCER, Invoice, Outbox, Pending
from tests.conftest import hdr, svc

ADMIN = hdr("u-admin", "admin")
MANAGER = hdr("u-manager", "manager")   # K22: nhập CSV chỉ Quản trị
INV = "invoice_no,contract_code,amount,due_date\n[TEST]-1,HD-01,5000000,2026-11-01\n[TEST]-2,XX-9,1,2026-11-01\n"
PAY = "invoice_no,provider,provider_ref,amount,status,verified_at\n[TEST]-1,bank,TB-1,2000000,SUCCESS,2026-11-02T10:00:00\n"


def _imp(client, entity, text, h=MANAGER):
    return client.post(f"/api/admin/imports/{entity}", headers=h, files={"file": ("x.csv", text.encode())})


def _inv(db):
    db.expire_all()
    return db.scalar(select(Invoice).where(Invoice.invoice_no == "[TEST]-1"))


def test_import_invoice_resolves_contract_at_customer(client, db):
    r = _imp(client, "invoices", INV).json()
    assert r["created"] == 1 and r["errors"][0]["row"] == 3 and "XX-9" in r["errors"][0]["message"]
    assert _inv(db).contract_id == "con-HD-01"
    assert _imp(client, "customers", "code,name\n").status_code == 422          # khách/hợp đồng ở customer-service
    assert _imp(client, "invoices", INV, hdr("u-staff", "finance_staff")).status_code == 403
    assert _imp(client, "payments", PAY, ADMIN).status_code == 403              # K22: quản trị hệ thống không nhập TIỀN


def test_evaluate_and_snapshot_inputs_are_synchronous(client, db, fakes):
    _imp(client, "invoices", INV)
    _imp(client, "payments", PAY)
    i = _inv(db)
    ev = client.post("/api/internal/invoices/evaluate", headers=svc("ledger:read"), json={"invoice_ids": [i.id]}).json()
    x = ev["invoices"][i.id]["evaluation"]
    assert x["balance"] == 3_000_000 and x["recommended"] == "collect_remaining"
    fakes["case"].latest[i.id] = {"received_at": "2026-11-29T09:00:00", "claims_paid": True, "intents": []}
    x = client.post("/api/internal/invoices/evaluate", headers=svc("ledger:read"), json={"invoice_ids": [i.id]}).json()
    assert x["invoices"][i.id]["evaluation"]["recommended"] == "request_evidence"     # lời khai từ case (D14)
    for who in ("case", "payment"):
        fakes[who].down = True
        r = client.post("/api/internal/rules/check-action", headers=svc("rules:check"),
                        json={"invoice_id": i.id, "action": "collect_remaining", "amount": 1})
        assert r.status_code == 503, who                                                 # KHÔNG coi là 0/rỗng
        fakes[who].down = False


def test_internal_routes_need_their_scope(client, db):
    _imp(client, "invoices", INV)
    i = _inv(db)
    staff = hdr("u-staff", "finance_staff")
    for path in (f"/api/internal/invoices/{i.id}", f"/api/internal/invoices/{i.id}/payments", "/api/internal/rules/meta"):
        assert client.get(path, headers=staff).status_code == 403, path                 # staff đi qua case-service
        assert client.get(path, headers=svc("rules:check")).status_code == 403, path
        assert client.get(path, headers=svc("ledger:read")).status_code == 200, path
    body = {"invoice_id": i.id, "provider_ref": "MOCK-X", "amount": 1}
    assert client.post("/api/internal/payments/record", headers=svc("ledger:read"), json=body).status_code == 403  # B1
    assert client.post("/api/internal/invoices/evaluate", headers=svc("ledger:read"),
                       json={"invoice_ids": ["khong-co"]}).status_code == 404


def test_record_settled_idempotent_and_emits_once(client, db):
    _imp(client, "invoices", INV)
    i = _inv(db)
    body = {"invoice_id": i.id, "case_id": "c-1", "provider_ref": "MOCK-1", "amount": 5_000_000}
    a = client.post("/api/internal/payments/record", headers=svc("ledger:payments:write"), json=body).json()
    b = client.post("/api/internal/payments/record", headers=svc("ledger:payments:write"), json=body).json()
    assert a["payment_id"] == b["payment_id"] and a["balance"] == 0
    db.expire_all()
    rec = [o.envelope["data"] for o in db.query(Outbox).filter_by(type="payment.recorded")]
    assert len(rec) == 1 and rec[0]["case_id"] == "c-1"


def test_projection_owners_from_case_and_no_money(client, db, fakes):
    _imp(client, "invoices", INV)
    _imp(client, "payments", PAY)
    i = _inv(db)
    fakes["case"].owner_map[i.id] = ["u-staff"]
    process(db, Pending, Outbox, PRODUCER, events.project)
    ups = [o.envelope["data"] for o in db.query(Outbox).filter_by(type="graph.upsert")]
    assert {p["label"] for p in ups} == {"Invoice", "Payment"}
    assert all(p["node"]["owners"] == ["u-staff"] for p in ups)
    assert not any("amount" in p["node"] or "status" in p["node"] for p in ups if p["label"] == "Payment")
    ex = client.get("/api/internal/graph/export", headers=svc("ledger:graph")).json()["projections"]
    assert len(ex) == 2
    assert client.get("/api/internal/graph/export", headers=svc("ledger:read")).status_code == 403


def test_k15_manager_imports_ledger_csv(client, db):
    """K15: nhập CSV sổ = tích hợp dữ liệu ⇒ quản trị hệ thống + Kế toán trưởng; nhân viên tài chính không."""
    r = _imp(client, "invoices", INV, hdr("u-manager", "manager"))
    assert r.status_code == 200 and r.json()["created"] == 1
