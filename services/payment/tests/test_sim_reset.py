"""K7 — reset demo (seed_demo = route /internal/admin/reset-demo) xoá yêu cầu thanh toán trên hoá đơn bộ GIẢ LẬP (INV-S####,
theo invoice_no lưu lúc phát hành — giám khảo có thể đã phát hành/trả mock trên hồ sơ HS-) + phát graph.delete từng nút;
yêu cầu demo MOCK-DEMO1009 (mã xác minh cố định) vẫn được dựng lại; yêu cầu khác GIỮ."""
from sqlalchemy import select

from payment_service.models import Outbox, PaymentRequest


def _r(inv_no, ref, status="ISSUED"):
    return PaymentRequest(invoice_id=f"inv-{ref}", case_id=f"case-{ref}", owner_id="u-staff", proposal_id=f"p-{ref}",
                          amount=1_000_000, status=status, provider_ref=ref, issued_by="u-staff", invoice_no=inv_no)


def test_reset_removes_sim_payment_requests_and_emits_graph_delete(db):
    from scripts.seed_demo import DEMO_VERIFY_CODE, delete_sim, seed

    sim = [_r("INV-S0001", "MOCK-K7-1"), _r("INV-S0042", "MOCK-K7-2", "SUCCEEDED")]
    keep = [_r("INV-1012", "MOCK-K7-3"), _r(None, "MOCK-K7-4", "FAILED"), _r("INV-SXYZ1", "MOCK-K7-5", "FAILED")]
    db.add_all(sim + keep)
    db.commit()
    sim_ids = {r.id for r in sim}

    res = seed(db)                                         # = reset-demo
    assert res["sim_deleted"] == 2
    rows = {r.id: r for r in db.scalars(select(PaymentRequest))}
    assert not (sim_ids & set(rows)) and {r.id for r in keep} <= set(rows)
    # P1: DB chỉ lưu hash ⇒ so mã qua biểu thức hybrid (truy vấn), không đọc mã rõ từ bản ghi
    assert db.scalar(select(PaymentRequest.id).where(PaymentRequest.verify_code == DEMO_VERIFY_CODE,
                                                     PaymentRequest.provider_ref == "MOCK-DEMO1009")) is not None
    deletes = {o.aggregate_id for o in db.scalars(select(Outbox).where(Outbox.type == "graph.delete"))}
    assert sim_ids <= deletes and not ({r.id for r in keep} & deletes)
    assert delete_sim(db) == 0
