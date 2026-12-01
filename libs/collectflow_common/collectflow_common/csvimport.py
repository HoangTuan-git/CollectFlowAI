"""Nhập CSV dùng chung (D15 M4: customer-service + ledger-service — chuyển nguyên khung `imports.import_csv` của monolith).
Dòng sai ⇒ errors có số dòng (dòng 1 = tiêu đề); mỗi dòng một savepoint ⇒ lỗi một dòng không làm hỏng cả tệp."""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Callable

from sqlalchemy.orm import Session

from collectflow_common.errors import Invalid


class RowError(Exception):
    pass


def parse_date(v: str, col: str) -> date:
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise RowError(f"Cột {col}: ngày không hợp lệ '{v}' (định dạng YYYY-MM-DD).")


def parse_int(v: str, col: str, min_value: int) -> int:
    try:
        n = int(v)
    except ValueError:
        raise RowError(f"Cột {col}: số nguyên không hợp lệ '{v}'.")
    if n < min_value:
        raise RowError(f"Cột {col}: phải ≥ {min_value}.")
    return n


def run(db: Session, content: bytes, required: list[str], handler: Callable[[Session, dict], None]) -> dict:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Invalid("Tệp CSV phải mã hóa UTF-8.")
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in required if c not in header]
    if missing:
        return {"created": 0, "errors": [{"row": 1, "message": f"Thiếu cột: {', '.join(missing)}."}]}
    created, errors = 0, []
    for line_no, raw in enumerate(reader, start=2):
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        if not any(row.values()):
            continue
        empty = [c for c in required if not row.get(c)]
        if empty:
            errors.append({"row": line_no, "message": f"Thiếu giá trị: {', '.join(empty)}."})
            continue
        try:
            with db.begin_nested():
                handler(db, row)
                db.flush()
            created += 1
        except RowError as e:
            errors.append({"row": line_no, "message": str(e)})
        except Exception as e:  # noqa: BLE001 — lỗi ràng buộc DB khác: báo theo dòng
            errors.append({"row": line_no, "message": f"Lỗi dữ liệu: {type(e).__name__}"})
    return {"created": created, "errors": errors}
