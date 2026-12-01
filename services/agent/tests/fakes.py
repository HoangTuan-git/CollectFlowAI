"""Bản giả dùng chung với bộ ba case + ledger + customer chạy trong tiến trình (services/case/tests/core.py, D15 M4) —
CÙNG một module (`core_fakes`) để test agent và lõi thấy cùng trạng thái giả."""
import importlib.util
import sys
from pathlib import Path

_p = Path(__file__).resolve().parents[2] / "case" / "tests" / "core.py"
_m = sys.modules.get("core_harness")
if _m is None:
    _spec = importlib.util.spec_from_file_location("core_harness", _p)
    _m = importlib.util.module_from_spec(_spec)
    sys.modules["core_harness"] = _m
    _spec.loader.exec_module(_m)
CORE = _m.CORE
core = _m
globals().update({k: v for k, v in vars(_m.fakes).items() if not k.startswith("__")})
