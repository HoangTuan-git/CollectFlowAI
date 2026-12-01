# llm-gateway-service (D15). NƠI DUY NHẤT giữ GEMINI_API_KEY. Build context = gốc repo: docker compose -f infrastructure/docker-compose.yml build llm-gateway
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/llm
COPY services/constraints.txt /tmp/constraints.txt
COPY services/llm_gateway/requirements.txt .
RUN pip install --no-cache-dir -c /tmp/constraints.txt -r requirements.txt
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir --no-deps /srv/libs/collectflow_common
COPY services/llm_gateway/ /srv/llm/
RUN useradd -r -u 10001 app
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn llm_service.main:app --host 0.0.0.0 --port 8000"]
