"""RULE ENGINE — MỘT bản duy nhất, hàm THUẦN (không I/O). Hợp đồng §2.

Services dựng `Snapshot` từ DB rồi truyền vào; agent gọi qua tool `check_rules`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

PASS = "PASS"
BLOCK = "BLOCK"
REQUIRE_APPROVAL = "REQUIRE_APPROVAL"

ACTIONS = ("collect_remaining", "wait_verification", "stop_reminder", "request_evidence", "escalate_approval")
# Loại đề xuất mang số tiền (chỉ loại thu tiền); loại khác lưu amount = None
AMOUNT_ACTIONS = ("collect_remaining",)

# Ý định của khách rút từ phản hồi tự do (D14, UC08). LỜI KHÁCH, không phải dữ kiện: dữ liệu đã xác minh luôn đứng trên,
# và ý định chỉ đẩy kết luận về hướng thận trọng (không bao giờ dẫn tới thu tiền / đổi tiền).
INTENTS = ("claims_paid", "disputes_service", "disputes_amount", "requests_extension", "requests_installment",
           "promises_to_pay")
DISPUTE_INTENTS = frozenset({"disputes_service", "disputes_amount"})
# D13 + Đợt 5: agent chỉ được đề xuất KHÁC khuyến nghị theo hướng THẬN TRỌNG (không bao giờ sang thu tiền / dừng nhắc),
# và chỉ khi có căn cứ văn bản của hồ sơ mâu thuẫn với dữ liệu (kiểm ở tool create_case_proposal).
DEVIATION_OK = ("request_evidence", "escalate_approval")
TERMS_INTENTS = frozenset({"requests_extension", "requests_installment"})


@dataclass(frozen=True)
class PaymentRow:
    amount: int
    status: str
    verified_at: datetime | None = None


@dataclass(frozen=True)
class AgreementRow:
    type: str
    status: str
    new_due_date: date | None = None


@dataclass(frozen=True)
class Snapshot:
    invoice_amount: int
    due_date: date
    payments: list[PaymentRow]
    adjustments_approved_total: int
    agreements: list[AgreementRow]
    open_disputes: int
    open_payment_requests: int  # ISSUED/PENDING
    customer_claims_paid: bool
    as_of: date
    customer_intents: frozenset[str] = frozenset()   # ý định ở phản hồi gần nhất (D14)


@dataclass(frozen=True)
class Evaluation:
    balance: int
    paid_verified: int
    pending_amount: int
    effective_due_date: date
    overdue_days: int
    flags: list[str]
    recommended: str
    recommended_amount: int | None
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RuleResult:
    status: str
    reasons: list[str]

    def as_dict(self) -> dict:
        return {"status": self.status, "reasons": list(self.reasons)}


def fmt_money(n: int) -> str:
    return f"{n:,}".replace(",", ".") + "đ"


def evaluate(s: Snapshot) -> Evaluation:
    paid_verified = sum(p.amount for p in s.payments if p.status == "SUCCESS" and p.verified_at is not None)
    pending_amount = sum(p.amount for p in s.payments if p.status == "PENDING")
    balance = max(0, s.invoice_amount - paid_verified - s.adjustments_approved_total)

    ext_dates = [a.new_due_date for a in s.agreements
                 if a.type == "extension" and a.status == "approved" and a.new_due_date is not None]
    effective_due = max(ext_dates) if ext_dates else s.due_date
    overdue_days = max(0, (s.as_of - effective_due).days)

    flags: list[str] = []
    if balance == 0:
        flags.append("PAID_IN_FULL")
    if 0 < paid_verified < s.invoice_amount:
        flags.append("PARTIAL_PAID")
    if pending_amount > 0:
        flags.append("PENDING_PAYMENT")
    if ext_dates and s.as_of <= effective_due:
        flags.append("ACTIVE_EXTENSION")
    if s.open_disputes > 0:
        flags.append("OPEN_DISPUTE")
    if s.open_payment_requests > 0:
        flags.append("OPEN_PAYMENT_REQUEST")
    if any(a.type == "installment" and a.status == "requested" for a in s.agreements):
        flags.append("INSTALLMENT_REQUESTED")
    if s.customer_claims_paid or "claims_paid" in s.customer_intents:
        flags.append("CUSTOMER_CLAIMS_PAID")
    if s.customer_intents & DISPUTE_INTENTS:
        flags.append("CUSTOMER_DISPUTES")
    if s.customer_intents & TERMS_INTENTS:
        flags.append("CUSTOMER_REQUESTS_TERMS")
    if overdue_days > 0:
        flags.append("OVERDUE")

    f = set(flags)
    amount: int | None = None
    if "PAID_IN_FULL" in f:
        rec, why = "stop_reminder", f"Đã thu đủ: số dư {fmt_money(0)} (đã xác minh {fmt_money(paid_verified)})."
    elif "OPEN_DISPUTE" in f:
        rec, why = "request_evidence", f"Có {s.open_disputes} tranh chấp đang mở; cần chứng từ trước khi thu."
    elif "PENDING_PAYMENT" in f or "OPEN_PAYMENT_REQUEST" in f:
        rec = "wait_verification"
        why = (f"Có khoản chờ xác minh {fmt_money(pending_amount)}" if pending_amount else
               f"Đã có {s.open_payment_requests} yêu cầu thanh toán đang mở") + "; chờ xác minh, chưa tính là đã thu."
    elif "CUSTOMER_CLAIMS_PAID" in f:
        rec, why = "request_evidence", "Khách khai đã trả nhưng chưa có giao dịch SUCCESS đã xác minh; cần chứng từ."
    elif "CUSTOMER_DISPUTES" in f:
        rec, why = "request_evidence", ("Khách phản đối (dịch vụ hoặc số tiền) trong phản hồi nhưng chưa có tranh chấp "
                                        "được ghi nhận; cần rà soát, chứng từ trước khi thu.")
    elif "INSTALLMENT_REQUESTED" in f:
        rec, why = "escalate_approval", "Khách xin chia đợt (chưa duyệt); cần quản lý duyệt."
    elif "ACTIVE_EXTENSION" in f:
        rec, why = "stop_reminder", f"Đang trong thời hạn gia hạn đã duyệt đến {effective_due.strftime('%d/%m/%Y')}."
    elif "CUSTOMER_REQUESTS_TERMS" in f:
        rec, why = "escalate_approval", ("Khách đề nghị gia hạn/chia đợt trong phản hồi, chưa có thỏa thuận được duyệt; "
                                         "cần người có thẩm quyền quyết định.")
    elif "OVERDUE" in f and balance > 0:
        rec, amount = "collect_remaining", balance
        why = f"Quá hạn {overdue_days} ngày, còn nợ {fmt_money(balance)}."
    else:
        rec, why = "stop_reminder", f"Chưa đến hạn (hạn {effective_due.strftime('%d/%m/%Y')}); chưa cần nhắc."
    return Evaluation(balance, paid_verified, pending_amount, effective_due, overdue_days, flags, rec, amount, [why])


def check_action(s: Snapshot, action: str, amount: int | None = None) -> RuleResult:
    ev = evaluate(s)
    f = set(ev.flags)
    if action == "collect_remaining":
        blocks: list[str] = []
        if "PAID_IN_FULL" in f:
            blocks.append("Đã thu đủ, không còn số dư để thu.")
        if "OPEN_DISPUTE" in f:
            blocks.append(f"Có {s.open_disputes} tranh chấp đang mở.")
        if "PENDING_PAYMENT" in f:
            blocks.append(f"Có khoản chờ xác minh {fmt_money(ev.pending_amount)}.")
        if "OPEN_PAYMENT_REQUEST" in f:
            blocks.append(f"Đã có {s.open_payment_requests} yêu cầu thanh toán đang mở.")
        if "ACTIVE_EXTENSION" in f:
            blocks.append(f"Đang trong gia hạn đã duyệt đến {ev.effective_due_date.strftime('%d/%m/%Y')}.")
        if "INSTALLMENT_REQUESTED" in f:
            blocks.append("Có yêu cầu chia đợt chưa xử lý.")
        if "CUSTOMER_DISPUTES" in f:
            blocks.append("Khách đang phản đối dịch vụ/số tiền, chưa rà soát.")
        if "CUSTOMER_REQUESTS_TERMS" in f and "ACTIVE_EXTENSION" not in f:
            blocks.append("Khách đề nghị gia hạn/chia đợt chưa được xử lý.")
        if amount is None:
            blocks.append(f"Thiếu số tiền cần thu (số dư hiện tại {fmt_money(ev.balance)}).")
        elif amount != ev.balance:
            blocks.append(f"Số tiền {fmt_money(amount)} khác số dư {fmt_money(ev.balance)}.")
        if blocks:
            return RuleResult(BLOCK, blocks)
        return RuleResult(PASS, [f"Thu số dư {fmt_money(ev.balance)}, quá hạn {ev.overdue_days} ngày."])
    if action == "wait_verification":
        if f & {"PENDING_PAYMENT", "OPEN_PAYMENT_REQUEST", "CUSTOMER_CLAIMS_PAID"}:
            return RuleResult(PASS, ["Có giao dịch/yêu cầu/lời khai cần chờ xác minh."])
        return RuleResult(BLOCK, ["Không có giao dịch chờ xác minh, yêu cầu thanh toán mở hay lời khai đã trả."])
    if action == "stop_reminder":
        if f & {"PAID_IN_FULL", "ACTIVE_EXTENSION"} or "OVERDUE" not in f:
            return RuleResult(PASS, ["Có thể dừng nhắc nợ: đã thu đủ, đang gia hạn hoặc chưa quá hạn."])
        return RuleResult(BLOCK, [f"Còn nợ {fmt_money(ev.balance)}, quá hạn {ev.overdue_days} ngày, không có gia hạn; không được dừng nhắc."])
    if action == "request_evidence":
        return RuleResult(PASS, ["Yêu cầu bổ sung chứng từ luôn được phép."])
    if action == "escalate_approval":
        return RuleResult(REQUIRE_APPROVAL, ["Cần Kế toán trưởng duyệt (chia đợt/ngoại lệ)."])
    return RuleResult(BLOCK, [f"Hành động không hợp lệ: {action}."])


# Vai trò được DUYỆT nghiệp vụ tài chính (K15 — tách biệt nhiệm vụ). `admin` = quản trị HỆ THỐNG, không có quyền tài chính.
APPROVER_ROLES = ("finance_staff", "manager")
ESCALATION_ROLES = ("manager",)          # duyệt chuyển cấp (chia đợt/ngoại lệ): Kế toán trưởng / Giám đốc


def check_approval(s: Snapshot, action: str, amount: int | None, approver_role: str, approver_limit: int) -> RuleResult:
    """Chạy lại check_action trên snapshot MỚI rồi áp vai trò + hạn mức người duyệt.
    KHÔNG có ngoại lệ vai trò nào vượt hạn mức: số tiền > hạn mức ⇒ BLOCK với MỌI vai trò (K15)."""
    if approver_role not in APPROVER_ROLES:
        return RuleResult(BLOCK, [f"Vai trò {approver_role or '(trống)'} không có quyền duyệt nghiệp vụ tài chính "
                                  "(quản trị hệ thống không duyệt/phát hành)."])
    r = check_action(s, action, amount)
    if r.status == BLOCK:
        return r
    limit = int(approver_limit or 0)
    if amount is not None and amount > limit and action in ("collect_remaining", "escalate_approval"):
        return RuleResult(BLOCK, [f"Vượt hạn mức duyệt: {fmt_money(amount)} > {fmt_money(limit)}."])
    if action == "escalate_approval":
        if approver_role not in ESCALATION_ROLES:
            return RuleResult(BLOCK, ["Chỉ Kế toán trưởng được duyệt đề xuất chuyển cấp."])
        return RuleResult(PASS, ["Kế toán trưởng duyệt đề xuất chuyển cấp."])
    return r
