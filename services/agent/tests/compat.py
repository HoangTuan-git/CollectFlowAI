"""Lớp tương thích cho test chuyển từ monolith: giữ chữ ký `agent_runs.investigate(db, user, …)` / `get_run` và
`run_all(cases, db=, staff=, admin=, …)`. Bên trong gọi agent-service THẬT (runs.investigate) với JWT của người dùng
đặt vào ngữ cảnh request — tool gọi API công cụ của monolith qua HTTP (cùng tiến trình) như trên cụm."""
from __future__ import annotations

import csv
import io
from contextlib import contextmanager

from collectflow_common.auth import Principal
from collectflow_common.context import user_token_var

from agent_service import runs
from agent_service.agent.eval import runner
from agent_service.db import SessionLocal as AgentSession
from tests import fakes


def principal(u) -> Principal:
    return Principal(id=u.id, role=u.role, email=u.email, full_name=u.full_name, approval_limit=u.approval_limit,
                     token=fakes.identity_token(u.email))


@contextmanager
def as_user(u):
    tok = user_token_var.set(fakes.identity_token(u.email))
    try:
        yield
    finally:
        user_token_var.reset(tok)


class _AgentRuns:
    def investigate(self, db, user, case_ref, question=None, mode=None, llm=None, intake_llm=None, letter_llm=None):
        with as_user(user), AgentSession() as adb:
            return runs.investigate(adb, principal(user), case_ref, question, mode, llm=llm, intake_llm=intake_llm,
                                    letter_llm=letter_llm)

    def get_run(self, db, user, run_id):
        with as_user(user), AgentSession() as adb:
            return runs.get_run(adb, principal(user), run_id)


agent_runs = _AgentRuns()


def snapshot(_db, invoice_id):
    """Snapshot Rule Engine của ledger (hỏi case ĐỒNG BỘ phản hồi gần nhất — như trên cụm)."""
    from ledger_service.snapshots import build_snapshot
    fakes.CORE.led_db.expire_all()
    return build_snapshot(fakes.CORE.led_db, invoice_id)


def reseed(_db=None, _pw=None):
    """Đặt lại dữ liệu demo của case + ledger + customer (thay `scripts.seed_demo.seed` của monolith cũ)."""
    fakes.CORE.restore()


def _manager(db):
    from sqlalchemy import select
    from case_service.models import User
    return db.scalar(select(User).where(User.email == "manager@demo.local"))


class InProcessEnv:
    """Setup qua services của case/ledger (như người dùng thật), điều tra qua agent-service thật."""

    def __init__(self, db, staff, admin, manager=None):
        self.db, self.staff, self.admin = db, staff, admin
        self.manager = manager if manager is not None else _manager(db)   # K15: tải/duyệt văn bản = Kế toán trưởng

    def setup(self, case: dict) -> None:
        from case_service import cases as case_service
        from ledger_service import service as ledger
        for step in case.get("setup") or []:
            if step["kind"] == "agreement":
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["invoice_no", "type", "new_due_date", "status", "note"])
                w.writerow([step["invoice_no"], step["type"], step.get("new_due_date", ""), step["status"], step.get("note", "")])
                res = ledger.import_csv(fakes.CORE.led_db, principal(self.admin), "agreements",
                                        buf.getvalue().encode("utf-8"))
                if res["errors"]:
                    raise RuntimeError(f"setup agreement lỗi: {res['errors']}")
            elif step["kind"] == "response":
                case_service.add_response(self.db, self.staff, case["case"], step["text"], step.get("channel", "email"),
                                          bool(step.get("claims_paid", False)))
            elif step["kind"] == "document":
                who = self.manager if step.get("by", "admin") == "admin" else self.staff   # như gateway_env (K15)
                fakes.DOCUMENT.upload_as(who.id, who.role, filename=step["code"] + ".md", data=step["text"].encode(),
                                         kind=step["doc_kind"], title=step["title"], code=step["code"],
                                         case_ref=step.get("case"), contract_code=step.get("contract"), approve=True)
            else:
                raise ValueError(f"setup không hỗ trợ: {step['kind']}")

    def investigate(self, case_ref, question, mode, llm):
        return agent_runs.investigate(self.db, self.staff, case_ref, question, mode, llm=llm)

    def latest_response(self, case_ref):
        from case_service import cases as case_service
        r = case_service.latest_response(self.db, case_service.load_case(self.db, self.staff, case_ref)["case_id"])
        return None if r is None else {"intents": r.intents, "intent_source": r.intent_source}


def run_all(cases, *, db, staff, admin, **kw):
    return runner.run_all(cases, env=InProcessEnv(db, staff, admin), **kw)
