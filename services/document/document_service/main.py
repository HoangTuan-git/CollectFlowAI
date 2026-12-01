"""document-service — chạy: uvicorn document_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from collectflow_common.outbox import OutboxRelay
from document_service.config import settings
from document_service.db import SessionLocal
from document_service.models import PRODUCER, Outbox
from document_service.routes import router

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker

    background.append(OutboxRelay(SessionLocal, Outbox, RedisStreamsBroker(settings.redis_url), PRODUCER))

app = create_service_app("document", [router], background=background,
                         description="UC03: chính sách + phiên bản, tài liệu nghiệp vụ (tải, trích văn bản, duyệt, thu hồi).")
