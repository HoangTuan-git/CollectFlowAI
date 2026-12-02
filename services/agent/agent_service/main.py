"""agent-service — chạy: uvicorn agent_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from agent_service.config import settings
from agent_service.db import SessionLocal
from agent_service.models import PRODUCER, Outbox
from agent_service.routes import router

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    background.append(OutboxRelay(SessionLocal, Outbox, RedisStreamsBroker(settings.redis_url), PRODUCER))
if settings.agent_batch_worker:
    from agent_service.batches import BatchWorker   # K11: hàng đợi điều tra hàng loạt (luồng nền, khoá thuê từng lô)

    background.append(BatchWorker(SessionLocal))

app = create_service_app("agent", [router], background=background,
                         description="UC07–UC09: AI Agent điều tra công nợ; tool gọi API thay người dùng; không ghi tiền (B1).")
