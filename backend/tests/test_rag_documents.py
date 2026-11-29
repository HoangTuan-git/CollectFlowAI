"""Graph RAG phía Postgres (docs/07 §8.2, §8.5): tách đoạn, trích văn bản, tài liệu + phân quyền, đoạn của chính sách/
phản hồi, embedding (client Gemini GIẢ / FakeEmbedder). Không gọi mạng."""
import io
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, Chunk, CustomerResponse, Document, LlmTaskLog, PolicyVersion, User
from app.rag.chunking import find_mentions, split_document, split_long
from app.rag.embedder import FakeEmbedder
from app.rag.extract import ExtractError, extract
from app.services import chunks, llm_gateway


def _users(db):
    return {u.email.split("@")[0]: u for u in db.scalars(select(User))}


def _active(db, source_type, source_id):
    return db.scalars(select(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id,
                                          Chunk.active.is_(True)).order_by(Chunk.ord)).all()


def _pdf(lines_per_page: list[list[str]]) -> bytes:
    """PDF tối giản (Helvetica, ASCII) dựng tay để thử pypdf trích chữ theo trang."""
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


# ---------- tách đoạn
def test_split_document_sections_pages_and_mentions():
    text = ("HỢP ĐỒNG HD-01\n\nĐiều 1. Phạm vi\nNội dung một.\n\nĐiều 2. Hóa đơn\nHóa đơn INV-1001, mã BANK-DEMO-1001."
            "\f§2.1 Trang hai, đoạn chính sách.\n\nPhụ lục có hiệu lực từ ngày ký.")
    ps = split_document(text)
    assert [p.section for p in ps] == ["", "Điều 1", "Điều 2", "§2.1"]
    assert [p.page for p in ps] == [1, 1, 1, 2]
    assert "Phụ lục có hiệu lực" in ps[-1].text          # "Phụ lục có…" là câu văn, KHÔNG phải tiêu đề
    assert ps[2].mentions == ["INV-1001", "BANK-DEMO-1001"]
    for p in ps:                                            # vị trí trỏ đúng vào văn bản gốc
        assert text[p.char_start:p.char_start + 10].replace("\f", "\n") == p.text[:10]


def test_split_long_respects_max_and_words():
    long = " ".join(["từ"] * 900)
    parts = split_long(long, 200)
    assert all(len(p) <= 200 for p in parts) and " ".join(parts).split() == long.split()
    assert all(len(p.text) <= 300 for p in split_document("Điều 9. Dài\n" + long, max_chars=300))


def test_find_mentions_dedup_and_ignores_plain_words():
    assert find_mentions("INV-1002 và HD-02, lại INV-1002; MOCK-DEMO1009; inv-1 KHONG") == ["INV-1002", "HD-02", "MOCK-DEMO1009"]


# ---------- trích văn bản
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
    assert [p.page for p in split_document(ex.text)] == [1, 2]


@pytest.mark.parametrize("name,data,msg", [
    ("a.exe", b"MZ", "Chỉ nhận"), ("a.txt", b"", "rỗng"), ("a.pdf", b"not a pdf", "PDF"),
    ("a.docx", b"not a zip", "DOCX"), ("a.txt", b"\xff\xfe\x00", "UTF-8"), ("a.txt", b"x" * (5 * 1024 * 1024 + 1), "5 MB"),
], ids=["ext", "empty", "pdf", "docx", "utf8", "size"])
def test_extract_rejects_bad_files(name, data, msg):
    with pytest.raises(ExtractError, match=msg):
        extract(name, data)


# ---------- tài liệu qua API + phân quyền
def _upload(client, h, **form):
    fname = form.pop("filename", "doc.txt")
    data = form.pop("data", b"Dieu 1. Noi dung")
    return client.post("/api/documents", headers=h, files={"file": (fname, data)}, data=form)


def test_admin_upload_draft_then_approve_then_revoke(client, db, admin_h):
    r = _upload(client, admin_h, kind="appendix", title="Phụ lục thử", contract="HD-06",
                data="Điều 1. Gia hạn INV-1006 đến 20/12/2026.\n\nĐiều 2. Hiệu lực từ ngày ký.".encode())
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "draft" and d["case_id"] is None and d["contract_id"] and d["customer_id"]
    assert not _active(db, "document", d["id"])                   # nháp ⇒ chưa lập chỉ mục
    assert client.post(f"/api/documents/{d['id']}/approve", headers=admin_h).json()["status"] == "approved"
    db.expire_all()
    ch = _active(db, "document", d["id"])
    assert [c.section for c in ch] == ["Điều 1", "Điều 2"] and ch[0].mentions == ["INV-1006"]
    det = client.get(f"/api/documents/{d['code']}", headers=admin_h).json()
    assert len(det["chunks"]) == 2 and det["chunks"][0]["embedded"] is False
    assert client.post(f"/api/documents/{d['id']}/revoke", headers=admin_h).json()["status"] == "revoked"
    db.expire_all()
    assert not _active(db, "document", d["id"])                   # thu hồi ⇒ đoạn tắt ngay
    assert client.post(f"/api/documents/{d['id']}/approve", headers=admin_h).status_code == 409


def test_duplicate_file_and_code_conflict(client, admin_h):
    assert _upload(client, admin_h, kind="other", title="a", customer="KH-06", data=b"abc unique 1").status_code == 201
    assert _upload(client, admin_h, kind="other", title="b", customer="KH-06", data=b"abc unique 1").status_code == 409
    assert _upload(client, admin_h, kind="other", title="c", code="HD-01", data=b"abc unique 2").status_code == 409


def test_link_mismatch_is_422(client, admin_h):
    r = _upload(client, admin_h, kind="other", title="x", case="CF-1001", contract="HD-02", data=b"mismatch")
    assert r.status_code == 422 and "không khớp" in r.json()["detail"]


def test_staff_rules(client, db, staff_h, staff2_h):
    r = _upload(client, staff_h, kind="contract_text", title="HĐ", case="CF-1006", data=b"staff contract")
    assert r.status_code == 403
    assert _upload(client, staff_h, kind="email", title="Email", data=b"no case").status_code == 422
    r = _upload(client, staff_h, kind="email", title="Email khách", case="CF-1006", data="Khách hẹn trả INV-1006".encode())
    assert r.status_code == 201 and r.json()["status"] == "approved"   # chứng cứ hồ sơ của mình ⇒ duyệt luôn
    assert _active(db, "document", r.json()["id"])
    doc_id = r.json()["id"]
    assert _upload(client, staff2_h, kind="email", title="x", case="CF-1006", data=b"other staff").status_code == 404
    assert client.get(f"/api/documents/{doc_id}", headers=staff2_h).status_code == 404
    assert client.get("/api/documents", headers=staff2_h).json() == []
    mine = {d["code"] for d in client.get("/api/documents?case=CF-1001", headers=staff_h).json()}
    assert mine == {"HD-01", "UNC-1001"}                          # hợp đồng của hồ sơ + chứng từ gắn hồ sơ
    assert client.post(f"/api/documents/{doc_id}/revoke", headers=staff_h).status_code == 403
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "forbidden")) >= 1


# ---------- đoạn của chính sách và phản hồi
def test_policy_approve_indexes_revoke_deactivates(client, db, admin_h):
    pid = client.post("/api/admin/policies", headers=admin_h, json={"code": "POL-09", "title": "Thử"}).json()["id"]
    v = client.post(f"/api/admin/policies/{pid}/versions", headers=admin_h,
                    json={"version": "v1", "effective_from": "2026-01-01", "content": "§1.1 Một.\n\n§1.2 Hai."}).json()
    assert not _active(db, "policy_version", v["id"])
    client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=admin_h)
    db.expire_all()
    assert [c.section for c in _active(db, "policy_version", v["id"])] == ["§1.1", "§1.2"]
    client.post(f"/api/admin/policy-versions/{v['id']}/revoke", headers=admin_h)
    db.expire_all()
    assert not _active(db, "policy_version", v["id"])


def test_add_response_creates_chunk(client, db, staff_h):
    r = client.post("/api/cases/CF-1006/responses", headers=staff_h,
                    json={"text": "Tuần sau chúng tôi trả INV-1006.", "channel": "email"}).json()
    ch = _active(db, "response", r["id"])
    assert len(ch) == 1 and ch[0].mentions == ["INV-1006"]


def test_seed_builds_corpus_without_llm_calls(seeded):
    db = seeded
    assert db.scalar(select(func.count()).select_from(Document)) == 20
    assert db.scalar(select(func.count()).select_from(Document).where(Document.status == "approved")) == 20
    n_resp = db.scalar(select(func.count()).select_from(CustomerResponse))
    assert db.scalar(select(func.count()).select_from(Chunk).where(Chunk.source_type == "response")) == n_resp
    revoked_v0 = db.scalar(select(PolicyVersion).where(PolicyVersion.status == "revoked"))
    assert not _active(db, "policy_version", revoked_v0.id)           # bản chính sách thu hồi không có đoạn active
    assert chunks.pending_count(db) == db.scalar(select(func.count()).select_from(Chunk).where(Chunk.active.is_(True)))
    assert db.scalar(select(func.count()).select_from(LlmTaskLog)) == 0   # seed không tốn lượt Gemini


# ---------- embedding
def test_embed_pending_only_active_and_idempotent(seeded):
    db = seeded
    emb = FakeEmbedder(dim=16)
    n_active = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.active.is_(True)))
    assert chunks.embed_pending(db, emb, batch=40) == n_active
    assert chunks.pending_count(db) == 0
    assert chunks.embed_pending(db, emb) == 0
    inactive = db.scalars(select(Chunk).where(Chunk.active.is_(False))).all()
    assert inactive and all(c.embedding is None for c in inactive)
    c = db.scalars(select(Chunk).where(Chunk.active.is_(True))).first()
    assert c.embed_model == "fake-bow" and c.embed_dim == 16 and abs(sum(x * x for x in c.embedding) - 1) < 1e-9


class FakeEmbedClient:
    def __init__(self, dim, fail=None):
        self.dim, self.fail, self.calls = dim, fail, []
        self.models = SimpleNamespace(embed_content=self._embed)

    def _embed(self, model, contents, config):
        self.calls.append((model, len(contents), config.task_type))
        if self.fail:
            raise RuntimeError(self.fail)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0] + [0.0] * (self.dim - 2)) for _ in contents])


@pytest.fixture()
def _reset_limits():
    llm_gateway._embed_limiter.reset()
    yield
    llm_gateway._embed_limiter.reset()
    llm_gateway.set_call_budget(None)


def test_gateway_embed_batches_normalizes_and_logs(db, monkeypatch, _reset_limits):
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 0)
    cli = FakeEmbedClient(8)
    vecs = llm_gateway.embed(db, [f"t{i}" for i in range(150)], "query", client=cli)
    assert len(vecs) == 150 and vecs[0][:2] == [0.6, 0.8]          # chuẩn hoá L2
    assert [(n, t) for _, n, t in cli.calls] == [(100, "RETRIEVAL_QUERY"), (50, "RETRIEVAL_QUERY")]
    logs = db.scalars(select(LlmTaskLog)).all()
    assert [(row.status, row.tokens_in) for row in logs] == [("success", 100), ("success", 50)]
    with pytest.raises(ValueError):
        llm_gateway.embed(db, ["x"], "bogus", client=cli)


def test_gateway_embed_dim_mismatch_and_budget(db, monkeypatch, _reset_limits):
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 0)
    with pytest.raises(ValueError, match="chiều"):
        llm_gateway.embed(db, ["x"], client=FakeEmbedClient(4))
    assert db.scalar(select(func.count()).select_from(LlmTaskLog).where(LlmTaskLog.status == "failed")) == 1
    llm_gateway.set_call_budget(0)
    with pytest.raises(llm_gateway.BudgetExceeded):
        llm_gateway.embed(db, ["x"], client=FakeEmbedClient(8))


def test_gateway_embed_rate_limit_counts_texts_not_calls(db, monkeypatch, _reset_limits):
    """M7: gói miễn phí tính MỖI CHUỖI là một request ⇒ lô ≤ quỹ/phút và lô sau phải chờ cửa sổ 60 giây."""
    t = {"now": 1000.0}
    monkeypatch.setattr(llm_gateway, "_embed_limiter", llm_gateway.RateLimiter(clock=lambda: t["now"]))
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 40)
    cli = FakeEmbedClient(8)

    def sleep(s):
        t["now"] += s

    llm_gateway.embed(db, [f"t{i}" for i in range(100)], client=cli, sleep=sleep)
    assert [n for _, n, _ in cli.calls] == [40, 40, 20]
    assert 119.9 < t["now"] - 1000.0 < 121                       # lô 2 và 3 mỗi lô chờ ~60 giây
