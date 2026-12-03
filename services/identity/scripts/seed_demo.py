"""Seed 4 tài khoản demo cho identity-service (id tất định `det_id("user", email)`; giữ id cũ nếu email đã có).
Mật khẩu lấy từ DEMO_PASSWORD (không in ra). Chạy: python scripts/seed_demo.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collectflow_common.ids import det_id  # noqa: E402
from identity_service import service  # noqa: E402
from identity_service.db import SessionLocal  # noqa: E402

DEMO_USERS = [
    ("admin@demo.local", "Quản trị hệ thống (demo)", "admin", 0),          # IT: KHÔNG quyền tài chính (K15)
    ("manager@demo.local", "Quản trị (demo)", "manager", 100_000_000),   # K22: hiển thị "Quản trị"
    ("staff@demo.local", "Nhân viên tài chính (demo)", "finance_staff", 5_000_000),
    ("staff2@demo.local", "Nhân viên tài chính 2 (demo)", "finance_staff", 5_000_000),
]


def seed(db, password: str) -> dict[str, str]:
    ids = {}
    for email, name, role, limit in DEMO_USERS:
        u = service.upsert_seed_user(db, det_id("user", email), email, password, name, role, limit)
        db.flush()
        ids[email] = u.id
    db.commit()
    return ids


if __name__ == "__main__":
    pw = os.environ.get("DEMO_PASSWORD", "")
    if len(pw) < 6:
        print("DỪNG: đặt DEMO_PASSWORD (≥ 6 ký tự).", file=sys.stderr)
        sys.exit(2)
    with SessionLocal() as db:
        out = seed(db, pw)
    print(f"identity: {len(out)} tài khoản demo sẵn sàng.")
