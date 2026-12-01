#!/bin/sh
# D15 (docs/08 §2.1, Q15e): MỘT cụm Postgres, MỖI service một database + một user riêng.
# Chạy được nhiều lần (idempotent) bởi container `db-init`: tạo user/DB nếu chưa có, đặt lại mật khẩu theo .env.
# Service nào chưa có biến <TÊN>_DB_PASSWORD thì bỏ qua (tách dần theo docs/09). Mật khẩu KHÔNG cài cứng.
set -eu
export PGPASSWORD="$POSTGRES_SUPERUSER_PASSWORD"
PSQL="psql -v ON_ERROR_STOP=1 -h postgres -U postgres -d postgres -tA"

for svc in identity customer ledger case approval payment document kgrag agent llm report; do
  var=$(echo "${svc}_DB_PASSWORD" | tr '[:lower:]' '[:upper:]')
  pw=$(printenv "$var" || true)
  if [ -z "$pw" ]; then
    echo "bỏ qua $svc (chưa đặt $var)"; continue
  fi
  user="${svc}_user"; db="${svc}_db"
  if [ "$($PSQL -c "SELECT 1 FROM pg_roles WHERE rolname='$user'")" != "1" ]; then
    $PSQL -c "CREATE ROLE $user LOGIN"
  fi
  # mật khẩu đi qua biến psql (:'pw', đọc từ stdin — psql không nội suy biến trong -c) để không lộ ra log
  echo "ALTER ROLE $user WITH PASSWORD :'pw';" | $PSQL -v pw="$pw" >/dev/null
  for d in "$db" "${db}_test"; do
    if [ "$($PSQL -c "SELECT 1 FROM pg_database WHERE datname='$d'")" != "1" ]; then
      $PSQL -c "CREATE DATABASE $d OWNER $user"
    fi
    # không user nào khác kết nối được DB của service này
    $PSQL -c "REVOKE CONNECT ON DATABASE $d FROM PUBLIC" >/dev/null
  done
  echo "ok $svc"
done
