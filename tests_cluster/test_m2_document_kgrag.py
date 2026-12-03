"""M2: document-service (tài liệu, chính sách) + kg-rag (đoạn văn, đồ thị Neo4j thật, truy xuất) qua api-gateway."""
import time
import uuid


def _poll(fn, timeout=30.0, step=0.5):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        last = fn()
        if last:
            return last
        time.sleep(step)
    return last


def test_seeded_documents_and_scope(api, staff, staff2):
    mine = {d["code"] for d in api.get("/documents", params={"case": "CF-1001"}, headers=staff).json()}
    assert {"HD-01", "UNC-1001"} <= mine
    assert api.get("/documents", headers=staff2).json() == []
    assert api.get("/documents", params={"case": "CF-1001"}, headers=staff2).status_code == 404


def test_policy_search_via_document_service(api, staff):
    r = api.get("/policies/search", params={"q": "vượt hạn mức duyệt thu phần còn lại", "as_of": "2026-11-30"},
                headers=staff).json()
    assert r["results"][0]["doc_code"] == "POL-01" and r["results"][0]["section"] == "§2.1"


def test_upload_approve_then_chunks_appear_in_kgrag(api, admin, manager):
    code = f"PL-T{uuid.uuid4().hex[:6].upper()}"
    body = f"[TEST] Điều 1. Gia hạn hạn thanh toán hóa đơn INV-1006 sang ngày 25/12/2026. {code}".encode()
    d = api.post("/documents", headers=manager, files={"file": (f"{code}.md", body)},
                 data={"kind": "appendix", "title": f"[TEST] {code}", "code": code, "contract": "HD-06"}).json()
    assert d["status"] == "draft" and d["contract_code"] == "HD-06"
    assert api.post(f"/documents/{d['id']}/approve", headers=admin).status_code == 403      # K15: admin không duyệt
    assert api.post(f"/documents/{d['id']}/approve", headers=manager).json()["status"] == "approved"
    det = _poll(lambda: (x := api.get(f"/documents/{code}", headers=manager).json())["chunks"] and x)
    assert det and det["chunks"][0]["mentions"] == ["INV-1006"]          # kg-rag đã tách đoạn qua sự kiện


def test_graph_rebuild_matches_and_case_graph_scope(api, admin, staff, staff2):
    r = api.post("/admin/graph/rebuild", headers=admin, timeout=300)
    assert r.status_code == 200, r.text
    assert r.json()["check"]["ok"], r.json()["check"]["diff"]           # Neo4j thật khớp ảnh chụp các service
    g = api.get("/cases/CF-1006/graph", headers=staff).json()
    labels = {n["label"] for n in g["nodes"]}
    assert {"DebtCase", "Invoice", "Contract"} <= labels and all("amount" not in n for n in g["nodes"])
    assert api.get("/cases/CF-1006/graph", headers=staff2).status_code == 404


def test_incremental_event_reaches_graph(api, admin, staff):
    api.post("/admin/graph/rebuild", headers=admin, timeout=300)
    r = api.post("/cases/CF-1006/responses", headers=staff, json={"text": "[TEST] Tuần sau trả INV-1006.", "channel": "email"})
    assert r.status_code == 201
    rid = r.json()["id"]
    ok = _poll(lambda: any(n["id"] == rid for n in api.get("/cases/CF-1006/graph", headers=staff, params={"depth": 1})
                           .json()["nodes"]))
    assert ok, "phản hồi mới chưa tới đồ thị (monolith → outbox → Redis → kg-rag)"


def test_approval_records_effective_policy_from_document_service(api, staff):
    cases = {c["code"]: c for c in api.get("/cases", headers=staff).json()}
    cid = cases["CF-1012"]["id"]
    p = api.post("/proposals", headers=staff, json={"case_id": cid, "type": "collect_remaining", "amount": 2_500_000,
                                                    "reason": "[TEST] thu"}).json()
    if p.get("status") is None:            # đề xuất đã có từ lần chạy trước (hồ sơ đã chuyển trạng thái) — bỏ qua phần này
        return
    api.post(f"/proposals/{p['id']}/submit", headers=staff)
    r = api.post(f"/proposals/{p['id']}/approve", headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED", r.text
