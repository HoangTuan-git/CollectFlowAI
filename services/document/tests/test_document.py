"""document-service (M2): trích văn bản (chuyển nguyên từ monolith), tài liệu + phân quyền qua API (luật giữ nguyên),
chính sách + tìm từ khoá + phiên bản hiệu lực, sự kiện cho kg-rag (đồ thị + nguồn đoạn văn), API nội bộ."""
import io

import pytest
from sqlalchemy import select

from document_service.extract import ExtractError, extract
from document_service.models import Outbox
from tests.keys import svc_token


def _pdf(lines_per_page: list[list[str]]) -> bytes:
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in lines_per_page:
        stream = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({t}) Tj 0 -16 Td" for t in lines) + " ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                    f"/Contents {len(objs)} 0 R >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def _events(db, type_=None):
    q = select(Outbox).order_by(Outbox.seq)
    if type_:
        q = q.where(Outbox.type == type_)
    return [r.envelope for r in db.scalars(q)]


# ---------- trích văn bản (chuyển nguyên)
def test_extract_txt_docx_pdf():
    assert extract("a.txt", "Điều 1. Xin chào".encode()).text == "Điều 1. Xin chào"
    from docx import Document as Docx
    buf = io.BytesIO()
    d = Docx()
    d.add_paragraph("Điều 1. Phạm vi")
    d.add_paragraph("Nội dung INV-1001")
    d.save(buf)
    ex = extract("hd.docx", buf.getvalue())
    assert ex.text == "Điều 1. Phạm vi\n\nNội dung INV-1001" and ex.pages == 1
    ex = extract("x.pdf", _pdf([["Dieu 1. Trang mot"], ["Dieu 2. Trang hai INV-1001"]]))
    assert ex.pages == 2 and "Trang mot" in ex.text and "\f" in ex.text


@pytest.mark.parametrize("name,data,msg", [
    ("a.exe", b"MZ", "Chỉ nhận"), ("a.txt", b"", "rỗng"), ("a.pdf", b"not a pdf", "PDF"),
    ("a.docx", b"not a zip", "DOCX"), ("a.txt", b"\xff\xfe\x00", "UTF-8"), ("a.txt", b"x" * (5 * 1024 * 1024 + 1), "5 MB"),
], ids=["ext", "empty", "pdf", "docx", "utf8", "size"])
def test_extract_rejects_bad_files(name, data, msg):
    with pytest.raises(ExtractError, match=msg):
        extract(name, data)


# ---------- tài liệu qua API + phân quyền (luật giữ nguyên từ monolith)
def _upload(client, h, **form):
    fname = form.pop("filename", "doc.txt")
    data = form.pop("data", b"Dieu 1. Noi dung")
    return client.post("/api/documents", headers=h, files={"file": (fname, data)}, data=form)


def test_manager_upload_draft_then_approve_then_revoke(client, db, manager_h):
    r = _upload(client, manager_h, kind="appendix", title="Phụ lục thử", contract="HD-06",
                data="Điều 1. Gia hạn INV-1006 đến 20/12/2026.\n\nĐiều 2. Hiệu lực từ ngày ký.".encode())
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "draft" and d["case_id"] is None and d["contract_code"] == "HD-06" and d["customer_code"] == "KH-06"
    assert not _events(db, "chunk.source_upserted")                     # nháp ⇒ chưa lập chỉ mục
    g = _events(db, "graph.upsert")[-1]["data"]
    assert g["label"] == "Document" and g["edges"][0]["to_code"] == "HD-06" and g["node"]["owners"]
    assert client.post(f"/api/documents/{d['id']}/approve", headers=manager_h).json()["status"] == "approved"
    src = _events(db, "chunk.source_upserted")[-1]["data"]
    assert src["source_id"] == d["id"] and "INV-1006" in src["text"] and src["meta"]["doc_code"] == d["code"]
    assert src["scope"]["public"] is False and src["scope"]["owners"]
    assert client.post(f"/api/documents/{d['id']}/revoke", headers=manager_h).json()["status"] == "revoked"
    assert _events(db, "chunk.source_deactivated")[-1]["data"]["source_id"] == d["id"]   # thu hồi ⇒ tắt đoạn
    assert client.post(f"/api/documents/{d['id']}/approve", headers=manager_h).status_code == 409


def test_duplicate_file_and_code_conflict(client, manager_h):
    assert _upload(client, manager_h, kind="other", title="a", customer="KH-06", data=b"abc unique 1").status_code == 201
    assert _upload(client, manager_h, kind="other", title="b", customer="KH-06", data=b"abc unique 1").status_code == 409
    _upload(client, manager_h, kind="other", title="c", code="HD-01", data=b"abc unique 2")
    assert _upload(client, manager_h, kind="other", title="d", code="HD-01", data=b"abc unique 3").status_code == 409


def test_link_mismatch_is_422(client, manager_h):
    r = _upload(client, manager_h, kind="other", title="x", case="CF-1001", contract="HD-02", data=b"mismatch")
    assert r.status_code == 422 and "không khớp" in r.json()["detail"]


def test_staff_rules(client, db, staff_h, staff2_h, manager_h):
    _upload(client, manager_h, kind="contract_text", title="HĐ 01", code="HD-01", contract="HD-01", data=b"hop dong 01")
    client.post("/api/documents/HD-01/approve", headers=manager_h)
    _upload(client, manager_h, kind="receipt", title="UNC", code="UNC-1001", case="CF-1001", data=b"unc 1001")
    r = _upload(client, staff_h, kind="contract_text", title="HĐ", case="CF-1006", data=b"staff contract")
    assert r.status_code == 403
    assert _upload(client, staff_h, kind="email", title="Email", data=b"no case").status_code == 422
    r = _upload(client, staff_h, kind="email", title="Email khách", case="CF-1006", data="Khách hẹn trả INV-1006".encode())
    assert r.status_code == 201 and r.json()["status"] == "approved"   # chứng cứ hồ sơ của mình ⇒ duyệt luôn
    doc_id = r.json()["id"]
    assert any(e["data"]["source_id"] == doc_id for e in _events(db, "chunk.source_upserted"))
    assert _upload(client, staff2_h, kind="email", title="x", case="CF-1006", data=b"other staff").status_code == 404
    assert client.get(f"/api/documents/{doc_id}", headers=staff2_h).status_code == 404
    assert client.get("/api/documents", headers=staff2_h).json() == []
    mine = {d["code"] for d in client.get("/api/documents?case=CF-1001", headers=staff_h).json()}
    assert mine == {"HD-01", "UNC-1001"}                          # hợp đồng của hồ sơ + chứng từ gắn hồ sơ
    assert client.post(f"/api/documents/{doc_id}/revoke", headers=staff_h).status_code == 403
    assert any(e["data"]["action"] == "forbidden" for e in _events(db, "audit.recorded"))


def test_document_detail_shows_chunks_from_kgrag(client, manager_h):
    from document_service import remote
    KG = remote.kgrag()
    d = _upload(client, manager_h, kind="other", title="x", customer="KH-01", data=b"chi tiet").json()
    KG.rows[("document", d["id"])] = [{"id": "c1", "ord": 0, "section": "", "page": 1, "text": "chi tiet",
                                       "mentions": [], "active": True, "embedded": True}]
    det = client.get(f"/api/documents/{d['code']}", headers=manager_h).json()
    assert det["content"] == "chi tiet" and det["chunks"][0]["embedded"] is True


# ---------- chính sách
def _policy(client, manager_h, code="POL-09", content="§1.1 Gia hạn thanh toán tối đa 30 ngày.\n\n§1.2 Chia đợt cần duyệt."):
    pid = client.post("/api/admin/policies", headers=manager_h, json={"code": code, "title": "Thử"}).json()["id"]
    v = client.post(f"/api/admin/policies/{pid}/versions", headers=manager_h,
                    json={"version": "v1", "effective_from": "2026-01-01", "content": content}).json()
    return pid, v


def test_policy_approve_emits_source_revoke_deactivates(client, db, manager_h, staff_h):
    _pid, v = _policy(client, manager_h)
    assert not _events(db, "chunk.source_upserted")
    client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=manager_h)
    src = _events(db, "chunk.source_upserted")[-1]["data"]
    assert src["source_type"] == "policy_version" and src["scope"]["public"] is True and src["meta"]["version"] == "v1"
    hits = client.get("/api/policies/search", params={"q": "gia hạn thanh toán"}, headers=staff_h).json()["results"]
    assert hits and hits[0]["doc_code"] == "POL-09" and hits[0]["section"] == "§1.1"
    client.post(f"/api/admin/policy-versions/{v['id']}/revoke", headers=manager_h)
    assert _events(db, "chunk.source_deactivated")[-1]["data"]["source_id"] == v["id"]
    assert client.get("/api/policies/search", params={"q": "gia hạn"}, headers=staff_h).json()["ly_do"] == \
        "khong_co_dieu_khoan_hieu_luc"


def test_staff_cannot_manage_policies(client, staff_h):
    assert client.get("/api/admin/policies", headers=staff_h).status_code == 403
    assert client.post("/api/admin/policies", headers=staff_h, json={"code": "X", "title": "x"}).status_code == 403


def test_internal_effective_policy_and_republish(client, db, manager_h):
    _pid, v = _policy(client, manager_h, code="POL-02")
    client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=manager_h)
    h = {"Authorization": f"Bearer {svc_token('document:read', sub='svc:monolith')}"}
    eff = client.get("/api/internal/policies/effective", params={"code": "POL-02"}, headers=h).json()["policy"]
    assert eff == {"id": v["id"], "code": "POL-02", "version": "v1"}
    assert client.get("/api/internal/policies/effective", params={"code": "POL-02"}, headers=manager_h).status_code == 403
    n_before = len(_events(db))
    hr = {"Authorization": f"Bearer {svc_token('document:graph')}"}
    assert client.post("/api/internal/republish", headers=hr).json()["republished"] == 2
    assert len(_events(db)) > n_before
    exp = client.get("/api/internal/graph/export", headers=hr).json()["projections"]
    assert {p["label"] for p in exp} == {"PolicyDocument", "PolicyVersion"} and len(_events(db)) > n_before
    n_after = len(_events(db))
    client.get("/api/internal/graph/export", headers=hr)
    assert len(_events(db)) == n_after                                  # xuất ảnh chụp KHÔNG phát sự kiện


def test_seed_builds_corpus_and_is_idempotent(db):
    """Kho demo: 12 hợp đồng + 8 chứng từ = 20 tài liệu đã duyệt, 3 chính sách / 4 phiên bản; chạy lại không nhân đôi."""
    import importlib.util
    from pathlib import Path
    from sqlalchemy import func
    from document_service.models import Document, PolicyDocument, PolicyVersion
    spec = importlib.util.spec_from_file_location("seed_doc", Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for _ in range(2):
        res = mod.seed(db)
    assert res == {"policies": 3, "documents": 20}
    assert db.scalar(select(func.count()).select_from(Document).where(Document.status == "approved")) == 20
    assert db.scalar(select(func.count()).select_from(PolicyVersion)) == 4
    assert db.scalar(select(func.count()).select_from(PolicyDocument)) == 3
    hd06 = db.scalar(select(Document).where(Document.code == "HD-06"))
    assert hd06.kind == "contract_text" and hd06.contract_code == "HD-06" and "KH-06" in hd06.content
    assert _events(db, "graph.delete")                                  # lần 2 xoá bản cũ có phát sự kiện



def test_reset_also_removes_eval_documents_linked_to_demo(db):
    """D15 M4: tài liệu eval gắn hồ sơ/hợp đồng demo (vd PL-1006 của bộ vanban) phải bị xoá khi reset — nếu không, chạy
    lại eval trên cùng cụm bị 409 'trùng nội dung'. Tài liệu KHÔNG gắn dữ liệu demo thì giữ."""
    import importlib.util
    from pathlib import Path
    from document_service.models import Document
    spec = importlib.util.spec_from_file_location("seed_doc3", Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.seed(db)
    base = dict(kind="appendix", filename="x.md", mime="text/markdown", size=1, content="x", uploaded_by="u", status="approved")
    db.add(Document(code="PL-1006", title="[TEST] phụ lục", contract_code="HD-06", checksum="c1", **base))
    db.add(Document(code="EM-1011", title="[TEST] email", case_code="CF-1011", checksum="c2", **base))
    db.add(Document(code="KEEP-1", title="[TEST] không gắn demo", contract_code="HD-99", checksum="c3", **base))
    db.commit()
    mod.seed(db)
    codes = set(db.scalars(select(Document.code)))
    assert "PL-1006" not in codes and "EM-1011" not in codes and "KEEP-1" in codes


def test_policy_search_effective_dates_tc12(client, db, staff_h, manager_h):
    """Chuyển từ monolith tests/test_api.py: chỉ bản approved còn hiệu lực tại as_of; v0 đã thu hồi không bao giờ trả."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("seed_doc2", Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.seed(db)
    q = {"q": "vượt hạn mức duyệt thu phần còn lại"}
    ok = client.get("/api/policies/search", params={**q, "as_of": "2026-11-30"}, headers=staff_h).json()
    assert 1 <= len(ok["results"]) <= 3 and ok["results"][0]["doc_code"] == "POL-01" and ok["results"][0]["version"] == "v1"
    assert ok["results"][0]["section"] == "§2.1" and all(h["version"] != "v0" for h in ok["results"])
    old = client.get("/api/policies/search", params={**q, "as_of": "2025-06-01"}, headers=staff_h).json()
    assert old["results"] == [] and old["ly_do"] == "khong_co_dieu_khoan_hieu_luc"
    docs = client.get("/api/admin/policies", headers=manager_h).json()
    v1 = next(v for v in next(d for d in docs if d["code"] == "POL-01")["versions"] if v["version"] == "v1")
    assert client.post(f"/api/admin/policy-versions/{v1['id']}/revoke", headers=manager_h).json()["status"] == "revoked"
    gone = client.get("/api/policies/search", params={**q, "as_of": "2026-11-30"}, headers=staff_h).json()
    assert all(h["doc_code"] != "POL-01" for h in gone["results"])


def test_policy_version_lifecycle(client, manager_h):
    d = client.post("/api/admin/policies", headers=manager_h, json={"code": "POL-09", "title": "Thử"}).json()
    v = client.post(f"/api/admin/policies/{d['id']}/versions", headers=manager_h,
                    json={"version": "v1", "effective_from": "2026-01-01", "content": "§1.1 Quy định zebra"}).json()
    assert v["status"] == "draft"
    assert client.get("/api/policies/search", params={"q": "zebra"}, headers=manager_h).json()["results"] == []
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=manager_h).json()["status"] == "approved"
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=manager_h).status_code == 409
    assert len(client.get("/api/policies/search", params={"q": "zebra"}, headers=manager_h).json()["results"]) == 1


# ---------- K15: admin = quản trị HỆ THỐNG (soạn nháp được, KHÔNG duyệt, KHÔNG gắn chứng cứ vào hồ sơ)
def test_k22_only_manager_drafts_and_approves_admin_has_no_business_documents(client, db, admin_h, manager_h, staff_h):
    r = _upload(client, admin_h, kind="contract_text", title="HĐ admin", code="HD-K22", contract="HD-07", data=b"hd admin")
    assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]          # K22: admin không tải tài liệu
    d = _upload(client, manager_h, kind="contract_text", title="HĐ nháp", code="HD-K15", contract="HD-07",
                data=b"hop dong k15").json()
    assert d["status"] == "draft"
    assert client.post(f"/api/documents/{d['id']}/approve", headers=admin_h).status_code == 403
    assert client.post(f"/api/documents/{d['id']}/approve", headers=staff_h).status_code == 403
    assert client.post(f"/api/documents/{d['id']}/approve", headers=manager_h).json()["status"] == "approved"
    assert client.post(f"/api/documents/{d['id']}/revoke", headers=admin_h).status_code == 403
    r = _upload(client, admin_h, kind="receipt", title="UNC", case="CF-1001", data=b"unc admin k15")
    assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]
    assert client.get("/api/documents", headers=admin_h).json() == []                 # K22: không xem tài liệu nghiệp vụ
    assert client.get("/api/admin/policies", headers=admin_h).status_code == 403        # K22: chính sách chỉ Quản trị
    pid, v = _policy(client, manager_h, code="POL-K15")
    assert v["status"] == "draft"
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=admin_h).status_code == 403
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=manager_h).json()["status"] == "approved"
    assert client.post(f"/api/admin/policy-versions/{v['id']}/revoke", headers=admin_h).status_code == 403
    assert client.get("/api/admin/policies", headers=manager_h).status_code == 200


def test_k15_manager_upload_is_draft_and_internal_upload_as_approves_as_manager(client, db, manager_h):
    from tests.conftest import MANAGER
    from tests.keys import KID, PRIV
    from collectflow_common import auth as cauth
    svc = {"Authorization": "Bearer " + cauth.sign(PRIV, KID, {"typ": "service", "sub": "svc:eval",
                                                               "scope": "document:write"}, 5)}
    r = client.post("/api/internal/documents", headers=svc, files={"file": ("p.txt", b"phu luc k15 manager")},
                    data={"as_user_id": MANAGER, "as_role": "manager", "kind": "appendix", "title": "PL",
                          "contract": "HD-06", "approve": "true"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "approved"
    from document_service.models import Document
    db.expire_all()
    assert db.get(Document, r.json()["id"]).approved_by == MANAGER
