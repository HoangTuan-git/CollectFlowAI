# case-service (D15, docs/09 M4). Build context = gốc repo: docker compose -f infrastructure/docker-compose.yml build case
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/case
COPY services/constraints.txt /tmp/constraints.txt
COPY services/case/requirements.txt .
RUN pip install --no-cache-dir -c /tmp/constraints.txt -r requirements.txt
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir --no-deps /srv/libs/collectflow_common
COPY services/case/ /srv/case/
RUN useradd -r -u 10001 app
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn case_service.main:app --host 0.0.0.0 --port 8000"]
