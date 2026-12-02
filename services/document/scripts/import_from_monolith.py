"""Chuyển dữ liệu MỘT LẦN (docs/09 M2): chính sách + phiên bản + tài liệu của monolith sang document-service, GIỮ id;
liên kết đổi sang MÃ (CF-/HD-/KH-) bằng join trên DB monolith; owners = người phụ trách hồ sơ liên quan. Chỉ THÊM
(id đã có thì bỏ qua). Sau đó gọi `POST /internal/republish` (hoặc kg-rag dựng lại) để đồ thị + đoạn văn khớp.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from document_service.db import SessionLocal  # noqa: E402
from document_service.models import Document, PolicyDocument, PolicyVersion  # noqa: E402

OWNERS_SQL = """
SELECT DISTINCT c.owner_id FROM debt_cases c JOIN invoices i ON i.id = c.invoice_id JOIN contracts k ON k.id = i.contract_id
WHERE (CAST(:case_id AS VARCHAR) IS NOT NULL AND c.id = CAST(:case_id AS VARCHAR))
   OR (CAST(:case_id AS VARCHAR) IS NULL AND CAST(:contract_id AS VARCHAR) IS NOT NULL AND k.id = CAST(:contract_id AS VARCHAR))
   OR (CAST(:case_id AS VARCHAR) IS NULL AND CAST(:contract_id AS VARCHAR) IS NULL AND k.customer_id = CAST(:customer_id AS VARCHAR))
"""


def main() -> int:
    src_url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not src_url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(src_url).connect() as c:
        if c.dialect.name == "postgresql" and c.execute(text("SELECT to_regclass('policy_documents')")).scalar() is None:
            print("document: monolith không có bảng policy_documents — bỏ qua.")   # cụm dựng trắng (vd CI)
            return 0
        pdocs = c.execute(text("SELECT id, code, title FROM policy_documents")).all()
        pvers = c.execute(text("SELECT id, document_id, version, effective_from, effective_to, status, content "
                               "FROM policy_versions")).all()
        docs = c.execute(text(
            "SELECT d.*, dc.code AS case_code, k.code AS contract_code, cu.code AS customer_code "
            "FROM documents d LEFT JOIN debt_cases dc ON dc.id = d.case_id LEFT JOIN contracts k ON k.id = d.contract_id "
            "LEFT JOIN customers cu ON cu.id = d.customer_id")).mappings().all()
        owners = {d["id"]: sorted(r[0] for r in c.execute(text(OWNERS_SQL), {
            "case_id": d["case_id"], "contract_id": d["contract_id"], "customer_id": d["customer_id"]}))
            for d in docs}
    n = 0
    with SessionLocal() as db:
        have = {PolicyDocument: set(db.scalars(select(PolicyDocument.id))),
                PolicyVersion: set(db.scalars(select(PolicyVersion.id))), Document: set(db.scalars(select(Document.id)))}
        pol_codes = set(db.scalars(select(PolicyDocument.code)))
        doc_keys = set(db.scalars(select(Document.code))) | set(db.scalars(select(Document.checksum)))
        taken_pol: set[str] = set()       # chính sách cùng MÃ đã có (vd seed đã chạy) ⇒ bỏ cả phiên bản của nó
        for r in pdocs:
            if r.id in have[PolicyDocument]:
                continue
            if r.code in pol_codes:
                taken_pol.add(r.id)
                continue
            db.add(PolicyDocument(id=r.id, code=r.code, title=r.title))
            n += 1
        db.flush()
        for r in pvers:
            if r.document_id in taken_pol:
                continue
            if r.id not in have[PolicyVersion]:
                db.add(PolicyVersion(id=r.id, document_id=r.document_id, version=r.version, effective_from=r.effective_from,
                                     effective_to=r.effective_to, status=r.status, content=r.content))
                n += 1
        for d in docs:
            if d["id"] in have[Document] or d["code"] in doc_keys or d["checksum"] in doc_keys:
                continue
            cols = {k: d[k] for k in ("id", "code", "kind", "title", "case_id", "contract_id", "customer_id", "filename",
                                      "mime", "size", "checksum", "content", "pages", "status", "effective_from",
                                      "effective_to", "uploaded_by", "approved_by", "approved_at", "created_at")}
            db.add(Document(**cols, case_code=d["case_code"], contract_code=d["contract_code"],
                            customer_code=d["customer_code"], owners=owners[d["id"]]))
            n += 1
        db.commit()
    print(f"document: chép {n} bản ghi (chính sách, phiên bản, tài liệu) từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
