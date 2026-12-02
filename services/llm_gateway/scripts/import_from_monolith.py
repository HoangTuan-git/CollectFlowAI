"""Chuyển dữ liệu MỘT LẦN (docs/09 M1): chép `llm_task_logs` của monolith sang llm-gateway (giữ id) để trần lượt/ngày
và trạng thái UC04 đếm đúng cả lượt cũ. Chạy lại được (bỏ qua id đã có).

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from llm_service.db import SessionLocal  # noqa: E402
from llm_service.models import LlmTaskLog  # noqa: E402


def main() -> int:
    src_url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not src_url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    eng = create_engine(src_url)
    with eng.connect() as c:
        if eng.dialect.name == "postgresql" and c.execute(text("SELECT to_regclass('llm_task_logs')")).scalar() is None:
            # cụm dựng TRẮNG (vd CI): DB monolith rỗng ⇒ không có gì để chép, không phải lỗi
            print("llm-gateway: monolith không có bảng llm_task_logs — bỏ qua.")
            return 0
        rows = c.execute(text("SELECT id, run_id, model, tokens_in, tokens_out, latency_ms, status, error, at "
                              "FROM llm_task_logs")).all()
    n = 0
    with SessionLocal() as db:
        have = set(db.scalars(select(LlmTaskLog.id)))
        for r in rows:
            if r.id in have:
                continue
            db.add(LlmTaskLog(id=r.id, run_id=r.run_id, caller="monolith", model=r.model, tokens_in=r.tokens_in or 0,
                              tokens_out=r.tokens_out or 0, latency_ms=r.latency_ms or 0, status=r.status,
                              error=r.error, at=r.at))
            n += 1
        db.commit()
    print(f"llm-gateway: chép {n}/{len(rows)} dòng llm_task_logs từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
