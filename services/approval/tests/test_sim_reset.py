"""K7 — reset demo (seed_demo = route /internal/admin/reset-demo) xoá đề xuất + phê duyệt trên hồ sơ của bộ GIẢ LẬP (hoá đơn
INV-S####, nhận theo invoice_no chép lúc tạo) và phát graph.delete cho từng nút Proposal (bài học M7: không để nút mồ côi)."""
from sqlalchemy import select

from approval_service.models import Approval, Outbox, Proposal


def _p(inv_no, code):
    return Proposal(case_id=f"case-{code}", case_code=code, invoice_id=f"inv-{code}", invoice_no=inv_no, owner_id="u-staff",
                    type="collect_remaining", amount=1_000_000, reason="[TEST] K7", status="APPROVED", created_by="u-staff")


def test_reset_removes_sim_proposals_and_emits_graph_delete(db):
    from scripts.seed_demo import CF1009_PROPOSAL, delete_sim, seed

    sim = [_p("INV-S0001", "HS-000001"), _p("INV-S0123", "HS-000077")]
    keep = [_p("INV-SALE1", "HS-000900"), _p(None, "HS-000901"), _p("TQ-K7", "HS-000902")]
    db.add_all(sim + keep)
    db.flush()
    db.add(Approval(proposal_id=sim[0].id, decision="APPROVED", approver_id="u-staff", approver_role="finance_staff",
                    approver_limit=5_000_000, before_status="PENDING_APPROVAL", after_status="APPROVED", note="[TEST]"))
    db.commit()
    sim_ids = {p.id for p in sim}

    res = seed(db)                                         # = reset-demo
    assert res["sim_deleted"] == 2
    left = set(db.scalars(select(Proposal.id)))
    assert not (sim_ids & left) and {p.id for p in keep} <= left and CF1009_PROPOSAL in left
    assert not db.scalars(select(Approval).where(Approval.proposal_id.in_(sim_ids))).all()
    deletes = {o.aggregate_id for o in db.scalars(select(Outbox).where(Outbox.type == "graph.delete"))}
    assert sim_ids <= deletes and not ({p.id for p in keep} & deletes)
    assert delete_sim(db) == 0
