"""audit-report-service — chạy: uvicorn report_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from report_service.config import settings
from report_service.db import SessionLocal
from report_service.routes import router

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker
    from report_service.consumer import make_consumer

    background.append(make_consumer(SessionLocal, RedisStreamsBroker(settings.redis_url)))

app = create_service_app("audit-report", [router], background=background,
                         description="UC12: nhật ký kiểm toán tập trung từ sự kiện audit.recorded của mọi service.")
