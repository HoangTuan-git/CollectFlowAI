"""llm-gateway-service — chạy: uvicorn llm_service.main:app --port 8000"""
from collectflow_common.app import create_service_app
from llm_service.routes import router, user_router

app = create_service_app("llm-gateway", [router, user_router],
                         description="Lối ra DUY NHẤT tới Gemini: generate + embed, log, ngân sách, nhịp, trần ngày (B6).")
