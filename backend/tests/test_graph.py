"""Monolith sau D15 M2: CHIẾU thực thể của mình thành sự kiện graph.* (outbox, cùng giao dịch) + ảnh chụp cho kg-rag,
API nội bộ cho document-service/kg-rag. Ghi Neo4j/truy xuất/hàng xóm/đối soát đã chuyển sang services/kg_rag
(tests/test_kgrag.py). Không Neo4j, không Gemini."""
import pytest
from sqlalchemy import select

from collectflow_common import auth
from app.graph.outbox import REBUILD
from app.models import Evidence, GraphOutbox, Outbox, User
from app.services import cases, graph
from tests.fakes import KID, PRIV


@pytest.fixture()
def staff(seeded):
    return seeded.scalar(select(User).where(User.email == "staff@demo.local"))


def _events(db, type_=None):
    q = select(Outbox).order_by(Outbox.seq)
    if type_:
        q = q.where(Outbox.type == type_)
    return [r.envelope for r in db.scalars(q)]


def test_seed_marks_rebuild_and_first_process_emits_every_entity(seeded):
    assert seeded.scalar(select(GraphOutbox).where(GraphOutbox.entity == REBUILD, GraphOutbox.processed_at.is_(None)))
    res = graph.process_outbox(seeded)
    assert res.get("rebuild") is True and graph.pending(seeded) == 0
    up = _events(seeded, "graph.upsert")
    labels = [e["data"]["label"] for e in up]
    assert labels.count("DebtCase") == 12 and "Document" not in labels and "Chunk" not in labels   # M2: đã chuyển
    assert len(up) == len(graph.export(seeded))
    # phản hồi khách demo ⇒ nguồn đoạn văn cho kg-rag (cùng giao dịch seed)
    src = _events(seeded, "chunk.source_upserted")
    assert src and all(e["data"]["source_type"] == "response" and e["data"]["scope"]["owners"] for e in src)


def test_no_money_and_no_payment_status_in_projections(seeded):
    for p in graph.export(seeded):
        assert not any("amount" in k or "balance" in k for k in p["node"]), p
        if p["label"] in ("Payment", "PaymentRequest"):
            assert "status" not in p["node"], p
        for e in p["edges"]:
            assert not any("amount" in k for k in e["props"])


def test_core_edges_with_provenance(seeded):
    exp = graph.export(seeded)
    rels = {e["rel"] for p in exp for e in p["edges"]}
    for rel in ("HAS_CONTRACT", "HAS_INVOICE", "PAID_BY", "HAS_CASE", "HAS_RESPONSE",   # HAS_PAYMENT_REQUEST: payment-service
                "HAS_AGREEMENT", "HAS_DISPUTE", "ASSIGNED_TO"):
        assert rel in rels, rel
    inv = next(p for p in exp if p["label"] == "Invoice" and p["node"]["invoice_no"] == "INV-1001")
    assert inv["src"] == f"invoices:{inv['id']}" and inv["edges"][0]["rel"] == "HAS_INVOICE"


def test_incremental_events_upsert_and_delete(seeded, staff):
    graph.process_outbox(seeded)
    n0 = len(_events(seeded))
    r = cases.add_response(seeded, staff, "CF-1006", "Tuần sau trả INV-1006.", "email")
    assert any(e["data"]["source_id"] == r.id for e in _events(seeded, "chunk.source_upserted"))   # cùng giao dịch
    e = cases.add_evidence(seeded, staff, "CF-1006", "note", note="Gọi điện xác nhận")
    assert graph.pending(seeded) > 0
    graph.process_outbox(seeded)
    new = _events(seeded)[n0:]
    assert {("CustomerResponse", r.id), ("Evidence", e.id)} <= {(x["data"].get("label"), x["data"].get("id")) for x in new}
    seeded.delete(seeded.get(Evidence, e.id))
    seeded.commit()
    graph.process_outbox(seeded)
    assert any(x["data"]["id"] == e.id for x in _events(seeded, "graph.delete"))


def test_failed_batch_is_retried(seeded, staff, monkeypatch):
    graph.process_outbox(seeded)
    cases.add_response(seeded, staff, "CF-1006", "x y z", "email")

    def boom(*a, **k):
        raise RuntimeError("projection hỏng")

    monkeypatch.setattr(graph, "emit_projection", boom)
    assert "error" in graph.process_outbox(seeded)
    row = seeded.scalar(select(GraphOutbox).where(GraphOutbox.processed_at.is_(None)))
    assert row.attempts == 1 and "projection hỏng" in row.last_error
    monkeypatch.undo()
    assert graph.process_outbox(seeded)["processed"] > 0 and graph.pending(seeded) == 0


# ---------- API nội bộ (document-service, kg-rag)
def _svc(scopes):
    return {"Authorization": f"Bearer {auth.sign(PRIV, KID, {'typ': 'service', 'sub': 'svc:document', 'scope': scopes}, 5)}"}


def test_internal_refs_resolve_scope_and_errors(client, db, staff_h):
    from collectflow_common.ids import det_id
    h = _svc("monolith:refs")
    staff_id, staff2_id = det_id("user", "staff@demo.local"), det_id("user", "staff2@demo.local")
    ok = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff_id, "role": "finance_staff",
                                                                     "case_ref": "CF-1006"}).json()
    assert (ok["case_code"], ok["contract_code"], ok["customer_code"], ok["owners"]) == ("CF-1006", "HD-06", "KH-06", [staff_id])
    r = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff2_id, "role": "finance_staff",
                                                                    "case_ref": "CF-1006"})
    assert r.status_code == 404                                         # B8: luật phạm vi một chỗ, kèm audit
    bad = client.post("/api/internal/refs/resolve", headers=h, json={"user_id": staff_id, "role": "finance_staff",
                                                                      "case_ref": "CF-1001", "contract_code": "HD-02"})
    assert bad.status_code == 422 and "không khớp" in bad.json()["detail"]
    sc = client.get(f"/api/internal/scope/{staff_id}", headers=h).json()
    assert "CF-1001" in sc["case_codes"] and "HD-06" in sc["contract_codes"]
    assert client.get(f"/api/internal/scope/{staff2_id}", headers=h).json()["case_codes"] == []
    # người dùng / scope sai không gọi được API nội bộ
    assert client.get(f"/api/internal/scope/{staff_id}", headers=staff_h).status_code == 403   # người dùng ≠ dịch vụ
    assert client.get("/api/internal/graph/export", headers=h).status_code == 403
    assert client.get("/api/internal/graph/export", headers=_svc("monolith:graph")).json()["projections"]
