# Bộ chạy test cụm (docs/09): gọi API qua api-gateway như frontend/eval. Thư viện chung cài từ libs/.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY services/constraints.txt /tmp/constraints.txt
COPY libs/collectflow_common /srv/libs/collectflow_common
RUN pip install --no-cache-dir -c /tmp/constraints.txt pytest httpx /srv/libs/collectflow_common
WORKDIR /srv/tests_cluster
