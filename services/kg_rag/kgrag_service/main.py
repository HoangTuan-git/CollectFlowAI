"""kg-rag-service — chạy: uvicorn kgrag_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from kgrag_service.config import settings
from kgrag_service.db import SessionLocal
from kgrag_service.routes import router

background = []
if settings.redis_url:
    from collectflow_common.broker import RedisStreamsBroker
    from kgrag_service.consumer import make_consumer

    background.append(make_consumer(SessionLocal, RedisStreamsBroker(settings.redis_url)))

app = create_service_app("kg-rag", [router], background=background,
                         description="Knowledge Graph (bản chiếu, không mang tiền) + đoạn văn + truy xuất neo đồ thị.")
