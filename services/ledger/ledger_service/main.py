"""ledger-service — chạy: uvicorn ledger_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from collectflow_common.projq import ProjectionWorker
from ledger_service import events
from ledger_service.config import settings
from ledger_service.db import SessionLocal
from ledger_service.models import PRODUCER, Outbox, Pending
from ledger_service.routes import router

background = []
if settings.graph_sync:
    background.append(ProjectionWorker(SessionLocal, Pending, Outbox, PRODUCER, events.project))
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    broker = RedisStreamsBroker(settings.redis_url)
    background.append(OutboxRelay(SessionLocal, Outbox, broker, PRODUCER))
    background.append(events.make_consumer(SessionLocal, broker))

app = create_service_app("ledger", [router], background=background,
                         description="Sổ công nợ + Rule Engine (B2, B3): số dư, cờ, khuyến nghị, kiểm hành động/phê duyệt.")
