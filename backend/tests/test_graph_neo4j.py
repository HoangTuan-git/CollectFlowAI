"""Tích hợp với Neo4j THẬT (Đợt 3). Bỏ qua trừ khi đặt NEO4J_TEST_URI + NEO4J_TEST_PASSWORD + NEO4J_TEST_ALLOW_CLEAR=1,
vì test XOÁ toàn bộ đồ thị (Neo4j Community chỉ có một database) — không bao giờ chạy ngầm lên đồ thị demo.
Sau khi chạy: dựng lại đồ thị demo bằng `scripts/rebuild_graph.py --rebuild --check`."""
import os

import pytest
from sqlalchemy import select

from app.models import User
from app.services import cases, graph

pytestmark = pytest.mark.skipif(
    not (os.environ.get("NEO4J_TEST_URI") and os.environ.get("NEO4J_TEST_PASSWORD")
         and os.environ.get("NEO4J_TEST_ALLOW_CLEAR") == "1"),
    reason="cần NEO4J_TEST_URI, NEO4J_TEST_PASSWORD, NEO4J_TEST_ALLOW_CLEAR=1 (test xoá đồ thị)")


@pytest.fixture()
def neo():
    from app.graph.store import Neo4jGraphStore

    s = Neo4jGraphStore(os.environ["NEO4J_TEST_URI"], os.environ.get("NEO4J_TEST_USER", "neo4j"),
                        os.environ["NEO4J_TEST_PASSWORD"])
    yield s
    s.clear()
    s.close()


def test_neo4j_rebuild_matches_and_neighborhood(seeded, neo):
    graph.rebuild(seeded, neo)
    chk = graph.check(seeded, neo)
    assert chk["ok"], chk["diff"]
    graph.rebuild(seeded, neo)                        # idempotent trên Neo4j thật
    assert graph.check(seeded, neo)["ok"]
    staff = seeded.scalar(select(User).where(User.email == "staff@demo.local"))
    out = graph.neighborhood(seeded, staff, "CF-1004", neo, depth=3)
    labels = {n["label"] for n in out["nodes"]}
    assert {"DebtCase", "Invoice", "Payment", "Document", "Contract"} <= labels
    cases.add_response(seeded, staff, "CF-1004", "Đã chuyển BANK-DEMO-1004.", "email")
    graph.process_outbox(seeded, neo)
    assert graph.check(seeded, neo)["ok"]


def test_neo4j_vector_index_exists(seeded, neo):
    graph.rebuild(seeded, neo)
    rows = neo._run("SHOW INDEXES YIELD name, type WHERE name = 'chunk_embedding' RETURN type")
    assert rows and rows[0]["type"] == "VECTOR"
