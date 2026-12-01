"""Bản giả của monolith (backend/tests/fakes.py) nạp theo đường dẫn — test agent-service là test TÍCH HỢP agent + API công
cụ của monolith chạy trong tiến trình; identity/kg-rag/document/approval/payment/llm-gateway là bản giả dùng chung."""
import importlib.util
import sys
from pathlib import Path

_p = Path(__file__).resolve().parents[3] / "backend" / "tests" / "fakes.py"
_spec = importlib.util.spec_from_file_location("mono_fakes", _p)
_m = sys.modules.get("mono_fakes")
if _m is None:
    _m = importlib.util.module_from_spec(_spec)
    sys.modules["mono_fakes"] = _m
    _spec.loader.exec_module(_m)
globals().update({k: v for k, v in vars(_m).items() if not k.startswith("__")})
