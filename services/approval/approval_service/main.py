"""approval-service — chạy: uvicorn approval_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from approval_service.config import settings
from approval_service.db import SessionLocal
from approval_service.models import PRODUCER, Outbox
from approval_service.routes import router

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    background.append(OutboxRelay(SessionLocal, Outbox, RedisStreamsBroker(settings.redis_url), PRODUCER))

app = create_service_app("approval", [router], background=background,
                         description="UC09–UC10: đề xuất + phê duyệt; Rule Engine gọi đồng bộ lúc thực thi (B3), B5.")
