"""Bộ ba customer + ledger + case THẬT chạy trong MỘT tiến trình (D15 M4) cho test case-service và test agent-service.

Mỗi service giữ DB riêng (SQLite trong bộ nhớ, engine riêng) và gọi nhau qua HTTP THẬT (transport của TestClient — không
mạng), bằng token dịch vụ ký bằng khoá test. Các service còn lại (identity, approval, payment, kg-rag, document,
llm-gateway) là bản giả ở `fakes.py`. Không có luồng nền: phép chiếu đồ thị gọi tay (`process_graph`).

    from core import CORE        # (import SAU khi đặt biến môi trường — xem `setup_env`)
    CORE.reset(); CORE.seed()
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def setup_env() -> None:
    os.environ.update({"DATABASE_URL": "sqlite://", "AS_OF_DATE": "2026-11-30", "IDENTITY_JWKS_URL": "",
                       "REDIS_URL": "", "GRAPH_SYNC": "off", "DEMO_PASSWORD": "demo-test-pw"})
    for svc in ("case", "ledger", "customer"):
        p = str(ROOT / "services" / svc)
        if p not in sys.path:
            sys.path.insert(0, p)


setup_env()

import importlib.util  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.http import ServiceHttp  # noqa: E402

from case_service import remote as case_remote, rules_meta, security as case_security  # noqa: E402
from case_service.db import SessionLocal as CaseSession, engine as case_engine  # noqa: E402
from case_service.main import app as case_app  # noqa: E402
from case_service.models import Base as CaseBase, User  # noqa: E402
from customer_service import remote as cus_remote  # noqa: E402
from customer_service.db import SessionLocal as CusSession, engine as cus_engine  # noqa: E402
from customer_service.main import app as cus_app  # noqa: E402
from customer_service.models import Base as CusBase  # noqa: E402
from ledger_service import remote as led_remote  # noqa: E402
from ledger_service.db import SessionLocal as LedSession, engine as led_engine  # noqa: E402
from ledger_service.main import app as led_app  # noqa: E402
from ledger_service.models import Base as LedBase  # noqa: E402


def _load(name: str, path: Path):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


fakes = _load("core_fakes", Path(__file__).with_name("fakes.py"))
ALL_SCOPES = ("case:read case:refs case:graph cases:write ledger:read ledger:graph ledger:payments:write rules:check "
              "customer:read customer:graph demo:reset")


def svc_token(scopes: str = ALL_SCOPES) -> str:
    return cauth.sign(fakes.PRIV, fakes.KID, {"typ": "service", "sub": "svc:test", "scope": scopes}, 60)


def _http(app, name: str) -> ServiceHttp:
    return ServiceHttp("http://" + name, name, transport=TestClient(app)._transport, service_token=svc_token,
                       timeout=60.0)


def _client(cls, app, name: str):
    obj = cls.__new__(cls)
    obj.h = _http(app, name)
    return obj


def _seed_mod(svc: str):
    return _load(f"seed_{svc}", ROOT / "services" / svc / "scripts" / "seed_demo.py")


class Core:
    APPS = {"case": case_app, "ledger": led_app, "customer": cus_app}

    def __init__(self):
        v = cauth.JwtVerifier(public_keys={fakes.KID: fakes.PUB})
        case_security.set_verifier(v)
        led_remote.auth.verifier = v
        cus_remote.auth.verifier = v
        ledger_c = _client(case_remote.HttpLedger, led_app, "ledger")
        for name, obj in (("ledger", ledger_c), ("customer", _client(case_remote.HttpCustomer, cus_app, "customer")),
                          ("identity", fakes.IDENTITY), ("approval", fakes.APPROVAL), ("payment", fakes.PAYMENT),
                          ("kgrag", fakes.KGRAG), ("llm", _FakeUsage())):
            case_remote.set_impl(name, obj)
        for name, obj in (("case", _client(led_remote.HttpCase, case_app, "case")), ("payment", fakes.PAYMENT),
                          ("customer", _client(led_remote.HttpCustomer, cus_app, "customer")),
                          ("identity", fakes.IDENTITY)):
            led_remote.set_impl(name, obj)
        for name, obj in (("case", _client(cus_remote.HttpCase, case_app, "case")), ("identity", fakes.IDENTITY)):
            cus_remote.set_impl(name, obj)
        self.ledger_http = _http(led_app, "ledger")

    # ---- dữ liệu
    def reset(self) -> None:
        for base, eng in ((CaseBase, case_engine), (LedBase, led_engine), (CusBase, cus_engine)):
            base.metadata.drop_all(eng)
            base.metadata.create_all(eng)
        rules_meta.reset()
        fakes.APPROVAL.reset()
        fakes.PAYMENT.reset()
        fakes.KGRAG.reset()
        self.case_db = CaseSession()
        self.led_db = LedSession()
        fakes.APPROVAL.bind(self.case_db, self.check_action)
        fakes.PAYMENT.bind(self.led_db)

    def seed(self) -> None:
        with CusSession() as s:
            _seed_mod("customer").seed(s)
        with LedSession() as s:
            _seed_mod("ledger").seed(s)
        with CaseSession() as s:
            _seed_mod("case").seed(s)
        self.case_db.expire_all()
        self.led_db.expire_all()

    _snap: dict | None = None

    def fresh(self) -> None:
        """Dữ liệu demo sạch cho MỘT test: seed thật một lần (qua HTTP giữa ba service), sau đó khôi phục ảnh chụp SQLite
        (nhanh, cùng nội dung). Bản giả + bộ nhớ đệm reset mỗi lần."""
        import sqlite3
        if Core._snap is None:
            self.reset()
            self.seed()
            self.close()
            Core._snap = {}
            for name, eng in (("case", case_engine), ("ledger", led_engine), ("customer", cus_engine)):
                dst = sqlite3.connect(":memory:", check_same_thread=False)
                eng.raw_connection().driver_connection.backup(dst)
                Core._snap[name] = dst
        else:
            for name, eng in (("case", case_engine), ("ledger", led_engine), ("customer", cus_engine)):
                Core._snap[name].backup(eng.raw_connection().driver_connection)
        rules_meta.reset()
        fakes.APPROVAL.reset()
        fakes.PAYMENT.reset()
        fakes.KGRAG.reset()
        self.case_db = CaseSession()
        self.led_db = LedSession()
        fakes.APPROVAL.bind(self.case_db, self.check_action)
        fakes.PAYMENT.bind(self.led_db)

    def restore(self) -> None:
        """Đặt lại dữ liệu demo GIỮA một test (eval tách ca) — giữ nguyên các phiên đang mở, chỉ khôi phục ảnh chụp."""
        for name, eng in (("case", case_engine), ("ledger", led_engine), ("customer", cus_engine)):
            Core._snap[name].backup(eng.raw_connection().driver_connection)
        fakes.APPROVAL.reset()
        fakes.APPROVAL.bind(self.case_db, self.check_action)
        fakes.PAYMENT.reset()
        fakes.PAYMENT.bind(self.led_db)
        self.case_db.expire_all()
        self.led_db.expire_all()

    def close(self) -> None:
        self.case_db.close()
        self.led_db.close()

    def check_action(self, invoice_id: str, action: str, amount):
        return self.ledger_http.as_service().post("/api/internal/rules/check-action",
                                                  {"invoice_id": invoice_id, "action": action, "amount": amount})

    def user(self, email: str) -> User:
        from sqlalchemy import select
        self.case_db.expire_all()
        return self.case_db.scalar(select(User).where(User.email == email))

    def process_graph(self) -> dict:
        """Chạy MỘT lượt chiếu đồ thị của cả ba service (thay luồng nền)."""
        from collectflow_common.projq import process
        from case_service import graph as cg
        from case_service.models import Outbox as CO, Pending as CP
        from customer_service import events as cue
        from customer_service.models import Outbox as CuO, Pending as CuP
        from ledger_service import events as le
        from ledger_service.models import Outbox as LO, Pending as LP
        out = {}
        for name, sf, P, O, fn in (("case", CaseSession, CP, CO, cg.project), ("ledger", LedSession, LP, LO, le.project),
                                   ("customer", CusSession, CuP, CuO, cue.project)):
            with sf() as s:
                out[name] = process(s, P, O, name, fn, limit=100_000)
        return out


class _FakeUsage:
    def usage_today(self):
        from collectflow_common.errors import Unavailable
        raise Unavailable("Không kết nối được llm-gateway: ConnectError.")

    def extract(self, body):
        """K3: mặc định llm-gateway không với tới ⇒ biên lai CHUA_TRICH_DUOC (test thay bằng bản giả riêng)."""
        from collectflow_common.errors import Unavailable
        raise Unavailable("Không kết nối được llm-gateway: ConnectError.")


class RoutedClient:
    """Một client cho test — định tuyến như api-gateway: nhập CSV khách/hợp đồng → customer; hoá đơn/giao dịch/thoả
    thuận → ledger; còn lại → case. `extra` = [(điều kiện(path), app)] ưu tiên trước (vd agent-service)."""

    def __init__(self, extra=()):
        self.case, self.ledger, self.customer = TestClient(case_app), TestClient(led_app), TestClient(cus_app)
        self.extra = [(cond, TestClient(app)) for cond, app in extra]

    def _pick(self, path: str):
        for cond, c in self.extra:
            if cond(path):
                return c
        if path.startswith(("/api/admin/imports/customers", "/api/admin/imports/contracts")):
            return self.customer
        if path.startswith("/api/admin/imports/"):
            return self.ledger
        return self.case

    def __getattr__(self, method):
        return lambda path, *a, **kw: getattr(self._pick(path), method)(path, *a, **kw)


CORE = Core()


def login(email: str) -> dict:
    return {"Authorization": f"Bearer {fakes.identity_token(email)}"}
