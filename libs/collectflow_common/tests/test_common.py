"""Test thư viện hạ tầng (docs/09 M0): JWT/JWKS, client HTTP, outbox → broker → inbox đúng một lần, chống lặp, dead-letter."""
import json
import os

import httpx
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common import auth
from collectflow_common.app import create_service_app, make_engine, make_session_factory
from collectflow_common.broker import InMemoryBroker
from collectflow_common.errors import Conflict, NotFound, Unavailable
from collectflow_common.events import Envelope, stream_of
from collectflow_common.http import ServiceHttp
from collectflow_common.ids import det_id
from collectflow_common.inbox import Consumer, make_inbox_model
from collectflow_common.outbox import OutboxRelay, emit, emit_audit, make_outbox_model, publish_pending, track_entities

PRIV, PUB = auth.generate_keypair()
KID = "k1"


# ---------- JWT ----------
def test_user_and_service_tokens_roundtrip():
    v = auth.JwtVerifier(public_keys={KID: PUB})
    t = auth.sign(PRIV, KID, {"typ": "user", "sub": "u1", "role": "staff", "email": "s@x", "approval_limit": 5}, 10)
    p = v.principal(t)
    assert (p.id, p.role, p.approval_limit, p.is_service) == ("u1", "staff", 5, False) and p.token == t
    s = v.principal(auth.sign(PRIV, KID, {"typ": "service", "sub": "svc:approval", "scope": "ledger:read rules:check"}, 5))
    assert s.is_service and s.scopes == {"ledger:read", "rules:check"}


def test_bad_signature_expired_and_unknown_kid_rejected():
    v = auth.JwtVerifier(public_keys={KID: PUB})
    other_priv, _ = auth.generate_keypair()
    for tok in (auth.sign(other_priv, KID, {"typ": "user", "sub": "u"}, 5),        # sai khoá
                auth.sign(PRIV, KID, {"typ": "user", "sub": "u"}, -1),              # hết hạn
                auth.sign(PRIV, "lạ", {"typ": "user", "sub": "u"}, 5),              # kid không biết
                "rác"):
        with pytest.raises(Exception) as e:
            v.principal(tok)
        assert getattr(e.value, "status_code", None) == 401


def test_jwks_document_verifies_via_http_fetch():
    doc = auth.jwks_document(PUB, KID)
    calls = []
    v = auth.JwtVerifier("http://identity/.well-known/jwks.json", http_get=lambda url: calls.append(url) or doc)
    assert v.principal(auth.sign(PRIV, KID, {"typ": "user", "sub": "u2", "role": "admin"}, 5)).role == "admin"
    v.principal(auth.sign(PRIV, KID, {"typ": "user", "sub": "u3", "role": "admin"}, 5))
    assert len(calls) == 1                                               # cache


def _app_with_auth(on_deny=None):
    a = auth.Auth(auth.JwtVerifier(public_keys={KID: PUB}), on_deny=on_deny)
    from fastapi import APIRouter
    r = APIRouter()

    @r.get("/admin-only")
    def _a(p=Depends(a.require_role("admin"))):
        return {"id": p.id}

    @r.get("/internal/x")
    def _b(p=Depends(a.require_scope("ledger:read"))):
        return {"svc": p.id}

    @r.get("/boom")
    def _c():
        raise Conflict("trùng")

    return TestClient(create_service_app("t", [r]))


def test_role_and_scope_dependencies_and_error_format():
    denied = []
    c = _app_with_auth(on_deny=lambda p, d: denied.append((p.id, d)))
    staff = auth.sign(PRIV, KID, {"typ": "user", "sub": "s1", "role": "staff"}, 5)
    admin = auth.sign(PRIV, KID, {"typ": "user", "sub": "a1", "role": "admin"}, 5)
    svc = auth.sign(PRIV, KID, {"typ": "service", "sub": "svc:case", "scope": "ledger:read"}, 5)
    assert c.get("/api/admin-only").status_code == 401
    assert c.get("/api/admin-only", headers={"Authorization": f"Bearer {staff}"}).status_code == 403
    assert denied and denied[0][0] == "s1"                              # lần bị từ chối được báo để ghi audit
    assert c.get("/api/admin-only", headers={"Authorization": f"Bearer {admin}"}).json() == {"id": "a1"}
    assert c.get("/api/internal/x", headers={"Authorization": f"Bearer {admin}"}).status_code == 403   # người dùng ≠ dịch vụ
    assert c.get("/api/internal/x", headers={"Authorization": f"Bearer {svc}"}).json() == {"svc": "svc:case"}
    r = c.get("/api/boom")
    assert r.status_code == 409 and r.json() == {"detail": "trùng"}
    assert r.headers.get("X-Request-Id")
    assert c.get("/api/health").json()["status"] == "ok"


# ---------- HTTP giữa service ----------
def test_http_client_maps_errors_retries_reads_not_writes():
    calls = {"GET": 0, "POST": 0}

    def handler(req: httpx.Request):
        calls[req.method] += 1
        assert req.headers["Authorization"] == "Bearer TK" and req.headers["X-Request-Id"]
        if req.url.path == "/nf":
            return httpx.Response(404, json={"detail": "không thấy"})
        return httpx.Response(503, json={"detail": "bận"})

    h = ServiceHttp("http://ledger", "ledger", transport=httpx.MockTransport(handler), sleep=lambda s: None)
    with pytest.raises(NotFound) as e:
        h.as_user("TK").get("/nf")
    assert e.value.detail == "không thấy"
    with pytest.raises(Unavailable):
        h.as_user("TK").get("/x")
    assert calls["GET"] == 1 + 3                       # đọc: thử lại 2 lần
    with pytest.raises(Unavailable):
        h.as_user("TK").post("/x", {"a": 1})
    assert calls["POST"] == 1                          # ghi không khoá idempotency: KHÔNG thử lại
    with pytest.raises(Unavailable):
        h.as_user("TK").post("/x", {"a": 1}, idempotency_key="k")
    assert calls["POST"] == 1 + 3


def test_http_connection_error_is_unavailable():
    def handler(req):
        raise httpx.ConnectError("down")
    h = ServiceHttp("http://x", "payment", transport=httpx.MockTransport(handler), sleep=lambda s: None)
    with pytest.raises(Unavailable) as e:
        h.as_user("t").get("/open-requests")
    assert "payment" in e.value.detail


def test_det_id_stable():
    assert det_id("invoice", "INV-1001") == det_id("invoice", "INV-1001") != det_id("invoice", "INV-1002")


# ---------- outbox / inbox ----------
class Base(DeclarativeBase):
    pass


class Thing(Base):
    __tablename__ = "things"
    id: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str]


class Seen(Base):
    __tablename__ = "seen"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_id: Mapped[str]


Outbox = make_outbox_model(Base)
Inbox = make_inbox_model(Base)


@pytest.fixture()
def SF():
    eng = make_engine("sqlite://")
    Base.metadata.create_all(eng)
    return make_session_factory(eng)


def test_outbox_written_in_same_transaction_and_rolled_back_with_it(SF):
    with SF() as s:
        emit(s, Outbox, "ledger", "payment.recorded", "p1", {"amount": 1})
        s.rollback()
        assert s.scalar(select(Outbox)) is None                    # rollback ⇒ không có sự kiện "ma"
        emit_audit(s, Outbox, "ledger", "u1", "import", "invoice", None, after={"created": 2})
        s.commit()
        row = s.scalar(select(Outbox))
        assert row.type == "audit.recorded" and row.envelope["data"]["action"] == "import"


def test_track_entities_emits_upsert_and_delete(SF):
    from sqlalchemy.orm import Session as _S

    class TrackedSession(_S):
        pass

    track_entities(Outbox, "svc", {Thing: ("thing", lambda o: {"id": o.id, "code": o.code})}, session_cls=TrackedSession)
    from sqlalchemy.orm import sessionmaker
    SFT = sessionmaker(bind=SF.kw["bind"], class_=TrackedSession, expire_on_commit=False)
    with SFT() as s:
        t = Thing(id="t1", code="A")
        s.add(t)
        s.commit()
        t.code = "B"
        s.commit()
        s.delete(t)
        s.commit()
        types = [(r.type, r.envelope["data"]) for r in s.scalars(select(Outbox).order_by(Outbox.seq))]
    assert types == [("thing.upserted", {"id": "t1", "code": "A"}), ("thing.upserted", {"id": "t1", "code": "B"}),
                     ("thing.deleted", {"id": "t1"})]


def test_relay_then_consumer_exactly_once_even_if_delivered_twice(SF):
    broker = InMemoryBroker()
    with SF() as s:
        for i in range(3):
            emit(s, Outbox, "payment", "payment_request.settled", f"r{i}", {"i": i})
        s.commit()
    assert publish_pending(SF, Outbox, broker, "payment") == 3
    assert publish_pending(SF, Outbox, broker, "payment") == 0          # đã phát thì không phát lại
    # giao lặp: phát lại nguyên tin đầu (ít nhất một lần)
    first = broker.streams[stream_of("payment")][0][1]
    broker.publish(stream_of("payment"), first)

    def handle(s, env: Envelope):
        s.add(Seen(event_id=env.event_id))

    c = Consumer(broker, [stream_of("payment")], "ledger", SF, Inbox, {"payment_request.settled": handle})
    assert c.run_once() == 4
    with SF() as s:
        assert len(list(s.scalars(select(Seen)))) == 3                   # đúng một lần về hiệu quả
    assert broker.pending_count(stream_of("payment"), "ledger") == 0


def test_failing_handler_is_retried_then_dead_lettered(SF):
    broker = InMemoryBroker()
    with SF() as s:
        emit(s, Outbox, "payment", "x.y", "a", {})
        s.commit()
    publish_pending(SF, Outbox, broker, "payment")
    n = {"calls": 0}

    def bad(s, env):
        n["calls"] += 1
        s.add(Seen(event_id="tạm"))
        raise RuntimeError("hỏng")

    c = Consumer(broker, [stream_of("payment")], "ledger", SF, Inbox, {"x.y": bad}, max_attempts=3)
    for _ in range(5):
        c.run_once()
    assert n["calls"] == 3
    with SF() as s:
        assert s.scalar(select(Seen)) is None                            # rollback mỗi lần
        assert s.scalar(select(Inbox)) is None
    assert len(broker.streams["deadletter.ledger"]) == 1
    assert broker.pending_count(stream_of("payment"), "ledger") == 0


def test_relay_keeps_order_and_retries_when_broker_down(SF):
    class Down(InMemoryBroker):
        fail = True

        def publish(self, stream, fields):
            if self.fail:
                raise ConnectionError("redis down")
            return super().publish(stream, fields)

    b = Down()
    with SF() as s:
        emit(s, Outbox, "p", "a.b", "1", {"n": 1})
        emit(s, Outbox, "p", "a.b", "2", {"n": 2})
        s.commit()
    r = OutboxRelay(SF, Outbox, b, "p")
    assert r.run_once() == 0
    b.fail = False
    assert r.run_once() == 2
    assert [json.loads(f["event"])["data"]["n"] for _, f in b.streams["events.p"]] == [1, 2]


@pytest.mark.skipif(not os.environ.get("REDIS_TEST_URL"), reason="cần REDIS_TEST_URL (redis thật, DB rỗng)")
def test_redis_streams_roundtrip(SF):
    from collectflow_common.broker import RedisStreamsBroker
    b = RedisStreamsBroker(os.environ["REDIS_TEST_URL"])
    b.r.flushdb()
    with SF() as s:
        emit(s, Outbox, "p", "a.b", "1", {"n": 1})
        s.commit()
    publish_pending(SF, Outbox, b, "p")
    got = []
    c = Consumer(b, ["events.p"], "g", SF, Inbox, {"a.b": lambda s, e: got.append(e.data)})
    c.run_once(block_ms=100)
    assert got == [{"n": 1}]


# ---------- hợp đồng ----------
def _spec():
    from fastapi import APIRouter
    from pydantic import BaseModel, ConfigDict

    class CheckIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        invoice_id: str
        action: str
        amount: int | None = None

    r = APIRouter()

    @r.post("/rules/check-action")
    def _ck(body: CheckIn):
        return {"status": "PASS"}

    @r.get("/internal/invoices/{invoice_id}/open-requests")
    def _or(invoice_id: str):
        return {"count": 0}

    return create_service_app("ledger", [r]).openapi()


def test_contract_recorder_accepts_valid_and_rejects_drift():
    from collectflow_common.contracts import ContractError, ContractRecorder

    rec = ContractRecorder(_spec(), lambda req: httpx.Response(200, json={"status": "PASS"}))
    h = ServiceHttp("http://ledger", "ledger", transport=rec, sleep=lambda s: None)
    assert h.as_user("t").post("/api/rules/check-action", {"invoice_id": "i", "action": "collect_remaining"})["status"] == "PASS"
    h.as_user("t").get("/api/internal/invoices/abc/open-requests")
    with pytest.raises(ContractError, match="thiếu trường"):
        h.as_user("t").post("/api/rules/check-action", {"action": "x"})
    with pytest.raises(ContractError, match="trường lạ"):
        h.as_user("t").post("/api/rules/check-action", {"invoice_id": "i", "action": "x", "so_tien": 1})
    with pytest.raises(ContractError, match="không có trong hợp đồng"):
        h.as_user("t").get("/api/rules/khong-co")
    assert len(rec.calls) == 2
