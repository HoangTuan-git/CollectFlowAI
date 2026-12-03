"""Rule Engine thuần: bảng TC-01…TC-08 (+ biến thể hết gia hạn) và check_action/check_approval."""
from datetime import date, datetime

from ledger_service.engine import (AgreementRow, PaymentRow, Snapshot, check_action, check_approval, evaluate)

AS_OF = date(2026, 11, 30)
VERIFIED = datetime(2026, 11, 5, 10, 0)


def snap(amount=1_000_000, due=date(2026, 11, 1), payments=(), adj=0, agreements=(), disputes=0, reqs=0,
         claims=False, as_of=AS_OF):
    return Snapshot(invoice_amount=amount, due_date=due, payments=list(payments), adjustments_approved_total=adj,
                    agreements=list(agreements), open_disputes=disputes, open_payment_requests=reqs,
                    customer_claims_paid=claims, as_of=as_of)


def test_tc01_partial_paid_collect_remaining():
    ev = evaluate(snap(8_500_000, date(2026, 11, 10), [PaymentRow(3_000_000, "SUCCESS", VERIFIED)]))
    assert ev.recommended == "collect_remaining" and ev.recommended_amount == 5_500_000
    assert ev.balance == 5_500_000 and ev.paid_verified == 3_000_000 and ev.overdue_days == 20
    assert "PARTIAL_PAID" in ev.flags and "OVERDUE" in ev.flags


def test_tc02_active_extension_stop_reminder():
    ev = evaluate(snap(2_400_000, date(2026, 11, 15), agreements=[AgreementRow("extension", "approved", date(2026, 12, 15))]))
    assert ev.recommended == "stop_reminder" and "ACTIVE_EXTENSION" in ev.flags
    assert ev.effective_due_date == date(2026, 12, 15) and ev.overdue_days == 0


def test_tc02_variant_extension_expired_collects():
    ev = evaluate(snap(2_400_000, date(2026, 11, 15), agreements=[AgreementRow("extension", "approved", date(2026, 12, 15))],
                       as_of=date(2026, 12, 20)))
    assert ev.recommended == "collect_remaining" and ev.recommended_amount == 2_400_000
    assert "ACTIVE_EXTENSION" not in ev.flags and ev.overdue_days == 5


def test_requested_extension_does_not_count():
    ev = evaluate(snap(agreements=[AgreementRow("extension", "requested", date(2026, 12, 31))]))
    assert "ACTIVE_EXTENSION" not in ev.flags and ev.recommended == "collect_remaining"


def test_tc03_open_dispute_request_evidence():
    assert evaluate(snap(7_200_000, disputes=1)).recommended == "request_evidence"


def test_tc04_paid_in_full_stop_reminder():
    ev = evaluate(snap(1_800_000, payments=[PaymentRow(1_800_000, "SUCCESS", VERIFIED)]))
    assert ev.recommended == "stop_reminder" and "PAID_IN_FULL" in ev.flags and ev.balance == 0


def test_tc05_nothing_collect_full():
    ev = evaluate(snap(4_200_000))
    assert ev.recommended == "collect_remaining" and ev.recommended_amount == 4_200_000


def test_tc06_pending_payment_wait_verification():
    ev = evaluate(snap(3_600_000, payments=[PaymentRow(3_600_000, "PENDING", None)]))
    assert ev.recommended == "wait_verification" and ev.pending_amount == 3_600_000 and ev.balance == 3_600_000


def test_tc06_open_payment_request_wait_verification():
    assert evaluate(snap(reqs=1)).recommended == "wait_verification"


def test_tc07_customer_claims_paid_request_evidence():
    ev = evaluate(snap(6_000_000, claims=True))
    assert ev.recommended == "request_evidence" and ev.balance == 6_000_000  # lời khai KHÔNG làm giảm số dư


def test_tc08_installment_requested_escalate():
    assert evaluate(snap(9_000_000, agreements=[AgreementRow("installment", "requested", None)])).recommended == "escalate_approval"


def test_unverified_or_failed_payments_not_counted():
    ev = evaluate(snap(1_000_000, payments=[PaymentRow(1_000_000, "SUCCESS", None), PaymentRow(500_000, "FAILED", None),
                                            PaymentRow(500_000, "UNKNOWN", None)]))
    assert ev.paid_verified == 0 and ev.balance == 1_000_000


def test_approved_adjustment_reduces_balance_and_balance_never_negative():
    assert evaluate(snap(1_000_000, adj=400_000)).balance == 600_000
    assert evaluate(snap(1_000_000, payments=[PaymentRow(1_200_000, "SUCCESS", VERIFIED)])).balance == 0


def test_not_overdue_stop_reminder():
    assert evaluate(snap(1_000_000, due=date(2026, 12, 5))).recommended == "stop_reminder"


def test_priority_dispute_over_pending():
    assert evaluate(snap(disputes=1, payments=[PaymentRow(1, "PENDING", None)])).recommended == "request_evidence"


def test_check_action_collect_blocks():
    assert check_action(snap(1_000_000), "collect_remaining", 1_000_000).status == "PASS"
    r = check_action(snap(1_000_000), "collect_remaining", 900_000)
    assert r.status == "BLOCK" and "900.000đ" in r.reasons[0] and "1.000.000đ" in r.reasons[0]
    assert check_action(snap(1_000_000, disputes=1), "collect_remaining", 1_000_000).status == "BLOCK"
    assert check_action(snap(1_000_000, reqs=1), "collect_remaining", 1_000_000).status == "BLOCK"
    assert check_action(snap(1_000_000, payments=[PaymentRow(1_000_000, "PENDING", None)]), "collect_remaining", 1_000_000).status == "BLOCK"
    assert check_action(snap(1_000_000, payments=[PaymentRow(1_000_000, "SUCCESS", VERIFIED)]), "collect_remaining", 0).status == "BLOCK"
    assert check_action(snap(1_000_000, agreements=[AgreementRow("installment", "requested", None)]), "collect_remaining", 1_000_000).status == "BLOCK"
    assert check_action(snap(1_000_000, agreements=[AgreementRow("extension", "approved", date(2026, 12, 15))]), "collect_remaining", 1_000_000).status == "BLOCK"
    assert check_action(snap(1_000_000), "collect_remaining", None).status == "BLOCK"


def test_check_action_other_actions():
    assert check_action(snap(), "wait_verification").status == "BLOCK"
    assert check_action(snap(claims=True), "wait_verification").status == "PASS"
    assert check_action(snap(), "stop_reminder").status == "BLOCK"
    assert check_action(snap(due=date(2026, 12, 20)), "stop_reminder").status == "PASS"
    assert check_action(snap(), "request_evidence").status == "PASS"
    assert check_action(snap(), "escalate_approval").status == "REQUIRE_APPROVAL"
    assert check_action(snap(), "xoa_no").status == "BLOCK"


def test_tc10_check_approval_over_limit():
    s = snap(12_000_000)
    r = check_approval(s, "collect_remaining", 12_000_000, "finance_staff", 5_000_000)
    assert r.status == "BLOCK" and "hạn mức" in r.reasons[0]
    assert check_approval(s, "collect_remaining", 12_000_000, "manager", 100_000_000).status == "PASS"
    assert check_approval(snap(4_000_000), "collect_remaining", 4_000_000, "finance_staff", 5_000_000).status == "PASS"


def test_check_approval_rechecks_new_snapshot_and_escalate_manager_only():
    paid = snap(1_000_000, payments=[PaymentRow(1_000_000, "SUCCESS", VERIFIED)])
    assert check_approval(paid, "collect_remaining", 1_000_000, "manager", 100_000_000).status == "BLOCK"
    s = snap(agreements=[AgreementRow("installment", "requested", None)])
    assert check_approval(s, "escalate_approval", None, "finance_staff", 5_000_000).status == "BLOCK"
    assert check_approval(s, "escalate_approval", None, "manager", 100_000_000).status == "PASS"


def test_k15_no_role_exceeds_limit_and_admin_never_approves():
    """K15 tách biệt nhiệm vụ: quản trị hệ thống KHÔNG duyệt gì (kể cả trong hạn mức, kể cả chuyển cấp); Kế toán trưởng
    vượt hạn mức RIÊNG ⇒ BLOCK như mọi người duyệt khác; vai trò lạ/trống ⇒ BLOCK."""
    s = snap(12_000_000)
    for action, amount in (("collect_remaining", 12_000_000), ("request_evidence", None), ("stop_reminder", None)):
        r = check_approval(s, action, amount, "admin", 10**12)
        assert r.status == "BLOCK" and "quản trị hệ thống" in r.reasons[0], (action, r)
    esc = snap(agreements=[AgreementRow("installment", "requested", None)])
    assert check_approval(esc, "escalate_approval", None, "admin", 10**12).status == "BLOCK"
    r = check_approval(s, "collect_remaining", 12_000_000, "manager", 10_000_000)
    assert r.status == "BLOCK" and "hạn mức" in r.reasons[0]
    assert check_approval(s, "collect_remaining", 12_000_000, "manager", 12_000_000).status == "PASS"   # đúng bằng hạn mức
    assert check_approval(s, "collect_remaining", 12_000_000, "manager", 0).status == "BLOCK"
    assert check_approval(s, "collect_remaining", 12_000_000, "", 10**12).status == "BLOCK"
    assert check_approval(s, "collect_remaining", 12_000_000, "service", 10**12).status == "BLOCK"
    # chuyển cấp có số tiền (nếu có) cũng không vượt được hạn mức
    assert check_approval(esc, "escalate_approval", 200_000_000, "manager", 100_000_000).status in ("BLOCK",)
