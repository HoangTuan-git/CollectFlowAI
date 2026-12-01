#!/usr/bin/env bash
# Chạy test CỤM trên project riêng `collectflow-ct` (docs/09 §0). 0 lượt Gemini. Không đụng cụm dev.
#   bash tests_cluster/run.sh            # dựng/cập nhật cụm test, seed, chạy pytest
# Bí mật: sinh ngẫu nhiên vào infrastructure/.env.ct (gitignore) nếu chưa có; KHÔNG in ra.
set -euo pipefail
cd "$(dirname "$0")/../infrastructure"
ENVF=.env.ct
if [ ! -f "$ENVF" ]; then
  python - "$ENVF" <<'PY'
import secrets, sys
keys = ["POSTGRES_SUPERUSER_PASSWORD", "APP_DB_PASSWORD", "JWT_SECRET", "DEMO_PASSWORD", "NEO4J_PASSWORD"] + \
       [f"{s.upper()}_DB_PASSWORD" for s in "identity customer ledger case approval payment document kgrag agent llm report".split()]
with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
    for k in keys:
        f.write(f"{k}={secrets.token_urlsafe(24)}\n")
PY
fi
DC=(docker compose -p collectflow-ct --env-file "$ENVF" -f docker-compose.yml -f docker-compose.ct.yml)
SERVICES=(postgres redis backend gateway)          # mỗi đợt thêm service đã tách vào đây
"${DC[@]}" up -d --build --wait "${SERVICES[@]}"
"${DC[@]}" --profile init run --rm db-init >/dev/null
"${DC[@]}" exec -T backend python scripts/seed_demo.py >/dev/null
"${DC[@]}" --profile ct run --rm --build cluster-tests "$@"
