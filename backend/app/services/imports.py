"""Nhập CSV (admin): customers, contracts, invoices, payments, agreements. Dòng sai ⇒ errors có số dòng (dòng 1 = tiêu đề)."""
import csv
import io
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Agreement, Contract, Customer, Invoice, Payment, User
from app.services import audit
from app.services.access import require_admin
from app.services.errors import Invalid

ENTITIES = ("customers", "contracts", "invoices", "payments", "agreements")
COLUMNS = {
    "customers": ["code", "name", "contact_ref", "assigned_staff_email"],
    "contracts": ["code", "customer_code", "start_date", "end_date", "terms_version"],
    "invoices": ["invoice_no", "contract_code", "amount", "due_date", "currency"],
    "payments": ["invoice_no", "provider", "provider_ref", "amount", "status", "verified_at"],
    "agreements": ["invoice_no", "type", "new_due_date", "status", "note"],
}
REQUIRED = {
    "customers": ["code", "name"], "contracts": ["code", "customer_code", "start_date"],
    "invoices": ["invoice_no", "contract_code", "amount", "due_date"],
    "payments": ["invoice_no", "provider", "provider_ref", "amount", "status"],
    "agreements": ["invoice_no", "type", "status"],
}


class RowError(Exception):
    pass


def _date(v: str, col: str) -> date:
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise RowError(f"Cột {col}: ngày không hợp lệ '{v}' (định dạng YYYY-MM-DD).")


def _int(v: str, col: str, min_value: int) -> int:
    try:
        n = int(v)
    except ValueError:
        raise RowError(f"Cột {col}: số nguyên không hợp lệ '{v}'.")
    if n < min_value:
        raise RowError(f"Cột {col}: phải ≥ {min_value}.")
    return n


def _one(db: Session, model, col, value, label: str):
    row = db.scalar(select(model).where(col == value))
    if row is None:
        raise RowError(f"Không tìm thấy {label} '{value}'.")
    return row


def _row_customer(db: Session, r: dict) -> None:
    if db.scalar(select(Customer.id).where(Customer.code == r["code"])):
        raise RowError(f"Khách hàng '{r['code']}' đã tồn tại.")
    staff = None
    if r.get("assigned_staff_email"):
        staff = _one(db, User, User.email, r["assigned_staff_email"].lower(), "nhân viên")
    db.add(Customer(code=r["code"], name=r["name"], contact_ref=r.get("contact_ref") or None,
                    assigned_staff_id=staff.id if staff else None))


def _row_contract(db: Session, r: dict) -> None:
    if db.scalar(select(Contract.id).where(Contract.code == r["code"])):
        raise RowError(f"Hợp đồng '{r['code']}' đã tồn tại.")
    cust = _one(db, Customer, Customer.code, r["customer_code"], "khách hàng")
    start = _date(r["start_date"], "start_date")
    end = _date(r["end_date"], "end_date") if r.get("end_date") else None
    if end and end < start:
        raise RowError("end_date phải sau start_date.")
    db.add(Contract(customer_id=cust.id, code=r["code"], start_date=start, end_date=end,
                    terms_version=r.get("terms_version") or None))


def _row_invoice(db: Session, r: dict) -> None:
    if db.scalar(select(Invoice.id).where(Invoice.invoice_no == r["invoice_no"])):
        raise RowError(f"Hóa đơn '{r['invoice_no']}' đã tồn tại.")
    contract = _one(db, Contract, Contract.code, r["contract_code"], "hợp đồng")
    currency = r.get("currency") or "VND"
    if currency != "VND":
        raise RowError("currency chỉ hỗ trợ VND.")
    db.add(Invoice(contract_id=contract.id, invoice_no=r["invoice_no"], amount=_int(r["amount"], "amount", 0),
                   due_date=_date(r["due_date"], "due_date"), currency=currency))


def _row_payment(db: Session, r: dict) -> None:
    inv = _one(db, Invoice, Invoice.invoice_no, r["invoice_no"], "hóa đơn")
    if r["provider"] not in ("bank", "momo_mock", "manual"):
        raise RowError("provider phải là bank, momo_mock hoặc manual.")
    if r["status"] not in ("SUCCESS", "PENDING", "FAILED", "UNKNOWN"):
        raise RowError("status phải là SUCCESS, PENDING, FAILED hoặc UNKNOWN.")
    amount = _int(r["amount"], "amount", 1)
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
    inv = _one(db, Invoice, Invoice.invoice_no, r["invoice_no"], "hóa đơn")
    if r["type"] not in ("extension", "installment", "exception"):
        raise RowError("type phải là extension, installment hoặc exception.")
    if r["status"] not in ("requested", "approved", "rejected"):
        raise RowError("status phải là requested, approved hoặc rejected.")
    nd = _date(r["new_due_date"], "new_due_date") if r.get("new_due_date") else None
    if r["type"] == "extension" and nd is None:
        raise RowError("Gia hạn (extension) cần new_due_date.")
    db.add(Agreement(invoice_id=inv.id, type=r["type"], new_due_date=nd, status=r["status"], note=r.get("note") or None))


_HANDLERS = {"customers": _row_customer, "contracts": _row_contract, "invoices": _row_invoice,
             "payments": _row_payment, "agreements": _row_agreement}


def import_csv(db: Session, user: User, entity: str, content: bytes) -> dict:
    require_admin(db, user, "import", "nhập dữ liệu CSV")
    if entity not in ENTITIES:
        raise Invalid(f"entity phải thuộc: {', '.join(ENTITIES)}.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Invalid("Tệp CSV phải mã hóa UTF-8.")
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED[entity] if c not in header]
    if missing:
        return {"created": 0, "errors": [{"row": 1, "message": f"Thiếu cột: {', '.join(missing)}."}]}
    created, errors = 0, []
    for line_no, raw in enumerate(reader, start=2):
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        if not any(row.values()):
            continue
        empty = [c for c in REQUIRED[entity] if not row.get(c)]
        if empty:
            errors.append({"row": line_no, "message": f"Thiếu giá trị: {', '.join(empty)}."})
            continue
        try:
            with db.begin_nested():
                _HANDLERS[entity](db, row)
                db.flush()
            created += 1
        except RowError as e:
            errors.append({"row": line_no, "message": str(e)})
        except Exception as e:  # lỗi ràng buộc DB khác: báo theo dòng, không làm hỏng cả tệp
            errors.append({"row": line_no, "message": f"Lỗi dữ liệu: {type(e).__name__}"})
    audit.log(db, user, "import", entity, None, after={"created": created, "errors": len(errors)})
    db.commit()
    return {"created": created, "errors": errors}
