"""Chuyển dữ liệu MỘT LẦN (docs/09 M5): audit_logs của monolith sang audit-report-service, GIỮ id (producer="monolith").
Từ M5 monolith ghi dòng audit tại chỗ với id = event_id của sự kiện audit.recorded ⇒ chạy lại không ghi trùng.
Chỉ THÊM (id đã có thì bỏ qua).

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from report_service.db import SessionLocal  # noqa: E402
from report_service.models import AuditLog  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('audit_logs')")).scalar() is None:
            print("report: monolith không còn bảng audit_logs — bỏ qua.")
            return 0
        rows = c.execute(text("SELECT * FROM audit_logs")).mappings().all()
    n = 0
    with SessionLocal() as db:
        have = set(db.scalars(select(AuditLog.id)))
        for r in rows:
            if r["id"] in have:
                continue
            db.add(AuditLog(id=r["id"], producer="monolith", actor_id=r["actor_id"], action=r["action"],
                            entity=r["entity"], entity_id=r["entity_id"], before=r["before"], after=r["after"], at=r["at"]))
            have.add(r["id"])
            n += 1
        db.commit()
    print(f"report: chép {n} dòng nhật ký kiểm toán từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
