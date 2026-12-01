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
python ../scripts/ensure_env_keys.py "$ENVF" >/dev/null     # mật khẩu DB từng service + bí mật client dịch vụ
DC=(docker compose -p collectflow-ct --env-file "$ENVF" -f docker-compose.yml -f docker-compose.ct.yml)
SERVICES=(postgres redis neo4j identity llm-gateway customer ledger case document kg-rag approval payment agent report gateway)   # mỗi đợt thêm service đã tách
"${DC[@]}" up -d --wait postgres redis
"${DC[@]}" --profile init run --rm db-init >/dev/null     # DB + user từng service TRƯỚC khi service khởi động
"${DC[@]}" up -d --build --wait --remove-orphans "${SERVICES[@]}"   # gỡ container của service đã bỏ (vd backend sau M4)
"${DC[@]}" restart gateway >/dev/null       # Caddy không tự nạp lại Caddyfile mount khi tệp đổi
# chuyển dữ liệu một lần (idempotent, giữ id) như trên cụm dev: users + llm_task_logs của monolith → identity, llm-gateway
"${DC[@]}" exec -T identity python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T llm-gateway python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T customer python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T ledger python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T case python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T document python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T kg-rag python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T approval python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T payment python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T agent python scripts/import_from_monolith.py >/dev/null
"${DC[@]}" exec -T report python scripts/import_from_monolith.py >/dev/null
# seed theo thứ tự phụ thuộc: identity (tài khoản demo) → customer → ledger (mã hợp đồng) → case (id hoá đơn, người phụ trách)
"${DC[@]}" exec -T identity python scripts/seed_demo.py >/dev/null
"${DC[@]}" exec -T customer python scripts/seed_demo.py >/dev/null
"${DC[@]}" exec -T ledger python scripts/seed_demo.py >/dev/null
"${DC[@]}" exec -T case python scripts/seed_demo.py >/dev/null
"${DC[@]}" exec -T document python scripts/seed_demo.py >/dev/null      # SAU case (liên kết hồ sơ hỏi case-service)
"${DC[@]}" exec -T approval python scripts/seed_demo.py >/dev/null      # CF-1009: đề xuất đã duyệt (TC-09)
"${DC[@]}" exec -T payment python scripts/seed_demo.py >/dev/null       # CF-1009: request ISSUED MOCK-DEMO1009
# build image test RIÊNG rồi chạy --no-deps: `run --build` dựng lại + khởi động lại cả service phụ thuộc ⇒ test chạy lúc
# service còn đang khởi động (502 lặt vặt — tìm ra ở M4)
"${DC[@]}" --profile ct build cluster-tests >/dev/null
"${DC[@]}" --profile ct up -d --wait "${SERVICES[@]}" >/dev/null
"${DC[@]}" --profile ct run --rm --no-deps cluster-tests "$@"
