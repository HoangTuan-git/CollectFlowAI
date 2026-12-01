#!/usr/bin/env bash
# Chạy MỌI test đơn vị (D15): thư viện chung, monolith còn lại, từng service đã tách. Không cần Docker, 0 lượt Gemini.
# Test cụm chạy riêng: bash tests_cluster/run.sh
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/Scripts/python"; [ -x "$PY" ] || PY="$ROOT/.venv/bin/python"
fail=0
run() {  # $1 = nhãn, $2 = thư mục, $3 = python
  local out; out=$(cd "$2" && "$3" -m pytest -q -p no:cacheprovider 2>&1 | tail -1)
  echo "$1: $out"
  echo "$out" | grep -qE "failed|error" && fail=1
}
run "libs/collectflow_common" "$ROOT/libs/collectflow_common" "$PY"
if [ -d "$ROOT/backend" ]; then
  BPY="$ROOT/backend/.venv/Scripts/python"; [ -x "$BPY" ] || BPY="$ROOT/backend/.venv/bin/python"
  run "backend (monolith)" "$ROOT/backend" "$BPY"
fi
for d in "$ROOT"/services/*/; do
  [ -d "$d/tests" ] && run "services/$(basename "$d")" "$d" "$PY"
done
exit $fail
