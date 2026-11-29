#!/bin/bash
# Chạy MỘT lần khi volume Postgres còn trống: tạo DB + user cho monolith (một DB collectflow_db)
# và collectflow_db_test cho test (test không bao giờ chạy trên DB dev).
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-EOSQL
  CREATE USER collectflow_user WITH PASSWORD '${APP_DB_PASSWORD}';
  CREATE DATABASE collectflow_db OWNER collectflow_user;
  CREATE DATABASE collectflow_db_test OWNER collectflow_user;
EOSQL
