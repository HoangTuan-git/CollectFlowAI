"""Chuyển dữ liệu MỘT LẦN (docs/09 M5): agent_runs + tool_traces của monolith sang agent-service, GIỮ id; thêm mã hồ sơ và
người phụ trách bằng join trên DB monolith. Chỉ THÊM (id đã có thì bỏ qua). Không phát sự kiện (đồ thị: kg-rag dựng lại
từ /internal/graph/export).

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from agent_service.db import SessionLocal  # noqa: E402
from agent_service.models import AgentRun, ToolTrace  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('agent_runs')")).scalar() is None:
            print("agent: monolith không còn bảng agent_runs — bỏ qua.")
            return 0
        runs = c.execute(text("SELECT r.*, dc.code AS case_code, dc.owner_id FROM agent_runs r "
                              "LEFT JOIN debt_cases dc ON dc.id = r.case_id")).mappings().all()
        traces = c.execute(text("SELECT * FROM tool_traces")).mappings().all()
    n = 0
    with SessionLocal() as db:
        have_r = set(db.scalars(select(AgentRun.id)))
        have_t = set(db.scalars(select(ToolTrace.id)))
        for r in runs:
            if r["id"] in have_r:
                continue
            db.add(AgentRun(id=r["id"], case_id=r["case_id"], case_code=r["case_code"], owner_id=r["owner_id"],
                            user_id=r["user_id"], mode=r["mode"], status=r["status"], question=r["question"],
                            result=r["result"], started_at=r["started_at"], finished_at=r["finished_at"]))
            have_r.add(r["id"])
            n += 1
        db.flush()
        for t in traces:
            if t["id"] in have_t or t["run_id"] not in have_r:
                continue
            db.add(ToolTrace(id=t["id"], run_id=t["run_id"], step=t["step"], tool=t["tool"], args=t["args"], ok=t["ok"],
                             error=t["error"], output=t["output"], ms=t["ms"]))
            n += 1
        db.commit()
    print(f"agent: chép {n} bản ghi (lượt chạy + vết tool) từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
