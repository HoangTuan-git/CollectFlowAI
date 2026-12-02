"""Chuyển dữ liệu MỘT LẦN (docs/09 M2): chép bảng `chunks` của monolith sang kg-rag, GIỮ id + EMBEDDING (không phải embed
lại ⇒ 0 lượt Gemini). meta/scope tính bằng join trên DB monolith (như projection.chunk_validity/chunk_scope cũ). Chỉ THÊM.
Sau đó: POST /api/admin/graph/rebuild để đồ thị khớp.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from kgrag_service.db import SessionLocal  # noqa: E402
from kgrag_service.graph import SOURCE_LABEL  # noqa: E402
from kgrag_service.models import Chunk  # noqa: E402

SQL = {
    "policy_version": """SELECT v.effective_from AS valid_from, v.effective_to AS valid_to, d.code AS doc_code, d.title AS title,
                                v.version AS version FROM policy_versions v JOIN policy_documents d ON d.id = v.document_id
                         WHERE v.id = :sid""",
    "document": """SELECT d.effective_from AS valid_from, d.effective_to AS valid_to, d.code AS doc_code, d.title AS title,
                          d.kind AS kind, d.case_id, d.contract_id, d.customer_id FROM documents d WHERE d.id = :sid""",
    "response": "SELECT r.case_id FROM customer_responses r WHERE r.id = :sid",
}
OWNERS = """SELECT DISTINCT c.owner_id FROM debt_cases c JOIN invoices i ON i.id = c.invoice_id JOIN contracts k ON k.id = i.contract_id
WHERE (CAST(:case_id AS VARCHAR) IS NOT NULL AND c.id = CAST(:case_id AS VARCHAR))
   OR (CAST(:case_id AS VARCHAR) IS NULL AND CAST(:contract_id AS VARCHAR) IS NOT NULL AND k.id = CAST(:contract_id AS VARCHAR))
   OR (CAST(:case_id AS VARCHAR) IS NULL AND CAST(:contract_id AS VARCHAR) IS NULL AND k.customer_id = CAST(:customer_id AS VARCHAR))"""


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def main() -> int:
    src_url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not src_url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    n = embedded = 0
    with create_engine(src_url).connect() as c, SessionLocal() as db:
        if c.dialect.name == "postgresql" and c.execute(text("SELECT to_regclass('chunks')")).scalar() is None:
            print("kg-rag: monolith không có bảng chunks — bỏ qua.")   # cụm dựng trắng (vd CI)
            return 0
        have = set(db.scalars(select(Chunk.id)))
        for r in c.execute(text("SELECT * FROM chunks")).mappings():
            if r["id"] in have or r["source_type"] not in SOURCE_LABEL:
                continue
            info = c.execute(text(SQL[r["source_type"]]), {"sid": r["source_id"]}).mappings().first() or {}
            if r["source_type"] == "policy_version":
                meta = {k: _iso(info.get(k)) for k in ("valid_from", "valid_to", "doc_code", "title", "version")}
                scope = {"public": True, "owners": []}
            elif r["source_type"] == "document":
                meta = {k: _iso(info.get(k)) for k in ("valid_from", "valid_to", "doc_code", "title", "kind")}
                owners = [o[0] for o in c.execute(text(OWNERS), {k: info.get(k) for k in ("case_id", "contract_id",
                                                                                         "customer_id")})]
                scope = {"public": False, "owners": sorted(owners)}
            else:
                meta = {"doc_code": None, "title": "Phản hồi của khách", "kind": "response"}
                owner = c.execute(text("SELECT owner_id FROM debt_cases WHERE id = :cid"),
                                  {"cid": info.get("case_id")}).scalar()
                scope = {"public": False, "owners": [owner] if owner else []}
            db.add(Chunk(id=r["id"], source_type=r["source_type"], source_id=r["source_id"],
                         source_label=SOURCE_LABEL[r["source_type"]], ord=r["ord"], section=r["section"] or "",
                         page=r["page"], text=r["text"], char_start=r["char_start"] or 0, char_end=r["char_end"] or 0,
                         mentions=r["mentions"], active=bool(r["active"]), embedding=r["embedding"],
                         embed_model=r["embed_model"], embed_dim=r["embed_dim"],
                         meta={k: v for k, v in meta.items() if v is not None}, scope=scope))
            n += 1
            embedded += r["embedding"] is not None
        db.commit()
    print(f"kg-rag: chép {n} đoạn từ monolith ({embedded} đã có vector — không embed lại).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
