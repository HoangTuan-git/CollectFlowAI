"""API kg-rag-service.

Người dùng (JWT chuyển tiếp từ agent / frontend):
  POST /api/rag/retrieve          truy xuất neo đồ thị (tool retrieve_policy / search_case_documents)
  GET  /api/cases/{case}/graph    hàng xóm của hồ sơ (UI + tool query_case_graph)
Admin: POST /api/admin/graph/rebuild · GET /api/admin/graph/check · POST /api/admin/graph/embed-pending
Nội bộ (token dịch vụ, scope kgrag:read): GET /api/internal/chunks · GET /api/internal/status
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Unavailable
from kgrag_service import chunks, graph, graph_rag, remote
from kgrag_service.db import get_db
from kgrag_service.models import Chunk

auth = remote.auth
router = APIRouter()


class RetrieveIn(BaseModel):
    query: str
    kinds: list[str] = ["policy"]
    case_ref: str | None = None
    as_of: date | None = None
    k: int = 3
    run_id: str | None = None
    min_cos: float | None = None


class EmbedIn(BaseModel):
    max_calls: int | None = None
    limit: int | None = None


def _store():
    store = graph.get_store()
    if store is None:
        raise Unavailable("Chưa cấu hình Knowledge Graph (Neo4j).")
    return store


@router.post("/rag/retrieve", tags=["rag"])
def retrieve(body: RetrieveIn, user: Principal = Depends(auth.user()), db: Session = Depends(get_db)):
    """Lỗi 503 ⇒ bên gọi rơi về tìm từ khoá (tu_khoa_du_phong), như khi Neo4j hỏng ở monolith."""
    kinds = tuple(k for k in body.kinds if k in graph_rag.KINDS) or ("policy",)
    return graph_rag.retrieve(db, user, body.query, _store(), case_ref=body.case_ref, as_of=body.as_of, kinds=kinds,
                              k=max(1, min(body.k, 10)), run_id=body.run_id, min_cos=body.min_cos)


@router.get("/cases/{case_ref}/graph", tags=["rag"])
def case_graph(case_ref: str, depth: int = 2, user: Principal = Depends(auth.user())):
    store = graph.get_store()
    if store is None:
        return {"nodes": [], "edges": [], "ly_do": "chua_cau_hinh_do_thi"}
    return graph.neighborhood(user, case_ref, store, depth=depth)


@router.post("/admin/graph/rebuild", tags=["admin"])
def rebuild(_u: Principal = Depends(auth.require_role("admin")), db: Session = Depends(get_db)):
    store = _store()
    out = graph.rebuild(db, store)
    db.commit()                      # xoá đoạn mồ côi + cạnh hoãn (bảng của kg-rag) cùng lần dựng lại
    return {**out, "check": graph.check(db, store)}


@router.get("/admin/graph/check", tags=["admin"])
def check(_u: Principal = Depends(auth.require_role("admin")), db: Session = Depends(get_db)):
    return graph.check(db, _store())


@router.post("/admin/graph/embed-pending", tags=["admin"])
def embed_pending(body: EmbedIn, _u: Principal = Depends(auth.require_role("admin")), db: Session = Depends(get_db)):
    """TỐN LƯỢT GEMINI (qua llm-gateway). `max_calls` = trần lượt cho lần chạy này."""
    from kgrag_service.embedder import DOC_CACHE, BudgetExceeded, CachingEmbedder, GeminiEmbedder

    emb = CachingEmbedder(GeminiEmbedder(max_calls=body.max_calls), cache=DOC_CACHE)   # nội dung đã embed ⇒ 0 lượt
    try:
        n = chunks.embed_pending(db, emb, limit=body.limit, store=graph.get_store())
    except BudgetExceeded as e:
        return {"embedded": None, "stopped": str(e), "pending": chunks.pending_count(db)}
    return {"embedded": n, "pending": chunks.pending_count(db)}


@router.get("/internal/chunks", tags=["internal"])
def internal_chunks(source_type: str, source_id: str, _p: Principal = Depends(auth.require_scope("kgrag:read")),
                    db: Session = Depends(get_db)):
    return [{"id": c.id, "ord": c.ord, "section": c.section, "page": c.page, "text": c.text,
             "mentions": c.mentions or [], "active": c.active, "embedded": c.embedding is not None}
            for c in chunks.of_source(db, source_type, source_id)]


@router.get("/internal/status", tags=["internal"])
def status(_p: Principal = Depends(auth.require_scope("kgrag:read")), db: Session = Depends(get_db)):
    """UC04: trạng thái đồ thị + chỉ mục (không bí mật)."""
    active = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.active.is_(True))) or 0
    out = {"graph": {"configured": graph.get_store() is not None},
           "embedding": {"active_chunks": active, "pending": chunks.pending_count(db)}}
    store = graph.get_store()
    if store is not None:
        try:
            have = store.counts()
            out["graph"].update(nodes=sum(have["nodes"].values()), edges=sum(have["edges"].values()))
        except Exception as exc:  # noqa: BLE001
            out["graph"]["unreachable"] = type(exc).__name__
    return out
