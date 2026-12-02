"""API llm-gateway-service (chỉ token DỊCH VỤ). Lỗi có `code` để bên gọi dựng lại đúng ngoại lệ:
budget | daily_cap | provider_daily_quota (429) · not_configured (503) · provider_error (502)
· invalid_input (422, chưa tốn lượt) · invalid_output (502, mô hình trả sai schema — lượt đã tốn)."""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from collectflow_common.auth import JwtVerifier, Principal
from collectflow_common.errors import Forbidden, Unauthorized
from llm_service import gateway
from llm_service.config import settings
from llm_service.db import get_db
from llm_service.models import LlmTaskLog


_bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def get_verifier() -> JwtVerifier:
    return JwtVerifier(settings.identity_jwks_url)


def current(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if cred is None:
        raise Unauthorized("Thiếu token dịch vụ.")
    return get_verifier().principal(cred.credentials)


def need(scope: str):
    """Chỉ token DỊCH VỤ có `scope`."""
    def dep(p: Principal = Depends(current)) -> Principal:
        if not p.is_service or scope not in p.scopes:
            raise Forbidden(f"Cần token dịch vụ có scope '{scope}'.")
        return p
    return dep


class GenerateIn(BaseModel):
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] = []
    temperature: float = 0.0
    run_id: str | None = None
    max_calls: int | None = None


class ExtractIn(BaseModel):
    """Ảnh (base64 + mime) + lời dặn CỐ ĐỊNH của bên gọi + JSON schema đầu ra. Không nhận văn bản nào khác."""
    image_b64: str
    mime: str
    prompt: str
    response_schema: dict[str, Any]
    run_id: str | None = None
    max_calls: int | None = None


class EmbedIn(BaseModel):
    texts: list[str]
    kind: Literal["document", "query"] = "document"
    run_id: str | None = None
    max_calls: int | None = None


def _err(status: int, code: str, detail: str, used: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail, "code": code, "calls_used": used})


def _run(fn):
    try:
        out = fn()
    except gateway.InvalidInput as e:
        return _err(422, "invalid_input", str(e), gateway.calls_used())
    except gateway.InvalidOutput as e:
        return _err(502, "invalid_output", str(e), gateway.calls_used())
    except gateway.ProviderDailyQuota as e:
        return _err(429, "provider_daily_quota", str(e), gateway.calls_used())
    except gateway.DailyCapExceeded as e:
        return _err(429, "daily_cap", str(e), gateway.calls_used())
    except gateway.BudgetExceeded as e:
        return _err(429, "budget", str(e), gateway.calls_used())
    except ValueError as e:
        if "GEMINI_API_KEY" in str(e):
            return _err(503, "not_configured", str(e), gateway.calls_used())
        return _err(502, "provider_error", f"{type(e).__name__}: {e}"[:500], gateway.calls_used())
    except Exception as e:  # noqa: BLE001 — lỗi nhà cung cấp: trả nguyên thông điệp để bên gọi phân loại hạ tầng
        return _err(502, "provider_error", f"{type(e).__name__}: {e}"[:500], gateway.calls_used())
    return out


router = APIRouter(prefix="/v1", tags=["llm"])


@router.post("/generate")
def generate(body: GenerateIn, _p: Principal = Depends(need("llm:generate")), db: Session = Depends(get_db)):
    gateway.set_call_budget(body.max_calls)
    gateway.caller_var.set(_p.id.removeprefix("svc:"))   # đặt TRONG endpoint (contextvar không truyền từ dependency)

    def call():
        out = gateway.generate(db, body.run_id, body.messages, body.tools, temperature=body.temperature)
        return {**out, "calls_used": gateway.calls_used()}
    return _run(call)


@router.post("/embed")
def embed(body: EmbedIn, _p: Principal = Depends(need("llm:embed")), db: Session = Depends(get_db)):
    gateway.set_call_budget(body.max_calls)
    gateway.caller_var.set(_p.id.removeprefix("svc:"))   # đặt TRONG endpoint (contextvar không truyền từ dependency)

    def call():
        vecs = gateway.embed(db, body.texts, body.kind, run_id=body.run_id)
        return {"vectors": vecs, "calls_used": gateway.calls_used()}
    return _run(call)


@router.post("/extract")
def extract(body: ExtractIn, _p: Principal = Depends(need("llm:extract")), db: Session = Depends(get_db)):
    """K3: trích dữ liệu có cấu trúc từ ẢNH (biên lai khách gửi). Route đồng bộ ⇒ FastAPI chạy trong threadpool (SDK
    đồng bộ không chặn vòng sự kiện). Cùng trần ngày/ngân sách/nhịp/log với generate. KHÔNG che PII được cho ảnh."""
    gateway.set_call_budget(body.max_calls)
    gateway.caller_var.set(_p.id.removeprefix("svc:"))

    def call():
        out = gateway.extract(db, body.image_b64, body.mime, body.prompt, body.response_schema, run_id=body.run_id)
        return {**out, "model": settings.gemini_model, "calls_used": gateway.calls_used()}
    return _run(call)


@router.get("/usage/today")
def usage_today(_p: Principal = Depends(need("llm:usage")), db: Session = Depends(get_db)):
    """Trạng thái cho UC04 + trần ngày (không trả khoá)."""
    from datetime import datetime, timezone

    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    rows = db.execute(select(LlmTaskLog.status, func.count()).where(LlmTaskLog.at >= start)
                      .group_by(LlmTaskLog.status)).all()
    used = {s: int(n) for s, n in rows}
    return {"configured": bool(settings.gemini_api_key), "model": settings.gemini_model,
            "embed_model": settings.gemini_embed_model, "embed_dim": settings.gemini_embed_dim,
            "rpm": settings.gemini_rpm, "embed_texts_per_min": settings.gemini_embed_rpm,
            "daily_cap": settings.gemini_daily_cap, "used_today": sum(used.values()), "failed_today": used.get("failed", 0)}


@router.post("/wait-idle")
def wait_idle(_p: Principal = Depends(need("llm:generate"))):
    """Eval: chờ quỹ nhịp đầy lại trước mỗi ca (như nhân viên bấm điều tra từng hồ sơ)."""
    return {"waited_s": gateway._limiter.wait_idle()}
