"""payment-service — chạy: uvicorn payment_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.events import stream_of
from collectflow_common.outbox import OutboxRelay
from payment_service.config import settings
from payment_service.db import SessionLocal
from payment_service.models import PRODUCER, Inbox, Outbox
from payment_service.routes import router


def _on_recorded(db, env):
    from payment_service.service import on_payment_recorded
    on_payment_recorded(db, env.data["provider_ref"], env.data.get("payment_id"))


background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker
    from collectflow_common.inbox import Consumer

    broker = RedisStreamsBroker(settings.redis_url)
    background.append(OutboxRelay(SessionLocal, Outbox, broker, PRODUCER))
    background.append(Consumer(broker, [stream_of("monolith")], "payment", SessionLocal, Inbox,
                               {"payment.recorded": _on_recorded}, consumer_name="payment"))

app = create_service_app("payment", [router], background=background,
                         description="UC10–UC11: yêu cầu thanh toán + MoMo Mock + callback idempotent (B4).")
