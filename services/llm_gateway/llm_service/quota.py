"""Hạn mức AI theo THÁNG (03/12, chủ dự án chốt): doanh nghiệp có MỘT hạn mức tổng (lượt gọi AI / tháng), quản trị chia cho
từng nhân viên. Đặt ở llm-gateway vì đây là lối ra DUY NHẤT tới mô hình (AGENTS.md) ⇒ không lượt gọi nào lọt.

- Đơn vị: LƯỢT GỌI AI (mỗi dòng `llm_task_logs`, kể cả lượt hỏng — vẫn tốn quota nhà cung cấp, như trần ngày).
- Chu kỳ: tháng dương lịch theo giờ Việt Nam (UTC+7).
- Lượt gọi THAY MẶT một nhân viên (bên gọi gửi `user_id`: điều tra LLM, đọc ảnh biên lai) ⇒ trừ phần của người đó VÀ hạn mức
  tổng. Lượt của HỆ THỐNG (không có user_id: embed tài liệu, eval nội bộ) ⇒ chỉ trừ hạn mức tổng.
- Hết phần ⇒ CHẶN gọi AI (`user_quota`); nhân viên vẫn làm việc bằng chế độ Quy tắc / nhập tay. Hết tổng ⇒ `company_quota`.
- Hạn mức tổng = 0 ⇒ TÍNH NĂNG TẮT (không chặn theo người) — để cụm đang chạy/eval không vỡ cho tới khi quản trị bật.
- Tổng phần đã chia KHÔNG được vượt hạn mức tổng (kiểm khi đặt). Nhân viên chưa được chia ⇒ 0 lượt.
"""
from __future__ import annotations

import contextvars
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from llm_service.models import AiQuotaAllocation, AiQuotaSetting, LlmTaskLog

VN = timezone(timedelta(hours=7))
user_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_user", default=None)


class QuotaExceeded(RuntimeError):
    code = "user_quota"


class CompanyQuotaExceeded(QuotaExceeded):
    code = "company_quota"


def month_window(now: datetime | None = None) -> tuple[datetime, str]:
    """(mốc đầu tháng theo giờ VN, đổi sang UTC naive để so với `llm_task_logs.at`) + nhãn 'YYYY-MM'."""
    now = (now or datetime.now(timezone.utc)).astimezone(VN)
    start_vn = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start_vn.astimezone(timezone.utc).replace(tzinfo=None), now.strftime("%Y-%m")


def total(db: Session) -> int:
    row = db.get(AiQuotaSetting, "default")
    return int(row.monthly_total) if row else 0


def allocation(db: Session, user_id: str) -> int:
    row = db.get(AiQuotaAllocation, user_id)
    return int(row.monthly_quota) if row else 0


def used(db: Session, user_id: str | None = None, *, start: datetime | None = None) -> int:
    start = start or month_window()[0]
    q = select(func.count()).select_from(LlmTaskLog).where(LlmTaskLog.at >= start)
    if user_id is not None:
        q = q.where(LlmTaskLog.user_id == user_id)
    return int(db.scalar(q) or 0)


def check(db: Session, user_id: str | None) -> None:
    """Gọi TRƯỚC mỗi lượt gọi mô hình (cùng chỗ trần ngày)."""
    cap = total(db)
    if cap <= 0:
        return
    start, _ = month_window()
    if used(db, start=start) >= cap:
        raise CompanyQuotaExceeded(f"Doanh nghiệp đã dùng hết {cap} lượt AI của tháng này. Dùng chế độ Quy tắc / nhập tay, "
                                   "hoặc nhờ quản trị tăng hạn mức tổng.")
    if user_id:
        mine = allocation(db, user_id)
        if used(db, user_id, start=start) >= mine:
            raise QuotaExceeded((f"Bạn đã dùng hết {mine} lượt AI được chia trong tháng này." if mine else
                                 "Bạn chưa được chia hạn mức AI.") + " Vẫn dùng được chế độ Quy tắc / nhập tay; liên hệ quản trị "
                                "để được cấp thêm.")


def summary(db: Session) -> dict:
    start, month = month_window()
    allocs = {a.user_id: int(a.monthly_quota) for a in db.scalars(select(AiQuotaAllocation))}
    used_by = dict(db.execute(select(LlmTaskLog.user_id, func.count()).where(LlmTaskLog.at >= start)
                              .group_by(LlmTaskLog.user_id)).all())
    all_used = sum(int(n) for n in used_by.values())
    cap = total(db)
    users = sorted(set(allocs) | {u for u in used_by if u}, key=str)
    return {"month": month, "enabled": cap > 0, "total": cap, "allocated": sum(allocs.values()),
            "unallocated": max(0, cap - sum(allocs.values())), "used_total": all_used,
            "used_system": int(used_by.get(None, 0)),
            "users": [{"user_id": u, "quota": allocs.get(u, 0), "used": int(used_by.get(u, 0)),
                       "remaining": max(0, allocs.get(u, 0) - int(used_by.get(u, 0)))} for u in users]}


def set_total(db: Session, actor: str, value: int) -> dict:
    if value < 0:
        raise ValueError("Hạn mức tổng không được âm.")
    allocated = int(db.scalar(select(func.coalesce(func.sum(AiQuotaAllocation.monthly_quota), 0))) or 0)
    if value and value < allocated:
        raise ValueError(f"Hạn mức tổng ({value}) nhỏ hơn phần đã chia ({allocated}). Giảm phần chia trước.")
    row = db.get(AiQuotaSetting, "default") or AiQuotaSetting(id="default")
    row.monthly_total, row.updated_by, row.updated_at = value, actor, datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(row)
    db.commit()
    return summary(db)


def set_allocation(db: Session, actor: str, user_id: str, value: int) -> dict:
    if value < 0:
        raise ValueError("Phần chia không được âm.")
    cap = total(db)
    others = int(db.scalar(select(func.coalesce(func.sum(AiQuotaAllocation.monthly_quota), 0))
                           .where(AiQuotaAllocation.user_id != user_id)) or 0)
    if cap > 0 and others + value > cap:
        raise ValueError(f"Vượt hạn mức tổng: đã chia cho người khác {others}, còn chia được tối đa {cap - others}.")
    row = db.get(AiQuotaAllocation, user_id) or AiQuotaAllocation(user_id=user_id)
    row.monthly_quota, row.updated_by, row.updated_at = value, actor, datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(row)
    db.commit()
    return summary(db)


def me(db: Session, user_id: str) -> dict:
    cap = total(db)
    mine, u = allocation(db, user_id), used(db, user_id)
    return {"month": month_window()[1], "enabled": cap > 0, "quota": mine, "used": u,
            "remaining": max(0, mine - u) if cap > 0 else None}
