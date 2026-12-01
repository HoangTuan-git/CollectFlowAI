# Build context = gốc repo (cần cả backend/ lẫn data/ cho seed): docker compose -f infrastructure/docker-compose.yml build backend
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# D15: thư viện hạ tầng dùng chung (JWT RS256/JWKS, client HTTP, outbox/inbox, Redis Streams)
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir --no-deps /srv/libs/collectflow_common
COPY backend/ /srv/backend/
COPY data/ /srv/data/
EXPOSE 8000
# Migration rồi chạy API. Seed demo chạy tay: docker compose exec backend python scripts/seed_demo.py
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
