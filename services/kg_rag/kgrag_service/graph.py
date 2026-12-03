"""
graph.py (kg-rag, D15) — ghi + đọc đồ thị. Chuyển từ monolith app/services/graph.py; nguồn dữ liệu đổi từ "đọc Postgres
của monolith" sang "phép chiếu do service sở hữu gửi tới":

- Sự kiện `graph.upsert` {label, id, node, src, edges} ⇒ ghi nút + thay toàn bộ cạnh của `src` (idempotent). Cạnh sang
  thực thể của service khác có thể tham chiếu bằng MÃ (`to_code`) ⇒ tra id qua `find_by_prop`.
- Đoạn văn (Chunk) do kg-rag tự chiếu từ bảng `chunks` (+ HAS_CHUNK từ nút nguồn, MENTIONS theo mã nhắc tới).
- `rebuild`: xoá đồ thị ⇒ kéo ẢNH CHỤP phép chiếu của từng service (`/internal/graph/export`) ⇒ ghi mọi nút rồi mới
  ghi cạnh (cha/con không lệch thứ tự) ⇒ chiếu Chunk. `check`: so số nút/cạnh với ảnh chụp (cạnh chỉ tính khi đủ 2 đầu).
- Đọc có phân quyền (`neighborhood`): quyền hồ sơ do monolith/case-service quyết (B8), rồi chỉ đi qua nút user thấy được.
Đồ thị là BẢN CHIẾU: không mang số tiền/trạng thái thanh toán (B10) và không phải nguồn đúng của bất kỳ nghiệp vụ nào.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from kgrag_service import remote
from kgrag_service.chunking import find_mentions
from kgrag_service.config import settings
from kgrag_service.models import Chunk, DeferredEdge
from kgrag_service.store import GraphStore, NodeKey

logger = logging.getLogger(__name__)

MAX_DEPTH = 3
_HIDDEN_PROPS = ("embedding",)
# Nhãn hợp lệ (danh sách TRONG CODE — nhãn ghép vào Cypher chỉ lấy từ đây, không từ dữ liệu sự kiện)
LABELS = ("Staff", "Customer", "Contract", "Invoice", "Payment", "PaymentRequest", "Agreement", "Dispute", "DebtCase",
          "CustomerResponse", "Evidence", "PolicyDocument", "PolicyVersion", "Document", "Chunk", "AgentRun", "Proposal")
SOURCE_LABEL = {"policy_version": "PolicyVersion", "document": "Document", "response": "CustomerResponse"}
# mã nhắc tới trong văn bản ⇒ (nhãn, thuộc tính) để dựng MENTIONS
_MENTION_LOOKUP = (("INV-", "Invoice", "invoice_no"), ("HD-", "Contract", "code"), ("CF-", "DebtCase", "code"),
                   ("KH-", "Customer", "code"), ("POL-", "PolicyDocument", "code"))
_REF_PREFIXES = ("BANK", "MOCK", "MOMO")
_CODE_PROP = {"Invoice": "invoice_no"}       # nhãn → thuộc tính mã (mặc định "code")

_store: GraphStore | None = None


def vector_dim() -> int:
    return int(settings.gemini_embed_dim)


def get_store() -> GraphStore | None:
    global _store
    if _store is None and settings.neo4j_uri and settings.neo4j_password:
        from kgrag_service.store import Neo4jGraphStore

        _store = Neo4jGraphStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
        _store.ensure_schema(LABELS, vector_dim())
    return _store


def set_store(store: GraphStore | None) -> None:
    global _store
    _store = store


def _check_label(label: str) -> str:
    if label not in LABELS:
        raise ValueError(f"Nhãn không nằm trong danh mục: {label!r}")
    return label


# ---------- ghi
def _resolve(store: GraphStore, e: dict, index: dict | None = None) -> dict | None:
    """Cạnh tham chiếu bằng mã ⇒ id. `index` (khi dựng lại) = {(nhãn, mã): id} từ ảnh chụp; không có thì tra kho."""
    e = dict(e)
    _check_label(e["from_label"])
    _check_label(e["to_label"])
    if "to_id" not in e or not e.get("to_id"):
        code = e.pop("to_code", None)
        if not code:
            return None
        if index is not None:
            tid = index.get((e["to_label"], code))
        else:
            ids = store.find_by_prop(e["to_label"], _CODE_PROP.get(e["to_label"], "code"), code)
            tid = ids[0] if ids else None
        if not tid:
            return None
        e["to_id"] = tid
    e.pop("to_code", None)
    return e


def apply_projection(store: GraphStore, p: dict, index: dict | None = None, *, edges: bool = True,
                     nodes: bool = True, db: Session | None = None) -> None:
    """`db` (luồng sự kiện): cạnh có đầu chưa tồn tại ⇒ HOÃN (bảng deferred_edges) thay vì bỏ — các service khác nhau
    phát lệch thứ tự (D15 M4). Nút vừa ghi ⇒ nối bù các cạnh đang chờ nó. Dựng lại (không db) ghi nút trước nên không cần."""
    label = _check_label(p["label"])
    if nodes:
        store.upsert_nodes(label, [p["node"]])
    if edges:
        resolved = [x for x in (_resolve(store, e, index) for e in p.get("edges") or []) if x]
        if db is not None:
            db.query(DeferredEdge).filter(DeferredEdge.src == p["src"]).delete()
            have = {(n["label"], n["id"]) for n in store.get_nodes(
                list({(e["from_label"], e["from_id"]) for e in resolved} | {(e["to_label"], e["to_id"]) for e in resolved}))}
            for e in resolved:
                if (e["from_label"], e["from_id"]) not in have or (e["to_label"], e["to_id"]) not in have:
                    db.add(DeferredEdge(src=p["src"], from_label=e["from_label"], from_id=e["from_id"], rel=e["rel"],
                                        to_label=e["to_label"], to_id=e["to_id"], props=e.get("props") or {}))
            db.flush()
        store.replace_edges_from_src(p["src"], resolved)
    if nodes and db is not None:
        resolve_deferred(db, store, label, p["id"])


def resolve_deferred(db: Session, store: GraphStore, label: str, node_id: str) -> int:
    """Nút (label, id) vừa tới ⇒ nối các cạnh đang chờ nó (khi đầu còn lại cũng đã có). Trả số cạnh đã nối."""
    rows = list(db.scalars(select(DeferredEdge).where(
        ((DeferredEdge.from_label == label) & (DeferredEdge.from_id == node_id))
        | ((DeferredEdge.to_label == label) & (DeferredEdge.to_id == node_id)))))
    if not rows:
        return 0
    have = {(n["label"], n["id"]) for n in store.get_nodes(
        list({(r.from_label, r.from_id) for r in rows} | {(r.to_label, r.to_id) for r in rows}))}
    n = 0
    for r in rows:
        if (r.from_label, r.from_id) in have and (r.to_label, r.to_id) in have:
            store.add_edges(r.src, [{"from_label": r.from_label, "from_id": r.from_id, "rel": r.rel,
                                     "to_label": r.to_label, "to_id": r.to_id, "props": r.props or {}}])
            db.delete(r)
            n += 1
    db.flush()
    return n


def apply_delete(store: GraphStore, label: str, node_id: str) -> None:
    store.delete_node(_check_label(label), node_id)


def _resolve_mentions(store: GraphStore, codes: list[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for prefix, label, prop in _MENTION_LOOKUP:
        for c in codes:
            if c.startswith(prefix):
                out += [(label, i) for i in store.find_by_prop(label, prop, c)]
    for c in codes:
        if c.split("-", 1)[0] in _REF_PREFIXES:
            out += [("Payment", i) for i in store.find_by_prop("Payment", "provider_ref", c)]
            out += [("PaymentRequest", i) for i in store.find_by_prop("PaymentRequest", "provider_ref", c)]
    return out


def chunk_projection(store: GraphStore, c: Chunk) -> dict:
    dim = vector_dim()
    emb = c.embedding if (c.embedding and len(c.embedding) == dim) else None
    meta, scope = dict(c.meta or {}), dict(c.scope or {"public": False, "owners": []})
    node = {k: v for k, v in {
        "id": c.id, "source_type": c.source_type, "source_id": c.source_id, "ord": c.ord, "section": c.section,
        "page": c.page, "text": c.text, "active": c.active, "mentions": c.mentions, "embedding": emb,
        "embed_model": c.embed_model if emb else None, **meta, **scope}.items() if v is not None}
    edges = [{"from_label": c.source_label, "from_id": c.source_id, "rel": "HAS_CHUNK", "to_label": "Chunk",
              "to_id": c.id, "props": {}}]
    edges += [{"from_label": "Chunk", "from_id": c.id, "rel": "MENTIONS", "to_label": lb, "to_id": nid, "props": {}}
              for lb, nid in _resolve_mentions(store, c.mentions or [])]
    return {"label": "Chunk", "id": c.id, "node": node, "src": f"chunks:{c.id}", "edges": edges}


def project_chunks(db: Session, store: GraphStore, chunks: list[Chunk]) -> None:
    for c in chunks:
        apply_projection(store, chunk_projection(store, c))


def project_source_chunks(db: Session, store: GraphStore, source_type: str, source_id: str) -> int:
    rows = list(db.scalars(select(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id)))
    project_chunks(db, store, rows)
    return len(rows)


def apply_governs(store: GraphStore, source_id: str, text: str, governs: dict | None) -> None:
    """Hợp đồng đã duyệt nhắc mã chính sách ⇒ Contract-GOVERNED_BY→PolicyDocument (provenance = mã văn bản hợp đồng)."""
    src = f"governs:{source_id}"
    if not governs or not governs.get("contract_code"):
        store.replace_edges_from_src(src, [])
        return
    edges = []
    for code in [m for m in find_mentions(text) if m.startswith("POL-")]:
        for con in store.find_by_prop("Contract", "code", governs["contract_code"]):
            for pid in store.find_by_prop("PolicyDocument", "code", code):
                edges.append({"from_label": "Contract", "from_id": con, "rel": "GOVERNED_BY", "to_label": "PolicyDocument",
                              "to_id": pid, "props": {"via": governs.get("via")}})
    store.replace_edges_from_src(src, edges)


# ---------- dựng lại + đối soát
def _exports() -> list[dict]:
    out: list[dict] = []
    for _name, client in remote.exporters():
        exp = client.export_graph()
        out += exp.get("projections", [])
    return out


def _index(projections: list[dict]) -> dict[tuple[str, str], str]:
    idx = {}
    for p in projections:
        prop = _CODE_PROP.get(p["label"], "code")
        if p["node"].get(prop):
            idx[(p["label"], p["node"][prop])] = p["id"]
    return idx


def rebuild(db: Session, store: GraphStore) -> dict:
    """Xoá đồ thị ⇒ ảnh chụp từ mọi service ⇒ nút (lượt 1) ⇒ cạnh (lượt 2) ⇒ Chunk (+ HAS_CHUNK/MENTIONS/GOVERNED_BY).
    KHÔNG gọi Gemini: embedding lấy từ bảng chunks."""
    projections = _exports()
    idx = _index(projections)
    db.query(DeferredEdge).delete()            # dựng lại từ ảnh chụp: nút trước, cạnh sau ⇒ không còn cạnh nào phải hoãn
    store.clear()
    store.ensure_schema(LABELS, vector_dim())
    for p in projections:
        apply_projection(store, p, idx, edges=False)
    for p in projections:
        apply_projection(store, p, idx, nodes=False)
    # đoạn văn MỒ CÔI (nguồn không còn trong ảnh chụp của service sở hữu — vd tin xoá bị lỡ) ⇒ xoá: không để truy xuất trả
    # nội dung của tài liệu đã xoá (D15 M6). Nguồn được xác định bằng (nhãn nguồn, id) có trong ảnh chụp.
    keys = {(p["label"], p["id"]) for p in projections}
    orphans = [c for c in db.scalars(select(Chunk)) if (c.source_label, c.source_id) not in keys]
    for c in orphans:
        db.delete(c)
    db.flush()
    rows = list(db.scalars(select(Chunk)))
    project_chunks(db, store, rows)
    for p in projections:
        gov = (p.get("governs") or None)
        if gov:
            apply_governs(store, p["id"], gov.get("text", ""), gov)
    return {"projections": len(projections), "chunks": len(rows), "orphan_chunks_removed": len(orphans)}


def expected_counts(db: Session, store: GraphStore) -> dict[str, dict[str, int]]:
    projections = _exports()
    idx = _index(projections)
    keys = {(p["label"], p["id"]) for p in projections}
    nodes: dict[str, int] = defaultdict(int)
    edges: dict[str, int] = defaultdict(int)
    for p in projections:
        nodes[p["label"]] += 1
        seen = set()
        for e in p.get("edges") or []:
            r = _resolve(store, e, idx)
            if r is None:
                continue
            k = (r["from_label"], r["from_id"], r["rel"], r["to_label"], r["to_id"])
            if k not in seen and (k[0], k[1]) in keys and (k[3], k[4]) in keys:
                seen.add(k)
                edges[k[2]] += 1
    for c in db.scalars(select(Chunk)):
        nodes["Chunk"] += 1
        if (c.source_label, c.source_id) in keys:
            edges["HAS_CHUNK"] += 1
        edges["MENTIONS"] += len(_resolve_mentions(store, c.mentions or []))
    for p in projections:
        gov = p.get("governs")
        if gov:
            for code in [m for m in find_mentions(gov.get("text", "")) if m.startswith("POL-")]:
                if ("Contract", gov["contract_code"]) in idx and ("PolicyDocument", code) in idx:
                    edges["GOVERNED_BY"] += 1
    return {"nodes": dict(nodes), "edges": {k: v for k, v in edges.items() if v}}


def check(db: Session, store: GraphStore) -> dict:
    want, have = expected_counts(db, store), store.counts()
    diff = {kind: {k: (want[kind].get(k, 0), have[kind].get(k, 0))
                   for k in set(want[kind]) | set(have[kind]) if want[kind].get(k, 0) != have[kind].get(k, 0)}
            for kind in ("nodes", "edges")}
    return {"ok": not diff["nodes"] and not diff["edges"], "expected": want, "actual": have, "diff": diff}


# ---------- đọc có phân quyền
def require_scope(user: Principal | None) -> Principal:
    if user is None or not getattr(user, "id", None) or not getattr(user, "role", None):
        raise ValueError("phạm vi rỗng — không được truy vấn đồ thị khi không có người dùng")
    return user


def visible(node: dict | None, user: Principal) -> bool:
    if not node:
        return False
    # admin (chỉ đọc) + Kế toán trưởng thấy mọi nút (K15); staff: nút công khai hoặc của mình
    return user.role == "manager" or bool(node.get("public")) or user.id in (node.get("owners") or [])   # K22: admin như người ngoài hồ sơ


def _public_node(label: str, node: dict) -> dict:
    out = {k: v for k, v in node.items() if k not in _HIDDEN_PROPS and k not in ("owners", "public")}
    if label == "Chunk" and isinstance(out.get("text"), str) and len(out["text"]) > 200:
        out["text"] = out["text"][:200] + "…"
    return {"label": label, **out}


def neighborhood(user: Principal, case_ref: str, store: GraphStore, depth: int = 2,
                 skip_labels: tuple[str, ...] = ("Chunk", "Staff")) -> dict[str, Any]:
    """Nút/cạnh quanh hồ sơ trong ≤ depth bước, chỉ qua nút user được thấy. Quyền hồ sơ: monolith (404 + audit)."""
    user = require_scope(user)
    case_id = remote.case().resolve_case(user, case_ref)["case_id"]
    depth = max(1, min(int(depth), MAX_DEPTH))
    start: NodeKey = ("DebtCase", case_id)
    seen_nodes: dict[NodeKey, dict] = {}
    for n in store.get_nodes([start]):
        seen_nodes[start] = n
    if start not in seen_nodes:
        return {"nodes": [], "edges": [], "ly_do": "do_thi_chua_dong_bo"}
    edges: dict[tuple, dict] = {}
    frontier = [start]
    for _ in range(depth):
        nxt: list[NodeKey] = []
        for e in store.neighbors(frontier):
            a, b = (e["from_label"], e["from_id"]), (e["to_label"], e["to_id"])
            other, other_node = (b, e["to"]) if a in frontier else (a, e["from"])
            if other[0] in skip_labels or not visible(other_node, user):
                continue
            edges[(a, e["rel"], b)] = {"from": a[1], "rel": e["rel"], "to": b[1],
                                      **{k: v for k, v in (e["props"] or {}).items()}}
            if other not in seen_nodes:
                seen_nodes[other] = other_node
                nxt.append(other)
        frontier = nxt
        if not frontier:
            break
    return {"nodes": [_public_node(k[0], {**v, "id": k[1]}) for k, v in seen_nodes.items()],
            "edges": list(edges.values())}
