#!/usr/bin/env bash
# freshness_check.sh — kiểm warroom còn khớp hệ thống không. CHỈ ĐỌC, không sửa gì.
#   bash _warroom/freshness_check.sh
# Cột "ghi" = giá trị warroom đang ghi (SỬA TAY khi số đổi, kèm chú thích ngày + lý do). Cột "thực tế" = đo lúc chạy.
# Thêm dòng kiểm khi có số đo cốt lõi mới (vd số hóa đơn demo, số ca eval) — mỗi dòng ứng với một M<n>.

set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1   # về gốc repo
export MSYS_NO_PATHCONV=1

MISMATCH=0
RED=$'\e[31m'; GRN=$'\e[32m'; DIM=$'\e[2m'; RST=$'\e[0m'
row() { # nhãn | ghi | thực tế
  if [ "$2" = "$3" ]; then printf "  ${GRN}OK  ${RST} %-48s %s\n" "$1" "$3"
  else MISMATCH=$((MISMATCH+1)); printf "  ${RED}LỆCH${RST} %-48s ghi=%-14s thực tế=%s\n" "$1" "$2" "$3"; fi
}

echo; echo "════ FRESHNESS CHECK — $(date '+%Y-%m-%d %H:%M') ════"

# ── 1. Warroom tự nhất quán ───────────────────────────────────────────────────
echo; echo "${DIM}[1] Warroom${RST}"
NEWEST_SESSION=$(ls _warroom/sessions/S*.md 2>/dev/null | sort | tail -1 | sed -E 's#.*/S[0-9]+_([0-9-]{10}).*#\1#')
TINH_THE_DATE=$(grep -m1 -oE 'Cập nhật: [0-9]{4}-[0-9]{2}-[0-9]{2}' _warroom/TINH_THE.md | grep -oE '[0-9-]{10}')
if [[ "$TINH_THE_DATE" < "$NEWEST_SESSION" ]]; then
  MISMATCH=$((MISMATCH+1)); printf "  ${RED}LỆCH${RST} %-48s TINH_THE=%s < phiên mới nhất=%s\n" "TINH_THE cũ hơn phiên mới nhất" "$TINH_THE_DATE" "$NEWEST_SESSION"
else printf "  ${GRN}OK  ${RST} %-48s %s\n" "TINH_THE không cũ hơn phiên mới nhất" "$TINH_THE_DATE"; fi
# 29/11 (S02): D1–D4, D1′, D5–D14.
row "số quyết định đã chốt (decisions/LOG.md)" "16" "$(grep -cE '^\| \*\*D[0-9]+' _warroom/decisions/LOG.md)"
# 29/11: bảng Q ở docs/06 giữ làm lịch sử (đã chốt bằng D5–D10), ô ☐ không còn ý nghĩa.
row "số câu hỏi Q còn ô ☐ (lịch sử)" "12" "$(grep -cE '^\| Q[0-9]+ .*☐ \|$' docs/06_ke_hoach_va_quyet_dinh.md)"

# ── 2. Code ───────────────────────────────────────────────────────────────────
echo; echo "${DIM}[2] Code${RST}"
# 02/12 (S02, M31): D15 M4 — backend/ (monolith) đã xoá; mọi test đơn vị nằm ở libs/ + services/* (scripts/test_all.sh,
# ~3 phút do agent + case chạy bộ ba case/ledger/customer thật trong tiến trình). Đếm số service có thư mục tests.
row "service có test đơn vị (services/*/tests; gateway Caddy không có)" "11" "$(ls -d services/*/tests 2>/dev/null | wc -l | tr -d ' ')"
row "còn thư mục code backend/app (phải 0)" "0" "$(git ls-files backend | wc -l | tr -d ' ')"
# 29/11: harness đã gỡ hết phụ thuộc NexisHire.
row "file còn import module NexisHire" "0" "$(grep -rlE 'gemini_limiter|llm_policy|ollama_service|usage_context|agent import violations' services --include=*.py 2>/dev/null | grep -v __pycache__ | wc -l | tr -d ' ')"

# ── 3. Hạ tầng (bỏ qua nếu Docker chưa chạy) ─────────────────────────────────
echo; echo "${DIM}[3] Hạ tầng${RST}"
if docker info >/dev/null 2>&1; then
  # 01/12 (S02, M26): postgres + backend + frontend + neo4j + redis + gateway đang chạy (cụm test collectflow-ct không tính) (container eval dùng một lần làm số tạm tăng). Tắt Docker thì dòng này LỆCH — chỉ là nhắc, không phải lỗi.
  row "container collectflow đang chạy" "16" "$(docker ps --filter 'label=com.docker.compose.project=collectflow' -q | wc -l | tr -d ' ')"
  # 02/12 (S02, M32): compose khai báo 11 service Python (identity … audit-report) + api-gateway = 12 service. Số này đổi ⇔ thêm/bớt service.
  row "service Python khai báo trong compose" "11" "$(grep -cE '^  (identity|llm-gateway|customer|ledger|case|document|kg-rag|approval|payment|agent|report):$' infrastructure/docker-compose.yml)"
else printf "  ${DIM}--  Docker chưa chạy, bỏ qua${RST}\n"; fi

echo
if [ "$MISMATCH" -eq 0 ]; then echo "${GRN}Khớp hết.${RST}"; else echo "${RED}${MISMATCH} chỗ LỆCH — báo chủ dự án trước khi làm việc.${RST}"; fi
