"""identity-service — chạy: uvicorn identity_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from identity_service.config import settings
from identity_service.db import SessionLocal
from identity_service.models import PRODUCER, Outbox
from identity_service.routes import public, root

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    background.append(OutboxRelay(SessionLocal, Outbox, RedisStreamsBroker(settings.redis_url), PRODUCER))

app = create_service_app("identity", [public], background=background,
                         description="UC01: người dùng, đăng nhập, JWT RS256 + JWKS, token dịch vụ.")
app.include_router(root)
