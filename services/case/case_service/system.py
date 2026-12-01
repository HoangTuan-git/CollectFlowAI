"""UC04: trạng thái hệ thống cho admin (chuyển từ monolith). KHÔNG trả bí mật. LLM hỏi llm-gateway, đồ thị/chỉ mục hỏi
kg-rag; không với tới ⇒ báo rõ, không làm hỏng trang. Hàng đợi = sự kiện chưa phát + nút chưa chiếu của case-service."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from case_service import remote
from case_service.access import require_admin
from case_service.config import settings
from case_service.models import Outbox, Pending


def status(db: Session, user) -> dict:
    require_admin(db, user, "system", "xem trạng thái hệ thống")
    try:
        llm_info = remote.get("llm").usage_today()
    except Exception as exc:  # noqa: BLE001
        llm_info = {"configured": False, "unreachable": type(exc).__name__, "model": "-",
                    "embed_model": settings.gemini_embed_model, "embed_dim": settings.gemini_embed_dim, "rpm": 0,
                    "embed_texts_per_min": 0, "daily_cap": 0, "used_today": 0, "failed_today": 0}
    last_sync = db.scalar(select(func.max(Pending.processed_at)))
    last_err = db.scalar(select(Pending.last_error).where(Pending.processed_at.is_(None), Pending.last_error.is_not(None)).limit(1))
    unpublished = db.scalar(select(func.count()).select_from(Outbox).where(Outbox.published_at.is_(None))) or 0
    pend = db.scalar(select(func.count()).select_from(Pending).where(Pending.processed_at.is_(None))) or 0
    graph_info: dict = {"configured": False, "sync_on": bool(settings.graph_sync), "pending_outbox": pend + unpublished,
                        "last_synced_at": last_sync.isoformat() if last_sync else None, "last_error": last_err}
    embedding = {"active_chunks": 0, "pending": 0}
    try:
        kg = remote.get("kgrag").status()
        graph_info.update(dict(kg.get("graph", {})))
        if graph_info.get("configured") and "nodes" in graph_info:
            graph_info.setdefault("matches_postgres", None)
        embedding = kg.get("embedding", embedding)
    except Exception as exc:  # noqa: BLE001
        graph_info.update(matches_postgres=None, unreachable=type(exc).__name__)
    return {"agent_mode_default": settings.agent_mode, "llm": llm_info, "graph": graph_info, "embedding": embedding}
