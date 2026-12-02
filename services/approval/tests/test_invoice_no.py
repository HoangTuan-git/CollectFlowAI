"""Số hoá đơn (ap_0002) trả kèm `/internal/proposals/{id}` cho payment-service (cổng xác minh hiện "số hoá đơn"):
chép từ case lúc tạo; case chưa trả ⇒ null rồi điền bù ở lần resolve sau; migration thêm cột."""
from pathlib import Path

from sqlalchemy import create_engine, text

from collectflow_common import auth
from tests.keys import KID, PRIV

SVC = {"Authorization": f"Bearer {auth.sign(PRIV, KID, {'typ': 'service', 'sub': 'svc:payment', 'scope': 'approval:read'}, 5)}"}


def _new(client, h):
    r = client.post("/api/proposals", headers=h, json={"case_id": "CF-1012", "type": "collect_remaining",
                                                       "amount": 2_000_000, "reason": "[TEST] thu"})
    assert r.status_code == 201, r.text
    return r.json()


def test_invoice_no_copied_at_create_and_returned_to_payment(client, staff_h, fakes):
    fakes["core"].invoice_nos["inv-12"] = "INV-1012"
    p = _new(client, staff_h)
    one = client.get(f"/api/internal/proposals/{p['id']}", headers=SVC).json()
    assert one["invoice_no"] == "INV-1012" and one["invoice_id"] == "inv-12"


def test_invoice_no_backfilled_on_later_resolve(client, staff_h, fakes):
    p = _new(client, staff_h)                                     # case chưa trả invoice_no
    assert client.get(f"/api/internal/proposals/{p['id']}", headers=SVC).json()["invoice_no"] is None
    fakes["core"].invoice_nos["inv-12"] = "INV-1012"
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 200
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 200
    one = client.get(f"/api/internal/proposals/{p['id']}", headers=SVC).json()
    assert one["status"] == "APPROVED" and one["invoice_no"] == "INV-1012"


def test_migration_0002_adds_invoice_no(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config

    from approval_service.config import settings

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'ap.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    with eng.connect() as c:
        cols = [r[1] for r in c.execute(text("PRAGMA table_info('proposals')"))]
    assert "invoice_no" in cols
    command.downgrade(cfg, "ap_0001")
    eng.dispose()


def test_reseed_emits_graph_delete_for_removed_proposals(client, staff_h, fakes, db):
    """M7 (lỗi tìm ra khi đo): reset demo xoá đề xuất agent tạo trong một ca eval ⇒ PHẢI phát graph.delete, nếu không nút
    Proposal mồ côi trong đồ thị (đối soát LỆCH mãi). Đề xuất demo CF-1009 được chiếu lại (upsert), không xoá."""
    from sqlalchemy import select

    from approval_service.models import Outbox
    from scripts.seed_demo import CF1009_PROPOSAL, seed

    extra = _new(client, staff_h)["id"]                     # CF-1012 ⇒ thuộc DEMO_CASES
    seed(db)
    rows = db.scalars(select(Outbox)).all()
    deletes = {r.aggregate_id for r in rows if r.type == "graph.delete"}
    assert extra in deletes and CF1009_PROPOSAL not in deletes
