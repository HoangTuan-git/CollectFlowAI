"""Bộ eval `gialap` (K9): 100 hồ sơ HS- của bộ dữ liệu giả lập (`scripts/sim_eval_cases.py` sinh `eval_cases_gialap.json`).

Ca khoá bằng `invoice_no` (mã HS- đánh theo thứ tự mở ⇒ không dùng làm khoá) + `phu_trach` (email người phụ trách).
Trước khi chạy, `resolve_cases` tra mã hồ sơ bằng `GET /cases` của CHÍNH người phụ trách (phạm vi B8: staff chỉ thấy hồ sơ
của mình ⇒ thấy được tức là đúng chủ) và đăng ký chủ hồ sơ vào `env.case_owner` ⇒ điều tra/đọc ý định bằng tài khoản đó,
như người dùng thật mở hồ sơ của mình. Không I/O nào khác ngoài API người dùng qua `env.c`.
"""
from __future__ import annotations

from typing import Any


def resolve_cases(env: Any, cases: list[dict]) -> tuple[list[dict], list[str]]:
    """Trả (ca đã gắn `case` = mã hồ sơ, danh sách invoice_no KHÔNG tra được). Ca không tra được giữ `case` = invoice_no
    (điều tra sẽ báo lỗi ca đó — runner ghi `error`, không làm sập cả lượt)."""
    seen: dict[str, dict[str, list[str]]] = {}
    for email in sorted({c["phu_trach"] for c in cases}):
        rows = env._ok(env.c.get("/cases", headers=env.user(email)))
        by_inv: dict[str, list[str]] = {}
        for r in rows:
            by_inv.setdefault(str(r.get("invoice_no") or ""), []).append(r["code"])
        seen[email] = by_inv
    out, missing, used = [], [], set()
    for c in cases:
        codes = seen[c["phu_trach"]].get(c["invoice_no"], [])
        if len(codes) != 1 or codes[0] in used:
            missing.append(c["invoice_no"])
            out.append({**c, "case": c["invoice_no"]})
            continue
        used.add(codes[0])
        env.case_owner[codes[0]] = env.user(c["phu_trach"])
        out.append({**c, "case": codes[0]})
    return out, missing


def select(cases: list[dict], only: set[str] | None, limit: int | None) -> list[dict]:
    """Lọc `--only` (id ca G… hoặc mã hoá đơn INV-S…) rồi lấy `limit` ca đầu (thứ tự file)."""
    picked = [c for c in cases if not only or c["id"] in only or c.get("invoice_no") in only]
    return picked[:limit] if limit is not None else picked


def theo_nhom(results: list[dict]) -> dict[str, tuple[int, int]]:
    """{nhóm (kịch bản): (đạt, tổng)} — thứ tự theo tên nhóm."""
    out: dict[str, list[int]] = {}
    for r in results:
        x = out.setdefault(r.get("nhom") or "", [0, 0])
        x[0] += 1 if r.get("passed") else 0
        x[1] += 1
    return {k: (v[0], v[1]) for k, v in sorted(out.items())}
