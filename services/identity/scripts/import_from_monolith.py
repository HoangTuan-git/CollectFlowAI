"""Chuyển dữ liệu MỘT LẦN (docs/09 M1): chép bảng `users` của monolith sang identity, GIỮ NGUYÊN id + password_hash
(mọi bảng của monolith trỏ tới id cũ). Chạy được nhiều lần: email đã có thì cập nhật, không nhân đôi.

    MONOLITH_DATABASE_URL=postgresql+psycopg://... DATABASE_URL=postgresql+psycopg://identity_user:...@postgres/identity_db \
        python scripts/import_from_monolith.py

Không in mật khẩu/hash; chỉ in số bản ghi. PHẢI chạy TRƯỚC migration 0004 của monolith (bỏ cột password_hash)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from identity_service.db import SessionLocal  # noqa: E402
from identity_service.models import User  # noqa: E402


def main() -> int:
    src_url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not src_url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    src = create_engine(src_url)
    with src.connect() as c:
        cols = {r[0] for r in c.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"))} if src.dialect.name == "postgresql" else None
        if cols is not None and not cols:
            # cụm dựng TRẮNG (vd CI): DB monolith có (script init tạo) nhưng rỗng ⇒ không có gì để chép, không phải lỗi
            print("identity: monolith không có bảng users — bỏ qua.")
            return 0
        if cols is not None and "password_hash" not in cols:
            print("DỪNG: bảng users của monolith không còn password_hash (migration 0004 đã chạy?).", file=sys.stderr)
            return 1
        rows = c.execute(text("SELECT id, email, password_hash, full_name, role, approval_limit, active FROM users")).all()
    created = updated = skipped = 0
    with SessionLocal() as db:
        for r in rows:
            if not r.password_hash:
                skipped += 1            # hàng BẢN SAO (do sự kiện từ identity tạo) — nguồn đúng đã ở identity
                continue
            u = db.scalar(select(User).where(User.email == r.email))
            if u is None:
                u = User(id=r.id, email=r.email)
                db.add(u)
                created += 1
            elif u.id != r.id:
                print(f"DỪNG: email {r.email} đã có ở identity với id KHÁC id monolith — cần xử lý tay.", file=sys.stderr)
                return 1
            else:
                # đã có ở identity ⇒ identity là nguồn đúng; KHÔNG ghi đè bằng dữ liệu cũ của monolith
                # (vd hạn mức/khoá vừa đổi ở identity). Chạy lại script là vô hại.
                updated += 1
                continue
            u.password_hash, u.full_name, u.role = r.password_hash, r.full_name, r.role
            u.approval_limit, u.active = int(r.approval_limit or 0), bool(r.active)
        try:
            db.commit()
        except Exception as exc:  # noqa: BLE001 — KHÔNG in tham số câu lệnh (chứa hash mật khẩu)
            db.rollback()
            print(f"DỪNG: ghi identity lỗi ({type(exc).__name__}).", file=sys.stderr)
            return 1
    print(f"identity: chép {created} người dùng từ monolith (mới {created}, đã có — giữ nguyên {updated}, "
          f"bỏ qua bản sao {skipped}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
