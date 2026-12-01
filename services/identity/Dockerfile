# identity-service (D15). Build context = gốc repo: docker compose -f infrastructure/docker-compose.yml build identity
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/identity
COPY services/constraints.txt /tmp/constraints.txt
COPY services/identity/requirements.txt .
RUN pip install --no-cache-dir -c /tmp/constraints.txt -r requirements.txt
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir --no-deps /srv/libs/collectflow_common
COPY services/identity/ /srv/identity/
# Khoá RS256 nằm ở volume /keys (sinh một lần nếu chưa có); chạy không root
RUN useradd -r -u 10001 app && mkdir -p /keys && chown app /keys
USER app
ENV JWT_KEY_DIR=/keys
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn identity_service.main:app --host 0.0.0.0 --port 8000"]
