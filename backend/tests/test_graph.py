"""Đợt 3 — tầng đồ thị (docs/07 §8.3–8.4, D13) trên InMemoryGraphStore (cùng ngữ nghĩa Neo4jGraphStore; thuật toán
duyệt/lọc ở services.graph dùng chung). Không Neo4j, không Gemini."""
import time

import pytest
from sqlalchemy import select

from app.graph.outbox import REBUILD
from app.graph.store import InMemoryGraphStore
from app.models import Chunk, Evidence, GraphOutbox, Payment, User
from app.services import cases, documents, graph
from app.services.errors import NotFound


@pytest.fixture()
def staff(seeded):
    return seeded.scalar(select(User).where(User.email == "staff@demo.local"))


@pytest.fixture()
def staff2(seeded):
    return seeded.scalar(select(User).where(User.email == "staff2@demo.local"))


@pytest.fixture()
def store():
    return InMemoryGraphStore()


@pytest.fixture()
def synced(seeded, store):
    graph.process_outbox(seeded, store)
    return seeded


def _u(db, email):
    return db.scalar(select(User).where(User.email == email))


def _node(store, label, **match):
    return next(n for (lb, _), n in store.nodes.items() if lb == label and all(n.get(k) == v for k, v in match.items()))


def test_seed_marks_rebuild_and_first_sync_matches_postgres(seeded, store):
    assert seeded.scalar(select(GraphOutbox).where(GraphOutbox.entity == REBUILD, GraphOutbox.processed_at.is_(None)))
    res = graph.process_outbox(seeded, store)
    assert res.get("rebuild") is True and graph.pending(seeded) == 0
    chk = graph.check(seeded, store)
    assert chk["ok"], chk["diff"]
    n = chk["actual"]["nodes"]
    assert n["DebtCase"] == 12 and n["Document"] == 20 and n["PolicyVersion"] == 4 and n["Chunk"] == 121


def test_rebuild_is_idempotent(synced, store):
    first = store.counts()
    graph.rebuild(synced, store)
    graph.rebuild(synced, store)
    assert store.counts() == first


def test_no_money_and_no_payment_status_in_graph(synced, store):
    for (label, _id), node in store.nodes.items():
        assert not any("amount" in k or "balance" in k for k in node), (label, node)
        if label in ("Payment", "PaymentRequest"):
            assert "status" not in node, node
    for props in store.edges.values():
        assert not any("amount" in k for k in props)


def test_core_edges_with_provenance(synced, store):
    rels = store.counts()["edges"]
    for rel in ("HAS_CONTRACT", "HAS_INVOICE", "PAID_BY", "HAS_CASE", "HAS_RESPONSE", "GOVERNED_BY", "HAS_VERSION",
                "SUPERSEDES", "HAS_PAYMENT_REQUEST", "HAS_AGREEMENT", "HAS_DISPUTE", "ASSIGNED_TO", "ATTACHED_TO",
                "HAS_CHUNK", "MENTIONS"):
        assert rels.get(rel, 0) > 0, rel
    hd01 = _node(store, "Contract", code="HD-01")
    gov = [(k, p) for k, p in store.edges.items() if k[2] == "GOVERNED_BY" and k[1] == hd01["id"]]
    assert len(gov) == 3 and all(p["via"] == "HD-01" and p["src"].startswith("documents:") for _, p in gov)
    pay = _node(store, "Payment", provider_ref="BANK-DEMO-1004")
    mention = [k for k in store.edges if k[2] == "MENTIONS" and k[4] == pay["id"]]
    assert mention                                               # email EM-1004 nhắc mã giao dịch ⇒ cạnh tới Payment


def test_incremental_outbox_upsert_and_delete(synced, store, staff):
    r = cases.add_response(synced, staff, "CF-1006", "Tuần sau trả INV-1006.", "email")
    e = cases.add_evidence(synced, staff, "CF-1006", "note", note="Gọi điện xác nhận")
    assert graph.pending(synced) > 0
    graph.process_outbox(synced, store)
    assert ("CustomerResponse", r.id) in store.nodes and ("Evidence", e.id) in store.nodes
    ch = synced.scalar(select(Chunk).where(Chunk.source_id == r.id))
    assert any(k[2] == "MENTIONS" and k[1] == ch.id for k in store.edges)
    synced.delete(synced.get(Evidence, e.id))
    synced.commit()
    graph.process_outbox(synced, store)
    assert ("Evidence", e.id) not in store.nodes
    assert not any(e.id in (k[1], k[4]) for k in store.edges)
    assert graph.check(synced, store)["ok"]


def test_revoke_document_updates_chunks(synced, store):
    admin = _u(synced, "admin@demo.local")
    documents.revoke(synced, admin, "EM-1004")
    graph.process_outbox(synced, store)
    chunks_ = [n for (lb, _), n in store.nodes.items() if lb == "Chunk" and n.get("doc_code") == "EM-1004"]
    assert chunks_ and all(n["active"] is False for n in chunks_)
    assert _node(store, "Document", code="EM-1004")["status"] == "revoked"


def test_embedding_projected_only_when_dim_matches(synced, store, monkeypatch):
    c = synced.scalar(select(Chunk).where(Chunk.active.is_(True)))
    monkeypatch.setattr(graph.settings, "gemini_embed_dim", 4)
    c.embedding = [0.5, 0.5, 0.5, 0.5]
    synced.commit()
    graph.process_outbox(synced, store)
    assert store.nodes[("Chunk", c.id)]["embedding"] == [0.5, 0.5, 0.5, 0.5]
    monkeypatch.setattr(graph.settings, "gemini_embed_dim", 8)
    graph.rebuild(synced, store)
    assert "embedding" not in store.nodes[("Chunk", c.id)]


def test_failed_batch_is_retried(synced, store, staff, monkeypatch):
    cases.add_response(synced, staff, "CF-1006", "x y z", "email")

    def boom(*a, **k):
        raise RuntimeError("neo4j down")

    monkeypatch.setattr(store, "upsert_nodes", boom)
    assert "error" in graph.process_outbox(synced, store)
    row = synced.scalar(select(GraphOutbox).where(GraphOutbox.processed_at.is_(None)))
    assert row.attempts == 1 and "neo4j down" in row.last_error
    monkeypatch.undo()
    assert graph.process_outbox(synced, store)["processed"] > 0 and graph.pending(synced) == 0


# ---------- đọc có phân quyền
def test_neighborhood_scope_and_access(synced, store, staff, staff2):
    with pytest.raises(ValueError):
        graph.neighborhood(synced, None, "CF-1001", store)
    with pytest.raises(NotFound):
        graph.neighborhood(synced, staff2, "CF-1001", store)
    out = graph.neighborhood(synced, staff, "CF-1001", store, depth=3)
    labels = {n["label"] for n in out["nodes"]}
    assert {"DebtCase", "Invoice", "Contract", "Customer", "Payment", "Document", "PolicyDocument"} <= labels
    assert "Chunk" not in labels and "Staff" not in labels
    assert not any("embedding" in n or "owners" in n for n in out["nodes"])
    assert all(e.get("src") for e in out["edges"])                 # mọi cạnh có provenance


def test_neighborhood_hides_nodes_of_other_staff(synced, store, staff, staff2):
    # Chuyển CF-1006 cho staff2 ⇒ các nút của hồ sơ đó chỉ staff2 thấy
    case = cases.get_case_for(synced, _u(synced, "admin@demo.local"), "CF-1006")
    case.owner_id = staff2.id
    synced.commit()
    graph.process_outbox(synced, store)
    inv = _node(store, "Invoice", invoice_no="INV-1006")
    assert inv["owners"] == [staff2.id]
    assert not graph.visible(inv, staff) and graph.visible(inv, staff2)
    out = graph.neighborhood(synced, staff2, "CF-1006", store, depth=3)
    assert all(graph.visible({**n, "owners": store.nodes[(n["label"], n["id"])]["owners"],
                              "public": store.nodes[(n["label"], n["id"])]["public"]}, staff2) for n in out["nodes"])
    with pytest.raises(NotFound):
        graph.neighborhood(synced, staff, "CF-1006", store)


def test_worker_drains_outbox(SessionT, seeded, store):
    w = graph.GraphWorker(SessionT, store, interval=0.05)
    w.start()
    try:
        deadline = time.time() + 5
        while time.time() < deadline and graph.pending(seeded) > 0:
            time.sleep(0.05)
            seeded.expire_all()
    finally:
        w.stop()
        w.join(2)
    assert graph.pending(seeded) == 0 and store.counts()["nodes"].get("DebtCase") == 12


def test_case_graph_route(client, staff_h, staff2_h, SessionT, store):
    with SessionT() as db:
        graph.process_outbox(db, store)
    graph.set_store(store)
    try:
        r = client.get("/api/cases/CF-1004/graph?depth=3", headers=staff_h)
        assert r.status_code == 200 and {n["label"] for n in r.json()["nodes"]} >= {"DebtCase", "Invoice", "Payment"}
        assert client.get("/api/cases/CF-1004/graph", headers=staff2_h).status_code == 404
    finally:
        graph.set_store(None)
    assert client.get("/api/cases/CF-1004/graph", headers=staff_h).json()["ly_do"] == "chua_cau_hinh_do_thi"


def test_prune_outbox_only_old_processed_rows(seeded, store):
    from datetime import timedelta

    from app.models import utcnow

    graph.process_outbox(seeded, store)                         # xử lý hết (kể cả dấu dựng lại)
    rows = seeded.scalars(select(GraphOutbox)).all()
    for r in rows[:3]:
        r.processed_at = utcnow() - timedelta(days=30)
    pending = GraphOutbox(entity="debt_cases", entity_id="x", op="upsert")   # chưa xử lý, cũ ⇒ phải giữ
    pending.created_at = utcnow() - timedelta(days=30)
    seeded.add(pending)
    seeded.commit()
    assert graph.prune_outbox(seeded) == 3
    assert seeded.get(GraphOutbox, pending.id) is not None
