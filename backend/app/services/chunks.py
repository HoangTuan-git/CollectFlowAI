"""
chunks.py — đoạn văn bản cho truy xuất (docs/07 §8.2, §8.5). Ba nguồn: `policy_version`, `document`, `response`.

- `index_source`: tách đoạn lại toàn bộ một nguồn (xoá đoạn cũ của nguồn đó). KHÔNG gọi Gemini: embedding làm sau bằng
  `embed_pending` (tránh lượt LLM ẩn khi duyệt tài liệu / ghi phản hồi / seed; thiếu khoá API vẫn chạy được).
- `deactivate_source`: thu hồi ⇒ `active = False` (truy xuất bỏ qua ngay, Neo4j gỡ ở lần đồng bộ sau).
- Chỉ nguồn còn hợp lệ mới có đoạn active: chính sách `approved`, tài liệu `approved`, mọi phản hồi khách.
Hàm KHÔNG commit (bên gọi commit cùng giao dịch nghiệp vụ), trừ `reindex_all`/`embed_pending` là thao tác quản trị.
"""
from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models import Chunk, CustomerResponse, Document, PolicyVersion
from app.rag.chunking import split_document

SOURCE_TYPES = ("policy_version", "document", "response")


def index_source(db: Session, source_type: str, source_id: str, text: str, *, active: bool = True) -> list[Chunk]:
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"source_type phải thuộc {SOURCE_TYPES}")
    db.execute(delete(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id))
    rows = []
    for i, p in enumerate(split_document(text)):
        c = Chunk(source_type=source_type, source_id=source_id, ord=i, section=p.section[:100], page=p.page,
                  text=p.text, char_start=p.char_start, char_end=p.char_end, mentions=p.mentions, active=active)
        db.add(c)
        rows.append(c)
    db.flush()
    return rows


def deactivate_source(db: Session, source_type: str, source_id: str) -> int:
    res = db.execute(update(Chunk).where(Chunk.source_type == source_type, Chunk.source_id == source_id)
                     .values(active=False))
    return res.rowcount or 0


def reindex_all(db: Session) -> dict:
    """Tách đoạn lại mọi nguồn hợp lệ (dùng cho seed và khi đổi thuật toán tách). Giữ embedding? KHÔNG — đoạn mới
    phải embed lại bằng `embed_pending`."""
    n = {"policy_version": 0, "document": 0, "response": 0}
    for v in db.scalars(select(PolicyVersion)):
        n["policy_version"] += len(index_source(db, "policy_version", v.id, v.content, active=v.status == "approved"))
    for d in db.scalars(select(Document)):
        n["document"] += len(index_source(db, "document", d.id, d.content, active=d.status == "approved"))
    for r in db.scalars(select(CustomerResponse)):
        n["response"] += len(index_source(db, "response", r.id, r.text))
    db.commit()
    return n


def pending_count(db: Session) -> int:
    return len(db.scalars(select(Chunk.id).where(Chunk.active.is_(True), Chunk.embedding.is_(None))).all())


def embed_pending(db: Session, embedder, limit: int | None = None, batch: int = 50) -> int:
    """Embed các đoạn active chưa có vector. Mỗi lô một lần `embedder.encode` (Gemini: một lượt / ≤ 100 chuỗi).
    Commit theo lô để lỗi giữa chừng không mất phần đã embed."""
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
        done += len(part)
    return done
