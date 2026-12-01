"""customer-service — chạy: uvicorn customer_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from collectflow_common.projq import ProjectionWorker
from customer_service import events
from customer_service.config import settings
from customer_service.db import SessionLocal
from customer_service.models import PRODUCER, Inbox, Outbox, Pending
from customer_service.routes import router

background = []
if settings.graph_sync:
    background.append(ProjectionWorker(SessionLocal, Pending, Outbox, PRODUCER, events.project))
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker
    from collectflow_common.events import stream_of
    from collectflow_common.inbox import Consumer

    broker = RedisStreamsBroker(settings.redis_url)
    background.append(OutboxRelay(SessionLocal, Outbox, broker, PRODUCER))
    background.append(Consumer(broker, [stream_of("case")], "customer", SessionLocal, Inbox, events.HANDLERS,
                               consumer_name="customer"))

app = create_service_app("customer", [router], background=background,
                         description="UC02 (khách, hợp đồng): nhập CSV, người phụ trách, tra cứu cho service khác.")
