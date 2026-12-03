"""Điều tra HÀNG LOẠT (K11, docs/07 §10): xếp hàng nhiều hồ sơ, chạy NỀN tuần tự bằng ĐÚNG `runs.investigate()` của route
thường (một hiện thực ⇒ quyền, guard, chốt số, audit, vết tool, đề xuất + gửi duyệt y nguyên — "lô chạy như route thật").

Quyền (B8): lúc tạo lô, từng hồ sơ được kiểm qua case-service bằng JWT của người tạo (staff không phải chủ ⇒ mục `rejected`,
không lộ gì ngoài chuỗi chính người đó gửi; case-service tự audit lần bị từ chối). Lúc chạy nền KHÔNG có request ⇒ dùng lại
JWT GỐC của request tạo lô (lưu ở DB riêng của agent, xoá khi lô kết thúc/huỷ). JWT sắp/đã hết hạn ⇒ lô dừng, mục còn lại
`skipped` "phiên hết hạn". KHÔNG có scope dịch vụ nào cho agent đọc hồ sơ thay người dùng.

Bất biến tiền (B1): lô không có đường nào khác ngoài `runs.investigate` ⇒ chỉ đọc + tạo/gửi đề xuất; không duyệt, không
phát hành thanh toán.

Chạy: `BatchWorker` (luồng nền) gọi `process_once`: nhận MỘT lô bằng khoá thuê (UPDATE có điều kiện `worker IS NULL OR
lease_until < now` — an toàn nhiều replica; Postgres thêm `FOR UPDATE SKIP LOCKED` khi chọn), rồi nhận TỪNG mục bằng UPDATE
có điều kiện `status='queued'` ⇒ một mục không bao giờ chạy hai lần. Mục `running` còn lại khi nhận lô (replica trước chết /
container khởi động lại) ⇒ `failed` "bị gián đoạn", KHÔNG chạy lại tự động (lượt dở có thể đã tạo đề xuất).
"""
from __future__ import annotations

import logging
import socket
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.context import request_id_var, user_token_var
from collectflow_common.errors import Conflict, Invalid, NotFound, ServiceError, Unauthorized
from collectflow_common.outbox import emit_audit
from collectflow_common.roles import sees_all

from agent_service import api, runs
from agent_service.config import settings
from agent_service import llm_gateway as llm_client
from agent_service.llm_gateway import AiQuotaExceeded, BudgetExceeded, DailyCapExceeded, ProviderDailyQuota
from agent_service.models import PRODUCER, AgentBatch, AgentBatchItem, AgentRun, Outbox, utcnow

logger = logging.getLogger(__name__)

ACTIVE = ("queued", "running")
TERMINAL_ITEM = ("done", "failed", "skipped", "rejected", "cancelled")
CHON_CUA_TOI_MOI = "cua_toi_moi"
TRANG_THAI_MOI = ("NEW", "INVESTIGATING")
EST_S = {"rules": 5, "llm": 45}        # ước lượng thời gian một hồ sơ (cảnh báo JWT có thể hết hạn giữa lô)

MSG_REJECTED = "Không tìm thấy hồ sơ hoặc hồ sơ ngoài phạm vi của bạn."
MSG_TOKEN = ("Phiên đăng nhập của người tạo lô đã hết hạn nên lô dừng; đăng nhập lại rồi tạo lô mới cho các hồ sơ "
             "còn lại.")
MSG_INTERRUPTED = ("Bị gián đoạn: agent-service khởi động lại giữa lượt chạy. Không tự chạy lại (lượt dở có thể đã tạo "
                   "đề xuất) — mở lượt chạy/hồ sơ để kiểm tra rồi điều tra lại thủ công nếu cần.")

# Test tiêm LLM giả: hàm không tham số trả một bộ chuyển LLM cho MỖI hồ sơ (None ⇒ Gemini qua llm-gateway như route).
llm_factory: Callable[[], Any] | None = None


# ---------- tiện ích
def _token_exp(token: str) -> datetime:
    """Kiểm chữ ký + hạn JWT (Unauthorized nếu hỏng/hết hạn) và trả thời điểm hết hạn (UTC, naive)."""
    claims = api.auth.verifier.decode(token)
    return datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc).replace(tzinfo=None)


def _summary(result: dict | None) -> dict:
    res = result or {}
    ra = res.get("recommended_action") or {}
    return {"action": ra.get("type"), "amount": ra.get("amount"), "proposal_id": res.get("proposal_id"),
            "guardrail": (res.get("guardrail_result") or {}).get("status"),
            "answer": (res.get("answer") or "")[:400]}


def item_dict(it: AgentBatchItem) -> dict:
    return {"id": it.id, "ord": it.ord, "case_ref": it.case_ref, "case_id": it.case_id, "case_code": it.case_code,
            "status": it.status, "run_id": it.run_id, "error": it.error, "summary": it.summary,
            "started_at": it.started_at, "finished_at": it.finished_at}


def batch_dict(b: AgentBatch, items: list[AgentBatchItem] | None = None) -> dict:
    out = {"id": b.id, "user_id": b.user_id, "mode": b.mode, "status": b.status, "total": b.total,
           "done_count": b.done_count, "failed_count": b.failed_count, "skipped_count": b.skipped_count,
           "finished_count": b.done_count + b.failed_count + b.skipped_count,
           "max_calls": b.max_calls, "calls_used": b.calls_used, "stop_reason": b.stop_reason,
           "token_exp": b.token_exp, "created_at": b.created_at, "started_at": b.started_at,
           "finished_at": b.finished_at}
    if items is not None:
        out["items"] = [item_dict(i) for i in items]
    return out


def _items(db: Session, batch_id: str) -> list[AgentBatchItem]:
    return list(db.scalars(select(AgentBatchItem).where(AgentBatchItem.batch_id == batch_id)
                           .order_by(AgentBatchItem.ord)))


def _recount(db: Session, b: AgentBatch) -> None:
    rows = dict(db.execute(select(AgentBatchItem.status, func.count()).where(AgentBatchItem.batch_id == b.id)
                           .group_by(AgentBatchItem.status)).all())
    b.done_count = rows.get("done", 0)
    b.failed_count = rows.get("failed", 0) + rows.get("rejected", 0)
    b.skipped_count = rows.get("skipped", 0) + rows.get("cancelled", 0)


def _audit(db: Session, b: AgentBatch, actor_id: str | None, action: str, before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, "agent_batch", b.id, before=before, after=after)


# ---------- API (gọi từ routes, trong request ⇒ JWT người dùng ở user_token_var)
def _my_new_cases(user: Principal) -> list[str]:
    """Hồ sơ của CHÍNH người dùng ở NEW/INVESTIGATING — hỏi case-service bằng JWT người đó (không tự đọc DB case)."""
    h = api.case().h.as_user(api.user_token())
    rows: list[dict] = []
    for st in TRANG_THAI_MOI:
        rows += h.get("/api/cases", params={"status": st, "owner": user.id}) or []
    return [r["code"] for r in sorted({r["id"]: r for r in rows}.values(), key=lambda r: r["code"])]


def create_batch(db: Session, user: Principal, *, case_ids: list[str] | None = None, chon: str | None = None,
                 mode: str = "rules", max_calls: int | None = None) -> dict:
    runs.require_finance(db, user, "điều tra hàng loạt", "agent_batch")   # K15: admin không tạo lô
    if mode not in ("rules", "llm"):
        raise Invalid("Chế độ phải là 'rules' hoặc 'llm'.")
    if bool(case_ids) == bool(chon):
        raise Invalid("Gửi đúng MỘT trong hai: danh sách case_ids, hoặc chon='cua_toi_moi'.")
    if mode == "rules" and max_calls is not None:
        raise Invalid("max_calls chỉ dùng cho chế độ llm (chế độ quy tắc không gọi mô hình).")
    active = db.scalar(select(func.count()).select_from(AgentBatch)
                       .where(AgentBatch.user_id == user.id, AgentBatch.status.in_(ACTIVE)))
    if active:
        raise Conflict("Bạn đang có một lô điều tra chưa xong; chờ lô đó xong hoặc huỷ trước khi tạo lô mới.")
    cap = settings.agent_batch_max_items
    left_out = 0
    if chon:
        if chon != CHON_CUA_TOI_MOI:
            raise Invalid("chon chỉ nhận 'cua_toi_moi'.")
        refs = _my_new_cases(user)
        left_out = max(0, len(refs) - cap)
        refs = refs[:cap]
    else:
        refs = list(dict.fromkeys(str(r).strip() for r in case_ids if str(r).strip()))
        if len(refs) > cap:
            raise Invalid(f"Một lô tối đa {cap} hồ sơ (nhận {len(refs)}).")
    if not refs:
        raise Invalid("Bạn không có hồ sơ nào ở trạng thái NEW/INVESTIGATING để điều tra." if chon
                      else "Không có hồ sơ nào để điều tra.")
    exp = _token_exp(user.token)                       # JWT hỏng/hết hạn ⇒ 401 ngay, không tạo lô
    # B8: kiểm phạm vi TỪNG hồ sơ bằng JWT người dùng (case-service trả 404 + tự audit với staff không phải chủ)
    items: list[AgentBatchItem] = []
    seen: set[str] = set()
    for ref in refs:
        try:
            c = api.case().load_case(ref)
        except NotFound:
            items.append(AgentBatchItem(ord=len(items), case_ref=ref[:64], status="rejected", error=MSG_REJECTED))
            continue
        except ServiceError as exc:
            if exc.status_code == 403:
                items.append(AgentBatchItem(ord=len(items), case_ref=ref[:64], status="rejected", error=MSG_REJECTED))
                continue
            raise                                       # case-service không trả lời ⇒ không tạo lô kiểm dở
        if c["case_id"] in seen:
            continue
        seen.add(c["case_id"])
        items.append(AgentBatchItem(ord=len(items), case_ref=ref[:64], case_id=c["case_id"], case_code=c.get("code"),
                                    status="queued"))
    n = sum(1 for i in items if i.status == "queued")
    if n == 0:
        raise NotFound("Không có hồ sơ nào trong phạm vi của bạn để điều tra.")
    if mode == "llm":
        try:                                                  # hạn mức AI tháng (03/12): hết ⇒ không xếp lô LLM
            llm_client.check_ai_quota(user.id)
        except AiQuotaExceeded as e:
            raise runs.AiQuotaBlocked(str(e)) from None
        hard = settings.agent_batch_max_calls
        if max_calls is None:
            max_calls = min(settings.agent_batch_calls_per_case * n, hard)
        if max_calls < 1 or max_calls > hard:
            raise Invalid(f"max_calls phải trong khoảng 1–{hard} (trần lượt gọi mô hình cho cả lô).")
    b = AgentBatch(user_id=user.id, mode=mode, status="queued", total=len(items), max_calls=max_calls, calls_used=0,
                   user_token=user.token, token_exp=exp)
    db.add(b)
    db.flush()
    for it in items:
        it.batch_id = b.id
        db.add(it)
    db.flush()
    _recount(db, b)
    _audit(db, b, user.id, "agent_batch_create", after={
        "mode": mode, "max_calls": max_calls, "total": len(items), "queued": n,
        "rejected": len(items) - n, "chon": chon, "case_codes": [i.case_code for i in items if i.case_code]})
    db.commit()
    out = batch_dict(b, _items(db, b.id))
    est_s = EST_S[mode] * n
    left_s = (exp - utcnow()).total_seconds()
    if left_s < est_s + settings.agent_batch_token_margin_s:
        out["canh_bao"] = (f"Phiên đăng nhập còn khoảng {max(0, int(left_s // 60))} phút, lô ước tính "
                           f"{max(1, est_s // 60)} phút: có thể dừng giữa chừng vì phiên hết hạn (mục còn lại sẽ báo "
                           "rõ). Đăng nhập lại rồi tạo lô cho phần còn lại.")
    if left_out:
        out["bo_lai"] = left_out
        out.setdefault("canh_bao", "")
        out["canh_bao"] = (out["canh_bao"] + f" Còn {left_out} hồ sơ chưa đưa vào lô (tối đa {cap}/lô).").strip()
    return out


def _get_visible(db: Session, user: Principal, batch_id: str) -> AgentBatch:
    b = db.get(AgentBatch, batch_id)
    if b is None or (not sees_all(user.role) and b.user_id != user.id):   # K22: chỉ Quản trị xem lô của người khác
        raise NotFound("Không tìm thấy lô điều tra.")
    return b


def get_batch(db: Session, user: Principal, batch_id: str) -> dict:
    b = _get_visible(db, user, batch_id)
    return batch_dict(b, _items(db, b.id))


def list_batches(db: Session, user: Principal, limit: int = 50) -> list[dict]:
    stmt = select(AgentBatch).order_by(AgentBatch.created_at.desc()).limit(max(1, min(limit, 200)))
    if not sees_all(user.role):                         # K22: chỉ Quản trị thấy mọi lô
        stmt = stmt.where(AgentBatch.user_id == user.id)
    return [batch_dict(b) for b in db.scalars(stmt)]


def cancel_batch(db: Session, user: Principal, batch_id: str) -> dict:
    b = _get_visible(db, user, batch_id)
    if b.user_id != user.id:                          # K15: huỷ lô người khác chỉ Kế toán trưởng (admin không)
        runs.require_finance(db, user, "huỷ lô điều tra", "agent_batch", b.id)
    before = b.status
    n = db.execute(update(AgentBatch).where(AgentBatch.id == b.id, AgentBatch.status.in_(ACTIVE))
                   .values(status="cancelled", finished_at=utcnow(), user_token=None,
                           stop_reason="Người dùng huỷ lô.")).rowcount
    if not n:
        db.rollback()
        raise Conflict("Lô đã kết thúc, không huỷ được.")
    db.execute(update(AgentBatchItem).where(AgentBatchItem.batch_id == b.id, AgentBatchItem.status == "queued")
               .values(status="cancelled", error="Lô bị huỷ trước khi tới lượt hồ sơ này.", finished_at=utcnow()))
    db.refresh(b)
    _recount(db, b)
    _audit(db, b, user.id, "agent_batch_cancel", before={"status": before},
           after={"status": "cancelled", "done": b.done_count, "skipped": b.skipped_count})
    db.commit()
    return batch_dict(b, _items(db, b.id))


# ---------- worker
class _Budget:
    """Đếm lượt gọi mô hình (mỗi `chat` = một lượt generate qua llm-gateway) của MỘT hồ sơ trong lô; chặn khi chạm trần."""

    def __init__(self, left: int, max_calls: int):
        self.left, self.max_calls, self.used = left, max_calls, 0
        self.exhausted = False
        self.fatal: str | None = None
        self.fatal_code = "het_han_muc_ngay"                 # het_han_muc_ai khi hết hạn mức AI THÁNG (03/12)

    def wrap(self, inner):
        return _Counted(inner, self)


class _Counted:
    def __init__(self, inner, budget: _Budget):
        self.inner, self.b = inner, budget

    def chat(self, messages, tools, *, temperature: float = 0.0):
        if self.b.used >= self.b.left:
            self.b.exhausted = True
            raise BudgetExceeded(f"Lô điều tra hàng loạt đã hết trần lượt gọi mô hình ({self.b.max_calls} lượt).")
        self.b.used += 1
        try:
            return self.inner.chat(messages, tools, temperature=temperature)
        except (ProviderDailyQuota, DailyCapExceeded, AiQuotaExceeded) as exc:
            self.b.fatal = str(exc) or "Hết hạn mức lượt gọi mô hình trong ngày."
            if isinstance(exc, AiQuotaExceeded):
                self.b.fatal_code = "het_han_muc_ai"
            raise


def default_worker_id() -> str:
    return settings.agent_batch_worker_id or socket.gethostname()


def release_own(sf, worker_id: str) -> int:
    """Khi replica khởi động: lô còn đứng tên CHÍNH replica này (lần chạy trước chết giữa chừng) ⇒ nhả khoá ngay để
    nhận lại (không chờ hết hạn thuê). Mục `running` dở sẽ bị đánh `failed` khi nhận lại."""
    with sf() as db:
        n = db.execute(update(AgentBatch).where(AgentBatch.worker == worker_id, AgentBatch.status.in_(ACTIVE))
                       .values(worker=None, lease_until=None)).rowcount
        db.commit()
        return n


def _claim_batch(db: Session, worker_id: str) -> AgentBatch | None:
    now = utcnow()
    free = (AgentBatch.worker.is_(None)) | (AgentBatch.lease_until.is_(None)) | (AgentBatch.lease_until < now)
    stmt = (select(AgentBatch.id).where(AgentBatch.status.in_(ACTIVE), free)
            .order_by(AgentBatch.created_at).limit(5))
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    for bid in list(db.scalars(stmt)):
        n = db.execute(update(AgentBatch).where(AgentBatch.id == bid, AgentBatch.status.in_(ACTIVE), free)
                       .values(worker=worker_id, lease_until=now + timedelta(seconds=settings.agent_batch_lease_s))
                       ).rowcount
        if n:
            db.commit()
            return db.get(AgentBatch, bid)
    db.rollback()
    return None


def _renew(db: Session, b: AgentBatch, worker_id: str) -> bool:
    n = db.execute(update(AgentBatch).where(AgentBatch.id == b.id, AgentBatch.worker == worker_id)
                   .values(lease_until=utcnow() + timedelta(seconds=settings.agent_batch_lease_s))).rowcount
    db.commit()
    return bool(n)


def _recover_interrupted(db: Session, b: AgentBatch) -> None:
    for it in db.scalars(select(AgentBatchItem).where(AgentBatchItem.batch_id == b.id,
                                                       AgentBatchItem.status == "running")):
        run = db.scalar(select(AgentRun).where(AgentRun.case_id == it.case_id, AgentRun.user_id == b.user_id,
                                               AgentRun.started_at >= (it.started_at or b.created_at))
                        .order_by(AgentRun.started_at).limit(1))
        if run is not None:
            it.run_id = run.id
            if run.status == "running":
                run.status, run.finished_at = "failed", utcnow()
        it.status, it.error, it.finished_at = "failed", MSG_INTERRUPTED, utcnow()
    _recount(db, b)
    db.commit()


def _finish(db: Session, b: AgentBatch, status: str, reason: str | None = None, skip_msg: str | None = None) -> None:
    """Kết thúc lô (chỉ khi còn ACTIVE — không đè trạng thái huỷ). Mục queued ⇒ skipped với lý do rõ. Xoá JWT đã lưu."""
    now = utcnow()
    n = db.execute(update(AgentBatch).where(AgentBatch.id == b.id, AgentBatch.status.in_(ACTIVE))
                   .values(status=status, finished_at=now, user_token=None, stop_reason=reason, worker=None,
                           lease_until=None)).rowcount
    if not n:
        db.rollback()
        return
    if skip_msg:
        db.execute(update(AgentBatchItem).where(AgentBatchItem.batch_id == b.id, AgentBatchItem.status == "queued")
                   .values(status="skipped", error=skip_msg, finished_at=now))
    db.refresh(b)
    _recount(db, b)
    _audit(db, b, b.user_id, "agent_batch_finish", after={
        "status": status, "stop_reason": reason, "done": b.done_count, "failed": b.failed_count,
        "skipped": b.skipped_count, "calls_used": b.calls_used})
    db.commit()


def _run_item(sf, b: AgentBatch, it: AgentBatchItem, token: str) -> tuple[dict | None, _Budget | None, str | None]:
    """Chạy MỘT hồ sơ bằng runs.investigate (phiên DB riêng như một request). Trả (kết quả, ngân sách, lỗi)."""
    budget = None
    if b.mode == "llm":
        budget = _Budget(max(0, (b.max_calls or 0) - (b.calls_used or 0)), b.max_calls or 0)
    t1, t2 = user_token_var.set(token), request_id_var.set(uuid.uuid4().hex)
    try:
        user = api.auth.verifier.principal(token)
        with sf() as adb:
            out = runs.investigate(adb, user, it.case_id, None, b.mode,
                                   llm=llm_factory() if (llm_factory and b.mode == "llm") else None,
                                   wrap_llm=budget.wrap if budget else None)
        return out, budget, None
    except Unauthorized:
        return None, budget, "token"
    except NotFound:
        return None, budget, "Hồ sơ không còn trong phạm vi của bạn (đã đổi người phụ trách?)."
    except runs.AiQuotaBlocked as exc:                   # hết hạn mức AI tháng ⇒ dừng cả lô (không chạy tiếp từng mục)
        if budget is not None:
            budget.fatal, budget.fatal_code = exc.detail, "het_han_muc_ai"
        return None, budget, exc.detail
    except ServiceError as exc:
        return None, budget, f"Lỗi khi điều tra: {exc.detail}"
    except Exception as exc:  # noqa: BLE001 — một hồ sơ hỏng không làm vỡ cả lô
        logger.exception("lô %s: mục %s hỏng", b.id, it.id)
        return None, budget, f"Lỗi khi điều tra: {type(exc).__name__}"
    finally:
        request_id_var.reset(t2)
        user_token_var.reset(t1)


def process_once(sf, worker_id: str | None = None, max_items: int | None = None) -> bool:
    """Một lượt worker: nhận một lô rảnh, chạy tuần tự các mục queued (tối đa `max_items`), nhả khoá. True nếu có việc."""
    worker_id = worker_id or default_worker_id()
    with sf() as db:
        b = _claim_batch(db, worker_id)
        if b is None:
            return False
        _recover_interrupted(db, b)
        if b.status == "queued":
            db.execute(update(AgentBatch).where(AgentBatch.id == b.id, AgentBatch.status == "queued")
                       .values(status="running", started_at=utcnow()))
            db.commit()
            db.refresh(b)
        ran = 0
        while max_items is None or ran < max_items:
            db.refresh(b)
            if b.status not in ACTIVE:
                break                                              # bị huỷ ⇒ dừng (cancel đã xử lý mục queued)
            it = db.scalar(select(AgentBatchItem).where(AgentBatchItem.batch_id == b.id,
                                                        AgentBatchItem.status == "queued")
                           .order_by(AgentBatchItem.ord).limit(1))
            if it is None:
                _finish(db, b, "done")
                return True
            token = b.user_token or ""
            try:
                exp = _token_exp(token)
                expired = (exp - utcnow()).total_seconds() < settings.agent_batch_token_margin_s
            except Unauthorized:
                expired = True
            if expired:
                _finish(db, b, "failed", "phien_het_han", MSG_TOKEN)
                return True
            if b.mode == "llm" and (b.calls_used or 0) >= (b.max_calls or 0):
                _finish(db, b, "done", "het_tran_luot",
                        f"Bỏ qua: lô đã dùng hết trần {b.max_calls} lượt gọi mô hình trước khi tới hồ sơ này.")
                return True
            if not _renew(db, b, worker_id):
                return True                                        # mất khoá (replica khác nhận) ⇒ thôi
            claimed = db.execute(update(AgentBatchItem).where(AgentBatchItem.id == it.id,
                                                              AgentBatchItem.status == "queued")
                                 .values(status="running", started_at=utcnow())).rowcount
            db.commit()
            if not claimed:
                continue
            out, budget, err = _run_item(sf, b, it, token)
            db.refresh(it)
            if out is not None:
                it.run_id = out["run_id"]
                it.status = "done" if out["status"] == "done" else "failed"
                it.summary = _summary(out.get("result"))
                if it.status == "failed":
                    it.error = (budget and budget.exhausted and "Chạm trần lượt gọi mô hình của lô giữa lượt chạy.") \
                        or (budget and budget.fatal) or "Lượt chạy agent lỗi — mở lượt chạy để xem vết tool."
            else:
                it.status = "failed"
                it.error = MSG_TOKEN if err == "token" else err
            it.finished_at = utcnow()
            db.refresh(b)
            if budget is not None:
                b.calls_used = (b.calls_used or 0) + budget.used
            _recount(db, b)
            db.commit()
            ran += 1
            if err == "token":
                _finish(db, b, "failed", "phien_het_han", MSG_TOKEN)
                return True
            if budget is not None and budget.fatal:
                _finish(db, b, "failed", budget.fatal_code, f"Bỏ qua: {budget.fatal}")
                return True
            if budget is not None and (budget.exhausted or b.calls_used >= (b.max_calls or 0)):
                _finish(db, b, "done", "het_tran_luot",
                        f"Bỏ qua: lô đã dùng hết trần {b.max_calls} lượt gọi mô hình trước khi tới hồ sơ này.")
                return True
        # còn mục nhưng dừng theo max_items / bị huỷ ⇒ nhả khoá cho lượt sau
        db.execute(update(AgentBatch).where(AgentBatch.id == b.id, AgentBatch.worker == worker_id)
                   .values(worker=None, lease_until=None))
        db.commit()
        return True


class BatchWorker(threading.Thread):
    """Luồng nền của agent-service: lấy lô rảnh và chạy. Bắt đầu bằng việc nhả lô còn đứng tên chính replica này."""

    def __init__(self, session_factory, worker_id: str | None = None, interval: float | None = None):
        super().__init__(name="agent-batches", daemon=True)
        self.sf = session_factory
        self.worker_id = worker_id or default_worker_id()
        self.interval = settings.agent_batch_poll_s if interval is None else interval
        self._stop_ev = threading.Event()

    def run(self) -> None:
        try:
            release_own(self.sf, self.worker_id)
        except Exception as exc:  # noqa: BLE001 — DB chưa sẵn sàng: vòng lặp thử lại
            logger.warning("agent-batches: nhả lô cũ lỗi: %s", exc)
        while not self._stop_ev.is_set():
            busy = False
            try:
                busy = process_once(self.sf, self.worker_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("agent-batches: worker lỗi: %s", exc)
            if not busy:
                self._stop_ev.wait(self.interval)

    def stop(self) -> None:
        self._stop_ev.set()
