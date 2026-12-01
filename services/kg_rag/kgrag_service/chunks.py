"""
chunks.py (kg-rag, D15) — đoạn văn bản cho truy xuất. Chuyển từ monolith app/services/chunks.py; nguồn đổi từ "đọc bảng
của monolith" sang sự kiện `chunk.source_*` do service sở hữu văn bản gửi (document-service: chính sách, tài liệu;
monolith/case: phản hồi khách).

- `index_source`: tách đoạn lại toàn bộ một nguồn (xoá đoạn cũ). KHÔNG gọi Gemini: embed làm sau bằng `embed_pending`.
- `deactivate_source`: thu hồi ⇒ active = False (truy xuất bỏ qua ngay).
- `delete_source`: nguồn bị xoá (seed lại) ⇒ xoá đoạn.
Hàm KHÔNG commit (bên gọi commit cùng bản ghi inbox), trừ `embed_pending`.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from kgrag_service.chunking import split_document
from kgrag_service.graph import SOURCE_LABEL
from kgrag_service.models import Chunk

SOURCE_TYPES = tuple(SOURCE_LABEL)


def of_source(db: Session, source_type: str, source_id: str) -> list[Chunk]:
    return list(db.scalars(select(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id)
                           .order_by(Chunk.ord)))


def index_source(db: Session, source_type: str, source_id: str, text: str, *, meta: dict | None = None,
                 scope: dict | None = None, active: bool = True) -> tuple[list[str], list[Chunk]]:
    """Trả (id đoạn cũ đã xoá, đoạn mới)."""
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"source_type phải thuộc {SOURCE_TYPES}")
    old = of_source(db, source_type, source_id)
    old_ids = [c.id for c in old]
    for c in old:
        db.delete(c)
    db.flush()
    rows = []
    for i, p in enumerate(split_document(text)):
        c = Chunk(source_type=source_type, source_id=source_id, source_label=SOURCE_LABEL[source_type], ord=i,
                  section=p.section[:100], page=p.page, text=p.text, char_start=p.char_start, char_end=p.char_end,
                  mentions=p.mentions, active=active, meta=dict(meta or {}),
                  scope=dict(scope or {"public": False, "owners": []}))
        db.add(c)
        rows.append(c)
    db.flush()
    return old_ids, rows


def deactivate_source(db: Session, source_type: str, source_id: str) -> list[Chunk]:
    rows = of_source(db, source_type, source_id)
    for c in rows:
        c.active = False
    db.flush()
    return rows


def delete_source(db: Session, source_type: str, source_id: str) -> list[str]:
    rows = of_source(db, source_type, source_id)
    ids = [c.id for c in rows]
    for c in rows:
        db.delete(c)
    db.flush()
    return ids


def pending_count(db: Session) -> int:
    return len(db.scalars(select(Chunk.id).where(Chunk.active.is_(True), Chunk.embedding.is_(None))).all())


def embed_pending(db: Session, embedder, limit: int | None = None, batch: int = 50, store=None) -> int:
    """Embed các đoạn active chưa có vector (mỗi lô một lần `encode`); commit theo lô; chiếu lại Chunk kèm vector."""
    from kgrag_service import graph

    q = select(Chunk).where(Chunk.active.is_(True), Chunk.embedding.is_(None)).order_by(Chunk.created_at, Chunk.id)
    if limit:
        q = q.limit(limit)
    todo = list(db.scalars(q))
    done = 0
    for i in range(0, len(todo), batch):
        part = todo[i:i + batch]
        vecs = embedder.encode([c.text for c in part], "document")
        for c, v in zip(part, vecs, strict=True):
            c.embedding, c.embed_model, c.embed_dim = v, embedder.model, embedder.dim
        db.commit()
        if store is not None:
            graph.project_chunks(db, store, part)
        done += len(part)
    return done
