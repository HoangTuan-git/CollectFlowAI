"""Gửi thư cho khách qua email (chủ dự án 03/12/2026): nhân viên ĐỌC, sửa nếu cần, DUYỆT ⇒ hệ thống gửi.

Luật:
- Chỉ NGƯỜI (JWT người dùng, phạm vi hồ sơ B8) mới duyệt-gửi được. Agent KHÔNG có tool gửi thư (agent chỉ soạn nháp).
- Người nhận = liên hệ ĐÃ LƯU của khách (customer-service `contact_ref`) — không nhận địa chỉ do người dùng gõ (chống gửi nhầm
  / bị lợi dụng gửi thư mạo danh tới người ngoài). Giống OTP của cổng khách (payment-service).
- Thư do hệ thống gửi nên luôn CC công khai NHÂN VIÊN DUYỆT (email tài khoản, bản sao users của case) và Reply-To về nhân
  viên; tên hiển thị người gửi = "Tên nhân viên - GlauxFlow" (chủ dự án 03/12). Email nhân viên là địa chỉ giả (.local…) ⇒ bỏ CC.
- `MAIL_DEMO_REDIRECT=nguoi_duyet` (chế độ thử): thư KHÔNG tới khách mà tới email người duyệt, tiêu đề ghi người nhận gốc.
  Quyết định chốt lúc duyệt (`delivered_to`) để audit đúng điều đã xảy ra.
- Hỏi customer-service TRƯỚC giao dịch ghi; giao dịch chỉ ghi thư (QUEUED) + audit (outbox) rồi commit. Gửi SMTP ở luồng nền
  `LetterSender` — không bao giờ trong giao dịch ghi, không trong request.
- `idempotency_key` duy nhất ⇒ bấm hai lần / mạng gửi lại = cùng MỘT thư. Luồng nền "giành" thư bằng UPDATE có điều kiện
  (QUEUED → SENDING) ⇒ hai luồng không gửi trùng; gửi lỗi ⇒ thử lại có giãn cách, quá MAX_ATTEMPTS ⇒ FAILED.
- Thư KHÔNG đổi tiền / số dư / trạng thái hồ sơ (B1/B2).
"""
from __future__ import annotations

import hashlib
import logging
import re
import smtplib
import threading
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from typing import Callable

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, Invalid, ServiceError, Unavailable
from case_service import audit, letter_html, remote
from case_service.access import get_case_for, get_case_for_write
from case_service.config import settings
from case_service.models import OutgoingLetter, User, utcnow

logger = logging.getLogger(__name__)

DEFAULT_FROM = "GlauxFlow - Bộ phận Công nợ <congno@glauxflow.local>"
FAKE_DOMAINS = (".local", ".invalid", ".test", ".example", ".localhost", "example.com", "example.org", "example.net")
MAX_ATTEMPTS = 5
RETRY_BASE_S = 30           # thử lại sau 30 s, 60 s, 90 s…
STALE_SENDING_S = 600       # thư kẹt SENDING (tiến trình chết giữa chừng) quá 10 phút ⇒ cho gửi lại
SUBJECT_MAX, BODY_MAX = 200, 10_000


def mask(addr: str | None) -> str | None:
    """lienhe03@example.invalid ⇒ li***@example.invalid (audit, không ghi nguyên địa chỉ)."""
    if not addr or "@" not in addr:
        return None
    local, dom = addr.split("@", 1)
    return f"{local[:2]}***@{dom}"


def real_email(addr: str | None) -> bool:
    """Địa chỉ có thể nhận thư thật (không phải miền dành riêng cho thử nghiệm như .local, .invalid, example.com)."""
    if not addr or "@" not in addr or " " in addr:
        return False
    dom = addr.rsplit("@", 1)[1].lower()
    return not any(dom == d.lstrip(".") or dom.endswith(d if d.startswith(".") else "." + d) for d in FAKE_DOMAINS)


def staff_email(user) -> str | None:
    """Email nhận CC/Reply-To của nhân viên: email tài khoản nếu thật; email giả ⇒ MAIL_DEMO_STAFF_EMAIL (demo) nếu có."""
    if real_email(user.email):
        return user.email.strip()
    fb = (settings.mail_demo_staff_email or "").strip()
    return fb if real_email(fb) else None


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def email_in(contact_ref: str | None) -> str | None:
    """`contact_ref` là ô liên hệ tự do: chỉ email (dữ liệu demo CF-) hoặc "email · số điện thoại" (bộ giả lập HS-) ⇒ lấy email ĐẦU."""
    m = _EMAIL.search(contact_ref or "")
    return m.group(0) if m else None


def _recipient(case) -> str | None:
    r = remote.customer().lookup(contract_ids=[case.contract_id] if case.contract_id else [],
                                 customer_ids=[case.customer_id] if case.customer_id else [])
    cus = next(iter(r.get("customers") or []), None)
    return email_in((cus or {}).get("contact_ref"))


def _to_dict(x: OutgoingLetter) -> dict:
    return {"id": x.id, "case_id": x.case_id, "to": x.to_addr, "cc": x.cc_addr, "delivered_to": x.delivered_to,
            "subject": x.subject, "body": x.body, "status": x.status,
            "approved_by": x.approved_by, "approved_at": x.approved_at, "attempts": x.attempts, "last_error": x.last_error,
            "sent_at": x.sent_at, "agent_run_id": x.agent_run_id, "idempotency_key": x.idempotency_key}


def approve_and_send(db: Session, user: User, ref: str, subject: str, body: str, idempotency_key: str,
                     agent_run_id: str | None = None) -> dict:
    c = get_case_for_write(db, user, ref, "gửi thư cho khách")   # K15: gửi thư cho khách là nghiệp vụ ⇒ admin (quản trị hệ thống) 403
    key = (idempotency_key or "").strip()
    if not 8 <= len(key) <= 64:
        raise Invalid("Thiếu khoá chống gửi trùng (idempotency_key).")
    old = db.scalar(select(OutgoingLetter).where(OutgoingLetter.idempotency_key == key))
    if old is not None:                         # bấm lại / mạng gửi lại ⇒ trả đúng thư cũ, không gửi lần hai
        if old.case_id != c.id:
            raise Invalid("Khoá chống gửi trùng đã dùng cho hồ sơ khác.")
        return _to_dict(old)
    subject, body = (subject or "").strip(), (body or "").strip()
    if not subject or len(subject) > SUBJECT_MAX:
        raise Invalid(f"Tiêu đề thư phải có từ 1 đến {SUBJECT_MAX} ký tự.")
    if not body or len(body) > BODY_MAX:
        raise Invalid(f"Nội dung thư phải có từ 1 đến {BODY_MAX} ký tự.")
    if "\r" in subject or "\n" in subject:
        raise Invalid("Tiêu đề thư không được xuống dòng.")
    if not settings.smtp_host:
        raise Conflict("Hệ thống chưa cấu hình máy chủ gửi email nên chưa gửi được thư. Liên hệ quản trị.")
    try:
        orig = _recipient(c)                    # HỎI service khác TRƯỚC giao dịch ghi
    except ServiceError as exc:
        raise Unavailable("Chưa lấy được email liên hệ của khách. Vui lòng thử lại sau.") from exc
    demo_to = (settings.mail_demo_customer_email or "").strip()
    to = demo_to if real_email(demo_to) else orig    # demo: hộp thư "khách" chung (chỉ cấu hình trong .env)
    if not to:
        raise Conflict("Hồ sơ khách chưa có email liên hệ đã lưu nên chưa gửi được thư.")
    cc = staff_email(user)
    redirect = settings.mail_demo_redirect.strip().lower() == "nguoi_duyet"
    if redirect and not cc:
        raise Conflict("Đang ở chế độ thử nghiệm: thư được chuyển về email của người duyệt, nhưng tài khoản của bạn chưa có "
                       "email thật để nhận. Liên hệ quản trị.")
    x = OutgoingLetter(case_id=c.id, idempotency_key=key, agent_run_id=(agent_run_id or None), to_addr=to,
                       cc_addr=cc, from_name=SENDER_NAME,
                       delivered_to=cc if redirect else to,
                       subject=subject, body=body, body_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
                       status="QUEUED", approved_by=user.id, approved_at=utcnow(), attempts=0)
    db.add(x)
    try:
        db.flush()
    except IntegrityError:                      # hai yêu cầu cùng khoá chạy song song
        db.rollback()
        old = db.scalar(select(OutgoingLetter).where(OutgoingLetter.idempotency_key == key))
        if old is None or old.case_id != c.id:
            raise
        return _to_dict(old)
    audit.log(db, user, "letter_approved", "debt_case", c.id,
              after={"letter_id": x.id, "to": mask(to), "khach_goc": mask(orig) if to != orig else None,
                     "cc": mask(cc), "che_do_thu": redirect, "subject": subject,
                     "body_sha256": x.body_sha256, "agent_run_id": x.agent_run_id})
    db.commit()
    return _to_dict(x)


def list_letters(db: Session, user: User, ref: str) -> list[dict]:
    c = get_case_for(db, user, ref)
    rows = db.scalars(select(OutgoingLetter).where(OutgoingLetter.case_id == c.id).order_by(OutgoingLetter.approved_at.desc()))
    return [_to_dict(x) for x in rows]


# ---------------- gửi ở luồng nền ----------------
# Tên hiển thị người gửi: cố định theo bộ phận, khớp chữ ký thư; KHÔNG ghép tên tài khoản nhân viên (tên kiểu
# "… (demo)" + tên người gửi đổi theo từng thư làm bộ lọc spam khó tin). Nhân viên vẫn hiện ở CC + Reply-To.
SENDER_NAME = "Bộ phận Công nợ GlauxFlow"


def smtp_send(x: OutgoingLetter) -> str:
    msg = EmailMessage()
    dname, faddr = parseaddr(settings.mail_from or DEFAULT_FROM)
    msg["From"] = formataddr((x.from_name or dname, faddr))
    if x.delivered_to and x.delivered_to != x.to_addr:      # chế độ thử: chỉ tới người duyệt, ghi rõ người nhận gốc
        msg["To"] = x.delivered_to
        msg["Subject"] = f"[Thử nghiệm - thư gửi {x.to_addr}] {x.subject}"
        msg["X-GlauxFlow-Original-To"] = x.to_addr
    else:
        msg["To"] = x.to_addr
        msg["Subject"] = x.subject
        if x.cc_addr:
            msg["Cc"] = x.cc_addr
    if x.cc_addr:
        msg["Reply-To"] = x.cc_addr
    # Message-ID cùng miền với địa chỉ gửi (gmail.com…): miền lạ (glauxflow.local) là một dấu hiệu bị chấm spam
    mid = make_msgid(idstring=x.id.replace("-", ""), domain=(faddr.rsplit("@", 1)[-1] if "@" in faddr else settings.mail_domain))
    msg["Message-ID"] = mid
    msg["Date"] = formatdate(localtime=True)
    msg["X-GlauxFlow-Letter"] = x.id
    msg.set_content(x.body)                                  # bản chữ thường = bản đã duyệt (băm ở body_sha256)
    msg.add_alternative(letter_html.render(msg["Subject"], x.body, bool(x.cc_addr)), subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
        if settings.smtp_starttls:
            s.starttls()
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)
    return mid


def _claim(db: Session, x: OutgoingLetter, now) -> bool:
    r = db.execute(update(OutgoingLetter)
                   .where(OutgoingLetter.id == x.id, OutgoingLetter.status == x.status,
                          OutgoingLetter.attempts == x.attempts)
                   .values(status="SENDING", claimed_at=now))
    db.commit()
    return r.rowcount == 1


def send_due(db: Session, sender: Callable[[OutgoingLetter], str] = smtp_send, limit: int = 20) -> dict:
    """Một lượt: gửi các thư đến hạn. Trả {sent, failed, retry}."""
    now = utcnow()
    due = list(db.scalars(
        select(OutgoingLetter)
        .where(or_(
            (OutgoingLetter.status == "QUEUED")
            & (or_(OutgoingLetter.next_attempt_at.is_(None), OutgoingLetter.next_attempt_at <= now)),
            (OutgoingLetter.status == "SENDING") & (OutgoingLetter.claimed_at <= now - timedelta(seconds=STALE_SENDING_S)),
        ))
        .order_by(OutgoingLetter.approved_at).limit(limit)))
    out = {"sent": 0, "failed": 0, "retry": 0}
    for x in due:
        if not _claim(db, x, now):
            continue                            # luồng khác đã giành
        db.refresh(x)
        try:
            mid = sender(x)
        except Exception as exc:  # noqa: BLE001 — SMTP lỗi ⇒ thử lại có giãn cách
            x.attempts = (x.attempts or 0) + 1
            x.last_error = f"{type(exc).__name__}: {exc}"[:500]
            if x.attempts >= MAX_ATTEMPTS:
                x.status = "FAILED"
                audit.log(db, None, "letter_failed", "debt_case", x.case_id,
                          after={"letter_id": x.id, "attempts": x.attempts, "error": x.last_error})
                out["failed"] += 1
            else:
                x.status = "QUEUED"
                x.next_attempt_at = utcnow() + timedelta(seconds=RETRY_BASE_S * x.attempts)
                out["retry"] += 1
            db.commit()
            logger.warning("case: gửi thư %s lỗi (lần %s): %s", x.id, x.attempts, exc)
            continue
        x.status, x.sent_at, x.message_id, x.attempts, x.last_error = "SENT", utcnow(), mid, (x.attempts or 0) + 1, None
        audit.log(db, None, "letter_sent", "debt_case", x.case_id,
                  after={"letter_id": x.id, "to": mask(x.to_addr), "cc": mask(x.cc_addr), "delivered_to": mask(x.delivered_to),
                         "message_id": mid})
        db.commit()
        out["sent"] += 1
    return out


class LetterSender(threading.Thread):
    def __init__(self, session_factory, interval: float | None = None):
        super().__init__(name="case-letter-sender", daemon=True)
        self.sf, self.interval = session_factory, interval or settings.mail_sender_interval_s
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                with self.sf() as db:
                    send_due(db)
            except Exception as exc:  # noqa: BLE001
                logger.warning("case: luồng gửi thư lỗi: %s", exc)
            self._stop.wait(self.interval)

    def stop(self) -> None:
        self._stop.set()
