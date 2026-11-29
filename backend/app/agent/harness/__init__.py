"""harness — khung chạy agent dùng chung (vòng lặp tool calling + các chốt bằng code).

Harness KHÔNG biết nghiệp vụ. Cố ý không import gì ở đây (tránh vòng import với services.llm_gateway):
dùng `from app.agent.harness.loop import run_agent`, `from app.agent.harness.types import ...`.
"""
