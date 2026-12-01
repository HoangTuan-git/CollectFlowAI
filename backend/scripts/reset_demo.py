"""Đặt lại dữ liệu demo của MONOLITH về trạng thái ban đầu (P4). D15 (docs/09 M2): chính sách + tài liệu (document-service),
đoạn văn + đồ thị + embed (kg-rag) đặt lại bằng script của service đó; M6 gộp thành một lệnh cho cả cụm.

    DEMO_PASSWORD=... python scripts/reset_demo.py

Seed lại dữ liệu demo (xoá theo mã CF-/KH- rồi nạp lại; tài khoản demo lấy từ identity) ⇒ phát lại phép chiếu đồ thị
(outbox → kg-rag). Không gọi Gemini. Không in mật khẩu / khoá.
"""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password:
        print("Thiếu DEMO_PASSWORD. Dừng.", file=sys.stderr)
        return 1
    from app.db import SessionLocal
    from app.services import graph
    from scripts.seed_demo import seed

    with SessionLocal() as db:
        res = seed(db, password)
        out = graph.process_outbox(db)      # phát ngay phép chiếu (không chờ worker) — cùng khoá với worker (M15)
    print(f"Seed: {res['cases']} hồ sơ; phát {out.get('emitted', out.get('processed', 0))} phép chiếu đồ thị.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
