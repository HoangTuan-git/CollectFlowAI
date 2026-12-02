"""Phép chiếu đồ thị sau D15 M4: case (DebtCase, CustomerResponse, Evidence, Staff), ledger (Invoice, Payment, Agreement,
Dispute), customer (Customer, Contract) — mỗi service chiếu thực thể CỦA MÌNH; owners của nút ledger/customer HỎI case
(B8). API nội bộ cho document-service/kg-rag. Không Neo4j, không Gemini (chuyển từ backend/tests/test_graph.py)."""
import pytest
from sqlalchemy import select

from collectflow_common import auth
from collectflow_common.projq import REBUILD, pending_count
from case_service import cases, graph
from case_service.models import Evidence, Outbox, Pending, User
from tests.core import CORE, fakes


@pytest.fixture()
def staff(seeded):
    return seeded.scalar(select(User).where(User.email == "staff@demo.local"))


def _events(db, type_=None):
    db.expire_all()
    q = select(Outbox).order_by(Outbox.seq)
    if type_:
        q = q.where(Outbox.type == type_)
    return [r.envelope for r in db.scalars(q)]


def _export():
    from case_service.db import SessionLocal as C
    from customer_service import events as cue
    from customer_service.db import SessionLocal as Cu
    from ledger_service import events as le
    from ledger_service.db import SessionLocal as L
    with C() as a, L() as b, Cu() as c:
        return graph.project(a, None) + le.project(b, None) + cue.project(c, None)


def test_seed_marks_rebuild_and_first_process_emits_every_entity(seeded):
    assert seeded.scalar(select(Pending).where(Pending.entity == REBUILD, Pending.processed_at.is_(None)))
    CORE.process_graph()
    assert pending_count(seeded, Pending) == 0
    up = _events(seeded, "graph.upsert")
    labels = [e["data"]["label"] for e in up]
    assert labels.count("DebtCase") == 12 and labels.count("Staff") == 3 and "Invoice" not in labels   # Invoice: ledger
    src = _events(seeded, "chunk.source_upserted")
    assert src and all(e["data"]["source_type"] == "response" and e["data"]["scope"]["owners"] for e in src)


def test_no_money_and_no_payment_status_in_projections(seeded):
    exp = _export()
    assert {p["label"] for p in exp} >= {"Customer", "Contract", "Invoice", "Payment", "DebtCase", "CustomerResponse"}
    for p in exp:
        assert not any("amount" in k or "balance" in k for k in p["node"]), p
        if p["label"] in ("Payment", "PaymentRequest"):
            assert "status" not in p["node"], p
        for e in p["edges"]:
            assert not any("amount" in k for k in e["props"])


def test_core_edges_with_provenance_and_owners_from_case(seeded):
    from collectflow_common.ids import det_id
    exp = _export()
    rels = {e["rel"] for p in exp for e in p["edges"]}
    for rel in ("HAS_CONTRACT", "HAS_INVOICE", "PAID_BY", "HAS_CASE", "HAS_RESPONSE", "HAS_AGREEMENT", "HAS_DISPUTE",
                "ASSIGNED_TO"):
        assert rel in rels, rel
    inv = next(p for p in exp if p["label"] == "Invoice" and p["node"]["invoice_no"] == "INV-1001")
    assert inv["src"] == f"invoices:{inv['id']}" and inv["edges"][0]["rel"] == "HAS_INVOICE"
    staff = det_id("user", "staff@demo.local")
    for label in ("Invoice", "Contract", "Customer", "Payment"):            # owners do case-service quyết (B8)
        assert all(p["node"]["owners"] == [staff] for p in exp if p["label"] == label), label


def test_incremental_events_upsert_and_delete(seeded, staff):
    CORE.process_graph()
    n0 = len(_events(seeded))
    r = cases.add_response(seeded, staff, "CF-1006", "Tuần sau trả INV-1006.", "email")
    assert any(e["data"]["source_id"] == r.id for e in _events(seeded, "chunk.source_upserted"))   # cùng giao dịch
    e = cases.add_evidence(seeded, staff, "CF-1006", "note", note="Gọi điện xác nhận")
    assert pending_count(seeded, Pending) > 0
    CORE.process_graph()
    new = _events(seeded)[n0:]
    assert {("CustomerResponse", r.id), ("Evidence", e.id)} <= {(x["data"].get("label"), x["data"].get("id")) for x in new}
    seeded.delete(seeded.get(Evidence, e.id))
    seeded.commit()
    CORE.process_graph()
    assert any(x["data"]["id"] == e.id for x in _events(seeded, "graph.delete"))


def test_owner_change_emits_scope_changed_and_reprojects_ledger(seeded, staff):
    """Đổi người phụ trách ⇒ case phát case.scope_changed (cùng giao dịch) ⇒ ledger chiếu lại owners của hoá đơn."""
    from collectflow_common.events import Envelope
    from collectflow_common.ids import det_id
    from case_service.models import DebtCase
    from ledger_service import events as le
    from ledger_service.models import Outbox as LO
    CORE.process_graph()
    c = seeded.scalar(select(DebtCase).where(DebtCase.code == "CF-1006"))
    c.owner_id = det_id("user", "staff2@demo.local")
    seeded.commit()
    ev = [e for e in _events(seeded, "case.scope_changed") if e["data"]["case_id"] == c.id]
    assert ev and ev[-1]["data"]["invoice_id"] == c.invoice_id
    le.on_scope_changed(CORE.led_db, Envelope("case.scope_changed", "case", c.id, ev[-1]["data"]))
    CORE.led_db.commit()
    CORE.process_graph()
    CORE.led_db.expire_all()
    ups = [o.envelope["data"] for o in CORE.led_db.query(LO).filter_by(type="graph.upsert") if o.envelope["data"]["id"] == c.invoice_id]
    assert ups[-1]["node"]["owners"] == [det_id("user", "staff2@demo.local")]


def test_failed_batch_is_retried(seeded, staff, monkeypatch):
    CORE.process_graph()
    cases.add_response(seeded, staff, "CF-1006", "x y z", "email")

    def boom(*a, **k):
        raise RuntimeError("projection hỏng")

    monkeypatch.setattr(graph, "_project_one", boom)
    from collectflow_common.projq import process
    assert "error" in process(seeded, Pending, Outbox, "case", graph.project)
    seeded.expire_all()
    row = seeded.scalar(select(Pending).where(Pending.processed_at.is_(None)))
    assert row.attempts == 1 and "projection hỏng" in row.last_error
    monkeypatch.undo()
    assert process(seeded, Pending, Outbox, "case", graph.project)["processed"] > 0
    assert pending_count(seeded, Pending) == 0


# ---------- API nội bộ (document-service, kg-rag)
def _svc(scopes):
    return {"Authorization": f"Bearer {auth.sign(fakes.PRIV, fakes.KID, {'typ': 'service', 'sub': 'svc:document', 'scope': scopes}, 5)}"}


def test_internal_refs_resolve_scope_and_errors(client, db, staff_h):
    from collectflow_common.ids import det_id
    h = _svc("case:refs")
    staff_id, staff2_id = det_id("user", "staff@demo.local"), det_id("user", "staff2@demo.local")
    ok = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff_id, "role": "finance_staff",
                                                                     "case_ref": "CF-1006"}).json()
    assert (ok["case_code"], ok["contract_code"], ok["customer_code"], ok["owners"]) == ("CF-1006", "HD-06", "KH-06", [staff_id])
    assert ok["invoice_no"] == "INV-1006"
    r = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff2_id, "role": "finance_staff",
                                                                    "case_ref": "CF-1006"})
    assert r.status_code == 404                                         # B8: luật phạm vi một chỗ, kèm audit
    bad = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff_id, "role": "finance_staff",
                                                                      "case_ref": "CF-1001", "contract_code": "HD-02"})
    assert bad.status_code == 422 and "không khớp" in bad.json()["detail"]
    con = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff_id, "role": "finance_staff",
                                                                      "contract_code": "HD-02"}).json()
    assert con["customer_code"] == "KH-02" and con["owners"] == [staff_id]
    sc = client.get(f"/api/internal/scope/{staff_id}", headers=h).json()
    assert "CF-1001" in sc["case_codes"] and "HD-06" in sc["contract_codes"] and "KH-06" in sc["customer_codes"]
    assert client.get(f"/api/internal/scope/{staff2_id}", headers=h).json()["case_codes"] == []
    assert client.get(f"/api/internal/scope/{staff_id}", headers=staff_h).status_code == 403   # người dùng ≠ dịch vụ
    assert client.get("/api/internal/graph/export", headers=h).status_code == 403
    assert client.get("/api/internal/graph/export", headers=_svc("case:graph")).json()["projections"]
    own = client.post("/api/internal/owners", headers=_svc("case:read"), json={"contract_ids": [ok["contract_id"]]}).json()
    assert own["contracts"][ok["contract_id"]] == [staff_id]
    assert client.post("/api/internal/owners", headers=h, json={}).status_code == 403
