# agent-service (D15, docs/09 M5). Build context = gốc repo: docker compose -f infrastructure/docker-compose.yml build agent
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/agent
COPY services/constraints.txt /tmp/constraints.txt
COPY services/agent/requirements.txt .
RUN pip install --no-cache-dir -c /tmp/constraints.txt -r requirements.txt
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir --no-deps /srv/libs/collectflow_common
COPY services/agent/ /srv/agent/
# K7: bộ dữ liệu giả lập ~100 hồ sơ — scripts/reset_demo.py nạp lại sau reset (đi qua api-gateway như người dùng)
COPY scripts/sim_load.py /srv/agent/scripts/sim_load.py
COPY data_sim/ /srv/data_sim/
RUN useradd -r -u 10001 app
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn agent_service.main:app --host 0.0.0.0 --port 8000"]
