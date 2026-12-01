"""Nghiệp vụ ledger-service (chuyển từ monolith: imports.py phần sổ, ledger_payments.py, rules_api.py, payments.py,
agreements.py). Không có hàm nào cho agent đổi tiền (B1): ghi giao dịch chỉ qua `record_settled` (scope
ledger:payments:write — CHỈ payment-service có) và nhập CSV (admin)."""
from __future__ import annotations

import csv
import io
from dataclasses import asdict
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.csvimport import RowError, parse_date, parse_int, run
from collectflow_common.errors import Invalid, NotFound
from collectflow_common.outbox import emit
from ledger_service import engine, events, remote
from ledger_service.models import PRODUCER, Adjustment, Agreement, Dispute, Invoice, Outbox, Payment, utcnow
from ledger_service.snapshots import build_snapshot, build_snapshots

# ---------- nhập CSV (admin)
ENTITIES = ("invoices", "payments", "agreements")
REQUIRED = {"invoices": ["invoice_no", "contract_code", "amount", "due_date"],
            "payments": ["invoice_no", "provider", "provider_ref", "amount", "status"],
            "agreements": ["invoice_no", "type", "status"]}


def _invoice_by_no(db: Session, no: str) -> Invoice:
    inv = db.scalar(select(Invoice).where(Invoice.invoice_no == no))
    if inv is None:
        raise RowError(f"Không tìm thấy hóa đơn '{no}'.")
    return inv


def _row_invoice(db: Session, r: dict, contracts: dict) -> None:
    if db.scalar(select(Invoice.id).where(Invoice.invoice_no == r["invoice_no"])):
        raise RowError(f"Hóa đơn '{r['invoice_no']}' đã tồn tại.")
    con = contracts.get(r["contract_code"])
    if con is None:
        raise RowError(f"Không tìm thấy hợp đồng '{r['contract_code']}'.")
    currency = r.get("currency") or "VND"
    if currency != "VND":
        raise RowError("currency chỉ hỗ trợ VND.")
    db.add(Invoice(contract_id=con["id"], invoice_no=r["invoice_no"], amount=parse_int(r["amount"], "amount", 0),
                   due_date=parse_date(r["due_date"], "due_date"), currency=currency))


def _row_payment(db: Session, r: dict) -> None:
    inv = _invoice_by_no(db, r["invoice_no"])
    if r["provider"] not in ("bank", "momo_mock", "manual"):
        raise RowError("provider phải là bank, momo_mock hoặc manual.")
    if r["status"] not in ("SUCCESS", "PENDING", "FAILED", "UNKNOWN"):
        raise RowError("status phải là SUCCESS, PENDING, FAILED hoặc UNKNOWN.")
    amount = parse_int(r["amount"], "amount", 1)
    verified = None
    if r.get("verified_at"):
        try:
            verified = datetime.fromisoformat(r["verified_at"])
        except ValueError:
            raise RowError(f"Cột verified_at: thời điểm không hợp lệ '{r['verified_at']}'.")
    existing = db.scalar(select(Payment).where(Payment.provider == r["provider"], Payment.provider_ref == r["provider_ref"]))
    if existing is not None:
        if existing.status == "SUCCESS" and existing.verified_at is not None:
            raise RowError("Không ghi đè giao dịch SUCCESS đã xác minh.")
        existing.invoice_id, existing.amount, existing.status, existing.verified_at = inv.id, amount, r["status"], verified
        return
    db.add(Payment(invoice_id=inv.id, provider=r["provider"], provider_ref=r["provider_ref"], amount=amount,
                   status=r["status"], verified_at=verified))


def _row_agreement(db: Session, r: dict) -> None:
    inv = _invoice_by_no(db, r["invoice_no"])
    if r["type"] not in ("extension", "installment", "exception"):
        raise RowError("type phải là extension, installment hoặc exception.")
    if r["status"] not in ("requested", "approved", "rejected"):
        raise RowError("status phải là requested, approved hoặc rejected.")
    nd = parse_date(r["new_due_date"], "new_due_date") if r.get("new_due_date") else None
    if r["type"] == "extension" and nd is None:
        raise RowError("Gia hạn (extension) cần new_due_date.")
    db.add(Agreement(invoice_id=inv.id, type=r["type"], new_due_date=nd, status=r["status"], note=r.get("note") or None))


def _contract_codes(content: bytes) -> dict:
    try:
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    except UnicodeDecodeError:
        return {}
    codes = sorted({(r.get("contract_code") or "").strip() for r in rows} - {""})
    return remote.get("customer").contracts_by_code(codes) if codes else {}


def import_csv(db: Session, user: Principal, entity: str, content: bytes) -> dict:
    if entity not in ENTITIES:
        raise Invalid(f"entity phải thuộc: {', '.join(ENTITIES)}.")
    if entity == "invoices":
        cons = _contract_codes(content)
        res = run(db, content, REQUIRED[entity], lambda s, r: _row_invoice(s, r, cons))
    else:
        res = run(db, content, REQUIRED[entity], _row_payment if entity == "payments" else _row_agreement)
    events.audit(db, user.id, "import", entity, None, after={"created": res["created"], "errors": len(res["errors"])})
    db.commit()
    return res


# ---------- đọc cho case-service (sau khi case đã kiểm phạm vi — B8)
def invoice_dict(i: Invoice) -> dict:
    return {"id": i.id, "invoice_no": i.invoice_no, "amount": i.amount, "due_date": i.due_date.isoformat(),
            "currency": i.currency, "contract_id": i.contract_id}


def evaluate_many(db: Session, invoice_ids: list[str] | None, all_invoices: bool, as_of: date | None) -> dict:
    if all_invoices:
        invoice_ids = list(db.scalars(select(Invoice.id).order_by(Invoice.invoice_no)))
    snaps = build_snapshots(db, list(dict.fromkeys(invoice_ids or [])), as_of)
    return {i: {"invoice": invoice_dict(db.get(Invoice, i)), "evaluation": asdict(engine.evaluate(s))}
            for i, s in snaps.items()}


def _pay(p: Payment) -> dict:
    return {"id": p.id, "invoice_id": p.invoice_id, "provider": p.provider, "provider_ref": p.provider_ref,
            "amount": p.amount, "status": p.status, "verified_at": p.verified_at.isoformat() if p.verified_at else None,
            "created_at": p.created_at.isoformat()}


def _iso(v):
    return v.isoformat() if v else None


def detail(db: Session, invoice_id: str) -> dict:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    pays = list(db.scalars(select(Payment).where(Payment.invoice_id == inv.id).order_by(Payment.created_at)))
    return {
        "invoice": invoice_dict(inv),
        "payments": [_pay(p) for p in pays],
        "adjustments": [{"id": a.id, "amount": a.amount, "reason": a.reason, "approved_by": a.approved_by,
                         "approved_at": _iso(a.approved_at)}
                        for a in db.scalars(select(Adjustment).where(Adjustment.invoice_id == inv.id))],
        "agreements": [{"id": a.id, "type": a.type, "new_due_date": _iso(a.new_due_date), "status": a.status,
                        "approved_by": a.approved_by, "note": a.note}
                       for a in db.scalars(select(Agreement).where(Agreement.invoice_id == inv.id))],
        "disputes": [{"id": d.id, "reason": d.reason, "status": d.status, "created_at": d.created_at.isoformat()}
                     for d in db.scalars(select(Dispute).where(Dispute.invoice_id == inv.id))],
        "evaluation": asdict(engine.evaluate(build_snapshot(db, inv.id))),
    }


def check(db: Session, invoice_id: str, action: str | None, amount: int | None, as_of: date | None) -> dict:
    snap = build_snapshot(db, invoice_id, as_of)
    return {"evaluation": asdict(engine.evaluate(snap)),
            "rule_result": engine.check_action(snap, action, amount).as_dict() if action else None}


def inspect_payments(db: Session, invoice_id: str) -> dict:
    if db.get(Invoice, invoice_id) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    pays = list(db.scalars(select(Payment).where(Payment.invoice_id == invoice_id).order_by(Payment.created_at)))
    reqs = remote.get("payment").open_requests(invoice_id).get("requests", [])
    ev = engine.evaluate(build_snapshot(db, invoice_id))
    return {
        "invoice_id": invoice_id,
        "payments": [{"id": p.id, "provider": p.provider, "provider_ref": p.provider_ref, "amount": p.amount,
                      "status": p.status, "verified_at": p.verified_at.isoformat() if p.verified_at else None} for p in pays],
        "open_payment_requests": [{"id": r["id"], "provider_ref": r["provider_ref"], "amount": r["amount"],
                                   "status": r["status"]} for r in reqs],
        "paid_verified": ev.paid_verified, "pending_amount": ev.pending_amount,
    }


def inspect_agreements(db: Session, invoice_id: str) -> dict:
    if db.get(Invoice, invoice_id) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    ags = list(db.scalars(select(Agreement).where(Agreement.invoice_id == invoice_id)))
    dis = list(db.scalars(select(Dispute).where(Dispute.invoice_id == invoice_id).order_by(Dispute.created_at)))
    return {
        "invoice_id": invoice_id,
        "agreements": [{"id": a.id, "type": a.type, "status": a.status,
                        "new_due_date": a.new_due_date.isoformat() if a.new_due_date else None, "note": a.note} for a in ags],
        "disputes": [{"id": d.id, "reason": d.reason, "status": d.status} for d in dis],
    }


# ---------- Rule Engine cho approval/payment (B3: MỘT bản, gọi ĐỒNG BỘ lúc thực thi với snapshot MỚI)
def normalize(action: str, amount: int | None) -> int | None:
    if action not in engine.ACTIONS:
        raise Invalid(f"Loại đề xuất phải thuộc: {', '.join(engine.ACTIONS)}.")
    if action not in engine.AMOUNT_ACTIONS:
        return None
    if amount is not None and amount < 0:
        raise Invalid("Số tiền không được âm.")
    return amount


def check_action(db: Session, invoice_id: str, action: str, amount: int | None) -> dict:
    amount = normalize(action, amount)
    return {"result": engine.check_action(build_snapshot(db, invoice_id), action, amount).as_dict(), "amount": amount}


def check_approval(db: Session, invoice_id: str, action: str, amount: int | None, role: str, limit: int) -> dict:
    amount = normalize(action, amount)
    return engine.check_approval(build_snapshot(db, invoice_id), action, amount, role, int(limit)).as_dict()


def rules_meta() -> dict:
    return {"actions": list(engine.ACTIONS), "amount_actions": list(engine.AMOUNT_ACTIONS), "intents": list(engine.INTENTS),
            "deviation_ok": list(engine.DEVIATION_OK), "block": engine.BLOCK}


# ---------- ghi giao dịch từ payment-service (B4: idempotent theo (provider, provider_ref))
def _out(db: Session, invoice_id: str, p: Payment | None) -> dict:
    return {"payment_id": p.id if p else None, "payment_status": p.status if p else None,
            "balance": engine.evaluate(build_snapshot(db, invoice_id)).balance}


def record_settled(db: Session, body: dict) -> dict:
    """Request SUCCEEDED ⇒ ghi Payment(SUCCESS, verified_at). Lời gọi đồng bộ lúc callback và sự kiện settled có thể cùng
    tới — chỉ MỘT giao dịch được ghi. Ghi xong ⇒ `payment.recorded` (payment đặt ledger_ack; case chuyển RESOLVED)."""
    provider, ref = body.get("provider", "momo_mock"), body["provider_ref"]
    existing = db.scalar(select(Payment).where(Payment.provider == provider, Payment.provider_ref == ref))
    if existing is not None:
        return _out(db, body["invoice_id"], existing)
    if db.get(Invoice, body["invoice_id"]) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    try:
        verified = datetime.fromisoformat(str(body.get("verified_at"))[:26]) if body.get("verified_at") else utcnow()
    except ValueError:
        verified = utcnow()
    p = Payment(invoice_id=body["invoice_id"], provider=provider, provider_ref=ref, amount=int(body["amount"]),
                status="SUCCESS", verified_at=verified)
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Payment).where(Payment.provider == provider, Payment.provider_ref == ref))
        return _out(db, body["invoice_id"], existing)
    emit(db, Outbox, PRODUCER, "payment.recorded", p.id, {
        "provider_ref": ref, "payment_id": p.id, "invoice_id": p.invoice_id, "request_id": body.get("request_id"),
        "case_id": body.get("case_id")})
    db.commit()
    return _out(db, p.invoice_id, p)
