"""Seed dữ liệu demo của document-service (chuyển từ monolith scripts/seed_demo.py): 3 chính sách (POL-01 có bản v0 đã
thu hồi) + kho văn bản giả lập (hợp đồng dựng từ mẫu cho mọi hợp đồng demo + chứng từ trong manifest). Đi qua ĐÚNG
service upload → approve như admin làm trên giao diện; liên kết/phạm vi do monolith trả. Không gọi Gemini.
Xoá trước theo mã demo (POL-0x, HD-xx của KH-01..12, mã trong manifest) ⇒ chạy lại được.
K7: xoá luôn tài liệu của bộ GIẢ LẬP — mã PL-S/EM-S/BB-S/UNC-S/TL-S###, hoặc gắn khách `KH-S###` / hợp đồng `HD-S###`
(gồm cả tài liệu giám khảo tải lên hồ sơ HS- của bộ giả lập: case-service điền mã khách/hợp đồng khi gắn hồ sơ).

Chạy SAU seed của identity và monolith: python scripts/seed_demo.py"""
import csv
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.ids import det_id  # noqa: E402
from document_service import documents, events, policies  # noqa: E402
from document_service.models import Document, PolicyDocument, PolicyVersion  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
if not DATA_DIR.exists():                     # trong container: /srv/data
    DATA_DIR = Path("/srv/data")
DEMO_CUSTOMER_CODES = [f"KH-{i:02d}" for i in range(1, 13)]
POLICY_FILES = {
    "POL-01": ("Thanh toán theo kỳ", "POL-01_thanh_toan_theo_ky.md"),
    "POL-02": ("Gia hạn và chia đợt", "POL-02_gia_han_va_chia_dot.md"),
    "POL-03": ("Tranh chấp dịch vụ", "POL-03_tranh_chap_dich_vu.md"),
}
POL01_V0 = """§1.1 Hóa đơn đến hạn vào ngày ghi trên hóa đơn; quá hạn là sau ngày đó.
§1.2 Mọi khoản khách khai đã chuyển khoản đều được tính là đã thu ngay.
§2.1 Nhân viên được thu phần còn lại không giới hạn số tiền.
§2.2 Có thể phát hành nhiều yêu cầu thanh toán cho cùng một hóa đơn."""
# K15: soạn + DUYỆT văn bản/chính sách là việc của Kế toán trưởng (quản trị hệ thống không duyệt) ⇒ seed nhân danh manager
SEEDER = Principal(id=det_id("user", "manager@demo.local"), role="manager", email="manager@demo.local")
# K7 — ĐỒNG BỘ với scripts/sim_generate.py (DOC_PREFIXES, CUSTOMER_PREFIX, CONTRACT_PREFIX + 3 chữ số)
SIM_DOC_PREFIXES = ("PL-S", "EM-S", "BB-S", "UNC-S", "TL-S")


def _is_sim(code: str | None, prefixes: tuple[str, ...]) -> bool:
    return bool(code) and any(code.startswith(p) and code[len(p):].isdigit() and len(code) == len(p) + 3
                              for p in prefixes)


def delete_sim(db: Session) -> int:
    """Xoá tài liệu bộ giả lập, phát graph.delete + chunk.source_deleted TƯỜNG MINH (như delete_demo)."""
    from sqlalchemy import or_
    cond = [Document.code.like(p + "___") for p in SIM_DOC_PREFIXES]
    cond += [Document.customer_code.like("KH-S___"), Document.contract_code.like("HD-S___")]
    n = 0
    for d in db.scalars(select(Document).where(or_(*cond))):
        if not (_is_sim(d.code, SIM_DOC_PREFIXES) or _is_sim(d.customer_code, ("KH-S",))
                or _is_sim(d.contract_code, ("HD-S",))):
            continue
        events.emit_deleted(db, "Document", d.id)
        db.delete(d)
        n += 1
    db.flush()
    return n


def _csv(name: str) -> list[dict]:
    with (DATA_DIR / "demo" / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def delete_demo(db: Session) -> None:
    manifest = [r["code"] for r in csv.DictReader((DATA_DIR / "documents" / "manifest.csv").open(encoding="utf-8"))]
    contracts = [r["code"] for r in _csv("contracts.csv") if r["customer_code"] in DEMO_CUSTOMER_CODES]
    from sqlalchemy import or_
    demo_cases = [f"CF-{n}" for n in range(1001, 1013)]
    # + tài liệu eval/người dùng gắn vào hồ sơ/hợp đồng/khách DEMO (vd bộ vanban tải PL-1006…) — chạy lại eval trên cùng
    # cụm không bị 409 "trùng nội dung" (lỗi tìm ra ở D15 M4: reset trước đây chỉ xoá mã trong manifest)
    for d in db.scalars(select(Document).where(or_(Document.code.in_(manifest + contracts),
                                                   Document.case_code.in_(demo_cases),
                                                   Document.contract_code.in_(contracts),
                                                   Document.customer_code.in_(DEMO_CUSTOMER_CODES)))):
        events.emit_deleted(db, "Document", d.id)   # phát sự kiện TƯỜNG MINH (không dùng track_entities)
        db.delete(d)
    pol_ids = list(db.scalars(select(PolicyDocument.id).where(PolicyDocument.code.in_(list(POLICY_FILES)))))
    for v in db.scalars(select(PolicyVersion).where(PolicyVersion.document_id.in_(pol_ids))):
        events.emit_deleted(db, "PolicyVersion", v.id)
    if pol_ids:
        db.execute(delete(PolicyVersion).where(PolicyVersion.document_id.in_(pol_ids)))
        for pid in pol_ids:
            events.emit_deleted(db, "PolicyDocument", pid)
        db.execute(delete(PolicyDocument).where(PolicyDocument.id.in_(pol_ids)))
    db.flush()


def _policies(db: Session) -> None:
    for code, (title, fname) in POLICY_FILES.items():
        d = policies.create_document(db, SEEDER, code, title)
        lines = (DATA_DIR / "policies" / fname).read_text(encoding="utf-8").split("\n", 1)
        v = policies.add_version(db, SEEDER, d.id, "v1", date(2026, 1, 1), None, lines[1].strip())
        policies.approve_version(db, SEEDER, v.id)
        if code == "POL-01":
            v0 = policies.add_version(db, SEEDER, d.id, "v0", date(2025, 1, 1), date(2026, 1, 1), POL01_V0)
            policies.approve_version(db, SEEDER, v0.id)
            policies.revoke_version(db, SEEDER, v0.id)


def _documents(db: Session) -> int:
    ddir = DATA_DIR / "documents"
    tpl = (ddir / "hop_dong_mau.md").read_text(encoding="utf-8")
    customers = {r["code"]: r for r in _csv("customers.csv")}
    invoices = sorted(_csv("invoices.csv"), key=lambda r: r["invoice_no"])
    n = 0
    for con in sorted(_csv("contracts.csv"), key=lambda r: r["code"]):
        if con["customer_code"] not in DEMO_CUSTOMER_CODES:
            continue
        cus = customers[con["customer_code"]]
        inv = next((i for i in invoices if i["contract_code"] == con["code"]), None)

        def vn(s: str) -> str:
            return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%Y")
        body = tpl.format(contract_code=con["code"], customer_name=cus["name"], customer_code=cus["code"],
                          start_date=vn(con["start_date"]),
                          end_date=vn(con["end_date"]) if con.get("end_date") else "khi hai bên chấm dứt",
                          terms_version=con.get("terms_version") or "v1",
                          invoice_no=inv["invoice_no"] if inv else "(chưa có)")
        d = documents.upload(db, SEEDER, filename=f"{con['code']}.md", data=body.encode("utf-8"), kind="contract_text",
                             title=f"Hợp đồng dịch vụ {con['code']} - {cus['code']}", code=con["code"],
                             contract_code=con["code"])
        documents.approve(db, SEEDER, d.id)
        n += 1
    with (ddir / "manifest.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            d = documents.upload(db, SEEDER, filename=row["file"], data=(ddir / row["file"]).read_bytes(),
                                 kind=row["kind"], title=row["title"], code=row["code"], case_ref=row["case"] or None,
                                 contract_code=row["contract"] or None, customer_code=row["customer"] or None)
            documents.approve(db, SEEDER, d.id)
            n += 1
    return n


def seed(db: Session) -> dict:
    delete_sim(db)
    delete_demo(db)
    db.commit()
    _policies(db)
    n = _documents(db)
    return {"policies": len(POLICY_FILES), "documents": n}


if __name__ == "__main__":
    from document_service.db import SessionLocal

    with SessionLocal() as db:
        res = seed(db)
    print(f"document: {res['policies']} chính sách, {res['documents']} tài liệu.")
