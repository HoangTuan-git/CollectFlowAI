"""case-service — chạy: uvicorn case_service.main:app --port 8000"""
from fastapi.middleware.cors import CORSMiddleware

from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from collectflow_common.projq import ProjectionWorker
from case_service import graph, letters
from case_service.config import settings
from case_service.db import SessionLocal
from case_service.internal import router as internal
from case_service.models import PRODUCER, Outbox, Pending
from case_service.routes import router, tools

background = []
if settings.graph_sync:
    background.append(ProjectionWorker(SessionLocal, Pending, Outbox, PRODUCER, graph.project))
if settings.smtp_host:
    background.append(letters.LetterSender(SessionLocal))   # gửi thư đã được NGƯỜI duyệt (không gửi trong request)
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    from case_service import events

    broker = RedisStreamsBroker(settings.redis_url)
    background.append(OutboxRelay(SessionLocal, Outbox, broker, PRODUCER))
    background.append(events.make_consumer(SessionLocal, broker))

app = create_service_app("case", [router, tools, internal], background=background,
                         description="UC05–UC06, UC08: hồ sơ, phản hồi + ý định, chứng cứ; cổng đọc theo phạm vi hồ sơ (B8).")
# Frontend dev gọi thẳng (giữ hành vi của monolith); qua gateway/nginx thì cùng nguồn.
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
