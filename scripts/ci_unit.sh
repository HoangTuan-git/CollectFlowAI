#!/usr/bin/env bash
# CI (GitHub Actions, job `unit`): chạy MỌI test đơn vị như scripts/test_all.sh — thư viện chung + từng service, mỗi bộ chạy
# TRONG thư mục của nó (conftest dựa vào cwd/sys.path). Khác test_all.sh: python lấy từ môi trường (biến PY, mặc định
# python3/python — không .venv), quyết định hỏng theo MÃ THOÁT của pytest, in toàn bộ log của bộ hỏng, tổng hợp cuối.
# Không cần Docker, 0 lượt Gemini. Dùng cục bộ: PY=.venv/Scripts/python bash scripts/ci_unit.sh
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-$(command -v python3 || command -v python)}"
[ -n "$PY" ] || { echo "không tìm thấy python (đặt biến PY)"; exit 2; }
case "$PY" in */*) [ "${PY#/}" = "$PY" ] && PY="$PWD/$PY" ;; esac   # đường dẫn tương đối ⇒ tuyệt đối (mỗi bộ test cd riêng)
"$PY" --version || { echo "python không chạy được: $PY"; exit 2; }
fail=0
failed=()
summary=()
run() {  # $1 = nhãn, $2 = thư mục
  local out rc
  out=$(cd "$2" && "$PY" -m pytest -q -p no:cacheprovider 2>&1); rc=$?
  local last; last=$(printf '%s\n' "$out" | tail -1)
  summary+=("$1: $last")
  if [ $rc -ne 0 ]; then
    fail=1; failed+=("$1")
    echo "::group::HỎNG $1 (pytest thoát $rc)"
    printf '%s\n' "$out"
    echo "::endgroup::"
  else
    echo "$1: $last"
  fi
}
run "libs/collectflow_common" "$ROOT/libs/collectflow_common"
for d in "$ROOT"/services/*/; do
  [ -d "$d/tests" ] && run "services/$(basename "$d")" "$d"
done
echo
echo "== Tổng hợp test đơn vị"
printf '  %s\n' "${summary[@]}"
if [ $fail -ne 0 ]; then
  echo "HỎNG: ${failed[*]}"
fi
exit $fail
