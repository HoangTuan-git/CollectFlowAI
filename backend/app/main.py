"""CollectFlow AI — FastAPI monolith (D15: đang thu nhỏ dần, docs/09). Đăng nhập/LLM đã tách sang identity, llm-gateway."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes import admin, agent, cases, internal, misc, payments, proposals
from app.services.errors import ServiceError

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Luồng nền (D15): (1) GRAPH_SYNC=on ⇒ chiếu thay đổi thành sự kiện graph.* (outbox); (2) có Redis ⇒ relay outbox
    lên `events.monolith` + nhận sự kiện của service đã tách (bản sao users, audit)."""
    from app.db import SessionLocal

    bg = []
    if settings.graph_sync:
        from app.services import graph

        bg.append(graph.GraphWorker(SessionLocal))
    if settings.redis_url:
        from collectflow_common.broker import RedisStreamsBroker
        from collectflow_common.outbox import OutboxRelay

        from app.models import Outbox
        from app.services import events

        broker = RedisStreamsBroker(settings.redis_url)
        bg.append(OutboxRelay(SessionLocal, Outbox, broker, "monolith"))
        bg.append(events.make_consumer(SessionLocal, broker))
    for b in bg:
        b.start()
    yield
    for b in reversed(bg):
        b.stop()


app = FastAPI(title="CollectFlow AI", version="0.1.0", lifespan=lifespan,
              description="Điều tra công nợ có kiểm soát: Rule Engine + phê duyệt + thanh toán mock.")

from collectflow_common.context import RequestContextMiddleware  # noqa: E402

app.add_middleware(RequestContextMiddleware)   # D15: request id + JWT người dùng để gọi service khác THAY người dùng (B8)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    msgs = "; ".join(f"{'.'.join(str(x) for x in e['loc'] if x not in ('body', 'query', 'path'))}: {e['msg']}" for e in exc.errors())
    return JSONResponse(status_code=422, content={"detail": f"Dữ liệu không hợp lệ: {msgs}"})


app.include_router(agent.router, prefix="/api")  # đăng ký TRƯỚC cases.router: thay route investigate 501 cũ
for r in (admin.router, cases.router, proposals.router, payments.router, misc.router, internal.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["misc"])
def health():
    return {"status": "ok"}
