"""result.py — dựng kết quả một lần chạy (hợp đồng §4.3) từ dữ liệu tool. Dùng chung cho chế độ rules và llm.

`guardrail_result` luôn lấy NGUYÊN `rule_result` của một lần gọi `check_rules` (không để LLM viết)."""

from __future__ import annotations

from agent_service.agent.harness.loop import call_tool
from agent_service.agent.harness.tools import ToolRegistry
from agent_service.agent.harness.types import RunContext
from agent_service.agent.packages.dieu_tra import thu_giai_trinh
from agent_service.meta import fmt_money

LABEL = {
    "collect_remaining": "thu phần còn lại", "wait_verification": "chờ xác minh", "stop_reminder": "dừng nhắc nợ",
    "request_evidence": "yêu cầu bổ sung chứng từ", "escalate_approval": "chuyển cấp có thẩm quyền duyệt",
}

FLAG_UNCERTAINTY = {
    "CUSTOMER_CLAIMS_PAID": "Khách khai đã chuyển khoản nhưng chưa có giao dịch SUCCESS đã xác minh; chưa tính là đã thu.",
    "PENDING_PAYMENT": "Có khoản đang chờ xác minh; chưa tính là đã thu.",
    "OPEN_PAYMENT_REQUEST": "Đã có yêu cầu thanh toán đang mở; chờ kết quả trước khi thu tiếp.",
    "OPEN_DISPUTE": "Có tranh chấp đang mở; cần chứng từ để xác định nghĩa vụ.",
    "INSTALLMENT_REQUESTED": "Khách xin chia đợt chưa được duyệt.",
}


def conditions_for(action: str | None, amount: int | None) -> list[str]:
    if action == "collect_remaining":
        return [f"Chỉ thu đúng phần còn lại{(' ' + fmt_money(amount)) if amount else ''}, không tính khoản chưa xác minh.",
                "Phải được người có thẩm quyền duyệt (trong hạn mức) trước khi phát hành yêu cầu thanh toán."]
    return {
        "wait_verification": ["Chờ xác minh giao dịch/yêu cầu thanh toán đang mở; chưa coi là đã thu."],
        "request_evidence": ["Yêu cầu bổ sung chứng từ trước khi thu hoặc kết luận."],
        "escalate_approval": ["Cần Kế toán trưởng duyệt (chuyển cấp)."],
        "stop_reminder": ["Dừng nhắc nợ cho đến khi tình trạng hồ sơ thay đổi."],
    }.get(action or "", [])


def evidence_refs(ctx: RunContext) -> list[dict]:
    """Chứng cứ có thật từ dữ liệu tool đã gọi (id lấy từ kết quả, không bịa)."""
    refs: list[dict] = []
    pay = ctx.outputs.get("inspect_payments") or {}
    for p in pay.get("payments", []):
        ver = "đã xác minh" if p.get("verified_at") else "chưa xác minh"
        refs.append({"type": "payment", "id": p["id"], "note": f"{p['status']} {fmt_money(p['amount'])} ({p['provider']}, {ver})"})
    for r in pay.get("open_payment_requests", []):
        refs.append({"type": "payment_request", "id": r["id"], "note": f"{r['status']} {fmt_money(r['amount'])}"})
    ag = ctx.outputs.get("inspect_agreements") or {}
    for a in ag.get("agreements", []):
        due = f" đến {a['new_due_date']}" if a.get("new_due_date") else ""
        refs.append({"type": "agreement", "id": a["id"], "note": f"{a['type']} {a['status']}{due}"})
    for d in ag.get("disputes", []):
        refs.append({"type": "dispute", "id": d["id"], "note": f"{d['status']}: {d['reason']}"})
    tl = ctx.outputs.get("inspect_timeline") or {}
    for r in tl.get("responses", []):
        note = "khách khai đã trả (dữ liệu khách hàng)" if r.get("claims_paid") else "phản hồi của khách (dữ liệu khách hàng)"
        refs.append({"type": "response", "id": r["id"], "note": note})
    for e in tl.get("evidence", []):
        refs.append({"type": "evidence", "id": e["id"], "note": e.get("note") or e["ref_type"]})
    for r in (ctx.outputs.get("inspect_receipts") or {}).get("receipts", []):   # K5: chỉ khi lượt này đọc biên lai
        refs.append({"type": "receipt", "id": r["receipt_id"],
                     "note": f"biên lai khách gửi — {r['verdict']} (chứng cứ, không phải tiền đã thu)"})
    for r in (ctx.outputs.get("retrieve_policy") or {}).get("results", []):
        ref_id = " ".join(x for x in (r["doc_code"], r.get("version"), r.get("section")) if x)
        refs.append({"type": "policy", "id": ref_id, "note": r["text"][:120]})
    seen = set()
    for h in ctx.doc_hits:   # văn bản hồ sơ đã truy xuất (Graph RAG) — để đo evidence precision (PDF §11.2)
        key = (h.get("doc_code"), h.get("section"))
        if key not in seen and h.get("doc_code"):
            seen.add(key)
            refs.append({"type": "document", "id": h["doc_code"], "section": h.get("section") or "",
                         "page": h.get("page"), "note": h.get("title") or ""})
    return refs


def _guardrail(ctx: RunContext, registry: ToolRegistry, action: str, amount: int | None) -> dict:
    """rule_result NGUYÊN VĂN của check_rules(action, amount): dùng lần gọi đã có, không có thì gọi (và ghi vết)."""
    for t in reversed(ctx.traces):
        a = t["args"]
        if (t["tool"] == "check_rules" and t["ok"] and a.get("action") == action and a.get("amount") == amount
                and t["output"].get("rule_result")):
            return t["output"]["rule_result"]
    args = {"case_id": ctx.case["case_id"], "action": action, **({"amount": amount} if amount is not None else {})}
    out, _ = call_tool(registry, "check_rules", args, ctx)
    return out.get("rule_result") or {"status": "CHUA_KIEM", "reasons": ["Không kiểm được hành động bằng Rule Engine."]}


def build_result(ctx: RunContext, registry: ToolRegistry, *, answer: str | None, from_proposal: bool) -> dict:
    """from_proposal=True (llm): hành động = đề xuất agent đã tạo (None nếu chưa tạo). False (rules): theo evaluation.recommended."""
    if "check_rules" not in ctx.outputs:
        call_tool(registry, "check_rules", {"case_id": ctx.case["case_id"]}, ctx)
    ev = (ctx.outputs.get("check_rules") or {}).get("evaluation") or {}
    inv = ctx.case["invoice"]
    prop = ctx.outputs.get("create_case_proposal") if ctx.proposal_ids else None
    if from_proposal:
        action, amount = (prop["type"], prop["amount"]) if prop else (None, None)
    else:
        action, amount = ev.get("recommended"), ev.get("recommended_amount")
    guard = (_guardrail(ctx, registry, action, amount) if action else
             {"status": "CHUA_KIEM", "reasons": ["Chưa có hành động nào được đề xuất để Rule Engine kiểm."]})

    finding: list[str] = []
    if ev:
        finding.append(f"Hóa đơn {inv['invoice_no']}: {fmt_money(inv['amount'])}, hạn {inv['due_date']}; đã thu xác minh "
                       f"{fmt_money(ev['paid_verified'])}; còn nợ {fmt_money(ev['balance'])}.")
        finding += list(ev.get("reasons") or [])
        if ev.get("flags"):
            finding.append("Cờ trạng thái: " + ", ".join(ev["flags"]) + ".")
    uncertainties = [FLAG_UNCERTAINTY[f] for f in (ev.get("flags") or []) if f in FLAG_UNCERTAINTY]
    uncertainties += receipt_uncertainties(ctx)
    pol = ctx.outputs.get("retrieve_policy")
    if pol is not None and not pol.get("results"):
        uncertainties.append("Không có điều khoản chính sách còn hiệu lực khớp truy vấn (khong_co_dieu_khoan_hieu_luc).")
    if from_proposal:
        for tool, what in (("inspect_payments", "giao dịch"), ("inspect_agreements", "thỏa thuận/tranh chấp"),
                           ("inspect_timeline", "phản hồi khách")):
            if tool not in ctx.outputs:
                uncertainties.append(f"Chưa đủ bằng chứng: agent chưa kiểm tra {what}.")
        if not prop:
            uncertainties.append("Agent chưa tạo đề xuất nào.")

    if answer is None:   # chế độ rules: câu trả lời dựng bằng code
        answer = (f"Hồ sơ {ctx.case['code']}: " + " ".join(ev.get("reasons") or []) +
                  f" Khuyến nghị: {LABEL.get(action, action)}" + (f" {fmt_money(amount)}" if amount else "") +
                  f". Rule Engine: {guard['status']}." +
                  (f" Đã tạo đề xuất {ctx.proposal_ids[-1]}." if ctx.proposal_ids else " Chưa tạo được đề xuất."))
    return {
        "finding": finding, "evidence_refs": evidence_refs(ctx), "uncertainties": uncertainties,
        "recommended_action": {"type": action, "amount": amount, "conditions": conditions_for(action, amount),
                               **({"deviation": ctx.deviation} if ctx.deviation else {})},
        "guardrail_result": guard, "proposal_id": ctx.proposal_ids[-1] if ctx.proposal_ids else None, "answer": answer,
        # Thư giải trình gửi khách (bản nháp, nhân viên duyệt rồi tự gửi): điền bằng code từ DỮ LIỆU TOOL — không đọc answer
        "thu_giai_trinh": soan_thu_giai_trinh(ctx, action, guard.get("status")),
    }


RECEIPT_UNCERTAINTY = {
    "KHONG_KHOP_NGHI_GIA": "Có {n} biên lai khách gửi KHÔNG KHỚP với sổ (nghi giả/sai); cần xác minh, không tính là đã thu.",
    "CHO_XAC_MINH": "Có {n} biên lai khách gửi đang chờ xác minh (chưa có giao dịch SUCCESS đã xác minh tương ứng); "
                    "không tính là đã thu.",
    "CHUA_TRICH_DUOC": "Có {n} biên lai khách gửi chưa trích được dữ liệu; nhân viên cần nhập tay để đối chiếu.",
}


def receipt_uncertainties(ctx: RunContext) -> list[str]:
    """K5: chỉ thêm điều chưa chắc khi lượt này đã đọc biên lai (inspect_receipts) — không đổi hành động/số tiền."""
    counts = (ctx.outputs.get("inspect_receipts") or {}).get("theo_ket_luan") or {}
    return [msg.format(n=counts[v]) for v, msg in RECEIPT_UNCERTAINTY.items() if counts.get(v)]


def soan_thu_giai_trinh(ctx: RunContext, action: str | None, guard_status: str | None) -> dict:
    """MỘT chỗ dùng chung cho rules + llm. Lỗi soạn thư không được làm hỏng kết quả điều tra."""
    from agent_service.config import settings
    try:
        return thu_giai_trinh.soan_thu(case=ctx.case, outputs=ctx.outputs, action=action, guard_status=guard_status,
                                       xac_minh_url=settings.xac_minh_url)
    except Exception as exc:  # noqa: BLE001
        return thu_giai_trinh.chua_san_sang(f"Không soạn được thư giải trình ({type(exc).__name__}).", action)
