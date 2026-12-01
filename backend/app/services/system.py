"""system.py — trạng thái hệ thống cho admin (UC04, docs/07 §8). KHÔNG trả bí mật: chỉ cờ "đã cấu hình", tên model,
trần, số đếm. PDF UC04: "Bí mật API không hiện trên giao diện/log"."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Chunk, GraphOutbox, User
from app.services.access import require_admin


def status(db: Session, user: User) -> dict:
    require_admin(db, user, "system", "xem trạng thái hệ thống")
    # D15: số lượt LLM/khoá/trần ngày nằm ở llm-gateway-service (B6). Không với tới ⇒ báo rõ, không làm hỏng trang.
    from app.services import llm_gateway

    try:
        llm_info = llm_gateway.usage_today()
    except Exception as exc:  # noqa: BLE001
        llm_info = {"configured": False, "unreachable": type(exc).__name__, "model": "-",
                    "embed_model": settings.gemini_embed_model, "embed_dim": settings.gemini_embed_dim, "rpm": 0,
                    "embed_texts_per_min": 0, "daily_cap": 0, "used_today": 0, "failed_today": 0}
    last_sync = db.scalar(select(func.max(GraphOutbox.processed_at)))
    last_err = db.scalar(select(GraphOutbox.last_error).where(GraphOutbox.processed_at.is_(None),
                                                             GraphOutbox.last_error.is_not(None)).limit(1))
    active = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.active.is_(True))) or 0
    pending_embed = db.scalar(select(func.count()).select_from(Chunk).where(
        Chunk.active.is_(True), Chunk.embedding.is_(None))) or 0
    graph_info: dict = {"configured": bool(settings.neo4j_uri and settings.neo4j_password),
                        "sync_on": bool(settings.graph_sync),
                        "pending_outbox": db.scalar(select(func.count()).select_from(GraphOutbox)
                                                    .where(GraphOutbox.processed_at.is_(None))) or 0,
                        "last_synced_at": last_sync.isoformat() if last_sync else None,
                        "last_error": last_err}
    if graph_info["configured"]:
        from app.services import graph

        try:
            chk = graph.check(db, graph.get_store())
            graph_info.update(matches_postgres=chk["ok"], nodes=sum(chk["actual"]["nodes"].values()),
                              edges=sum(chk["actual"]["edges"].values()))
        except Exception as exc:  # noqa: BLE001 — Neo4j không với tới không được làm hỏng trang trạng thái
            graph_info.update(matches_postgres=None, unreachable=f"{type(exc).__name__}")
    return {
        "agent_mode_default": settings.agent_mode,
        "llm": llm_info,
        "graph": graph_info,
        "embedding": {"active_chunks": active, "pending": pending_embed},
    }
