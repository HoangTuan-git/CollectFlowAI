"""K7 — reset demo (seed_demo = route /internal/admin/reset-demo) xoá CẢ tài liệu của bộ GIẢ LẬP: mã PL-S/EM-S/BB-S/UNC-S/
TL-S###, hoặc gắn khách KH-S### / hợp đồng HD-S### (tài liệu giám khảo tải lên hồ sơ HS- của bộ giả lập — case-service điền
mã khách/hợp đồng khi gắn hồ sơ). Mỗi tài liệu xoá ⇒ graph.delete + chunk.source_deleted. Tài liệu khác GIỮ."""
import importlib.util
from pathlib import Path

from sqlalchemy import select

from document_service.models import Document, Outbox


def _seed_mod():
    spec = importlib.util.spec_from_file_location("seed_doc_k7", Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_reset_removes_sim_documents_with_events(db):
    mod = _seed_mod()
    mod.seed(db)
    base = dict(kind="email", filename="x.md", mime="text/markdown", size=1, content="x", uploaded_by="u", status="approved")
    sim = [Document(code="EM-S001", title="[TEST] email giả lập", case_code="HS-000001", customer_code="KH-S001",
                    contract_code="HD-S001", checksum="k1", **base),
           Document(code="PL-S002", title="[TEST] phụ lục giả lập", checksum="k2", **base),
           Document(code="DOC-ABCDEF1234", title="[TEST] giám khảo tải lên hồ sơ HS-", case_code="HS-000042",
                    customer_code="KH-S017", contract_code="HD-S020", checksum="k3", **base),
           Document(code="UNC-S009", title="[TEST] ủy nhiệm chi", contract_code="HD-S070", checksum="k4", **base)]
    keep = [Document(code="EM-SALE", title="[TEST] không phải mẫu giả lập", checksum="k5", **base),
            Document(code="KEEP-K7", title="[TEST] hợp đồng khác", contract_code="HD-SG01", customer_code="KH-SG", checksum="k6",
                     **base)]
    db.add_all(sim + keep)
    db.commit()
    ids = {d.id for d in sim}
    n_before = len(list(db.scalars(select(Outbox))))

    assert mod.delete_sim(db) == 4
    db.commit()
    codes = set(db.scalars(select(Document.code)))
    assert not ({d.code for d in sim} & codes) and {"EM-SALE", "KEEP-K7", "PL-1002", "HD-06"} <= codes
    ev = list(db.scalars(select(Outbox)))[n_before:]
    assert {o.aggregate_id for o in ev if o.type == "graph.delete"} == ids
    assert {o.aggregate_id for o in ev if o.type == "chunk.source_deleted"} == ids
    # seed (= reset-demo) gọi delete_sim: chạy lại không còn gì để xoá, bộ demo vẫn đủ 20 tài liệu
    db.add(Document(code="BB-S004", title="[TEST] biên bản", checksum="k7", **base))
    db.commit()
    assert mod.seed(db) == {"policies": 3, "documents": 20}
    assert "BB-S004" not in set(db.scalars(select(Document.code))) and mod.delete_sim(db) == 0
