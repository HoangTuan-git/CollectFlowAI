"""Nghiệp vụ customer-service: nhập CSV khách + hợp đồng (chuyển từ monolith imports.py), tra cứu cho service khác."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.csvimport import RowError, parse_date, run
from collectflow_common.errors import Invalid, NotFound
from collectflow_common.projq import mark
from customer_service import events, remote
from customer_service.models import Contract, Customer, Pending

ENTITIES = ("customers", "contracts")
REQUIRED = {"customers": ["code", "name"], "contracts": ["code", "customer_code", "start_date"]}


def _row_customer(db: Session, r: dict, staff_ids: dict[str, str]) -> None:
    if db.scalar(select(Customer.id).where(Customer.code == r["code"])):
        raise RowError(f"Khách hàng '{r['code']}' đã tồn tại.")
    staff_id = None
    if r.get("assigned_staff_email"):
        staff_id = staff_ids.get(r["assigned_staff_email"].lower())
        if not staff_id:
            raise RowError(f"Không tìm thấy nhân viên '{r['assigned_staff_email'].lower()}'.")
    c = Customer(code=r["code"], name=r["name"], contact_ref=r.get("contact_ref") or None, assigned_staff_id=staff_id)
    db.add(c)
    db.flush()
    mark(db, Pending, "customers", [c.id])


def _row_contract(db: Session, r: dict) -> None:
    if db.scalar(select(Contract.id).where(Contract.code == r["code"])):
        raise RowError(f"Hợp đồng '{r['code']}' đã tồn tại.")
    cust = db.scalar(select(Customer).where(Customer.code == r["customer_code"]))
    if cust is None:
        raise RowError(f"Không tìm thấy khách hàng '{r['customer_code']}'.")
    start = parse_date(r["start_date"], "start_date")
    end = parse_date(r["end_date"], "end_date") if r.get("end_date") else None
    if end and end < start:
        raise RowError("end_date phải sau start_date.")
    c = Contract(customer_id=cust.id, code=r["code"], start_date=start, end_date=end, terms_version=r.get("terms_version") or None)
    db.add(c)
    db.flush()
    mark(db, Pending, "contracts", [c.id])


def _staff_ids(content: bytes) -> dict[str, str]:
    """Email người phụ trách ⇒ id ở identity-service (một lần cho cả tệp)."""
    import csv
    import io
    try:
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    except UnicodeDecodeError:
        return {}
    emails = sorted({(r.get("assigned_staff_email") or "").strip().lower() for r in rows} - {""})
    if not emails:
        return {}
    return {u["email"].lower(): u["id"] for u in remote.get("identity").users_by_email(emails)}


def import_csv(db: Session, user: Principal, entity: str, content: bytes) -> dict:
    if entity not in ENTITIES:
        raise Invalid(f"entity phải thuộc: {', '.join(ENTITIES)}.")
    if entity == "customers":
        staff = _staff_ids(content)
        res = run(db, content, REQUIRED[entity], lambda s, r: _row_customer(s, r, staff))
    else:
        res = run(db, content, REQUIRED[entity], _row_contract)
    events.audit(db, user.id, "import", entity, None, after={"created": res["created"], "errors": len(res["errors"])})
    db.commit()
    return res


def customer_dict(c: Customer) -> dict:
    return {"id": c.id, "code": c.code, "name": c.name, "contact_ref": c.contact_ref, "assigned_staff_id": c.assigned_staff_id}


def contract_dict(c: Contract, cus: Customer | None) -> dict:
    return {"id": c.id, "code": c.code, "customer_id": c.customer_id, "customer_code": cus.code if cus else None,
            "start_date": c.start_date.isoformat(), "end_date": c.end_date.isoformat() if c.end_date else None,
            "terms_version": c.terms_version}


def lookup(db: Session, *, customer_ids=(), contract_ids=(), customer_codes=(), contract_codes=()) -> dict:
    """Tra theo lô (id hoặc mã). Hợp đồng kéo theo khách của nó."""
    cons = list(db.scalars(select(Contract).where(Contract.id.in_(list(contract_ids))))) if contract_ids else []
    if contract_codes:
        cons += list(db.scalars(select(Contract).where(Contract.code.in_(list(contract_codes)))))
    cus_ids = set(customer_ids) | {c.customer_id for c in cons}
    cus = list(db.scalars(select(Customer).where(Customer.id.in_(list(cus_ids))))) if cus_ids else []
    if customer_codes:
        cus += [c for c in db.scalars(select(Customer).where(Customer.code.in_(list(customer_codes)))) if c.id not in cus_ids]
    by_id = {c.id: c for c in cus}
    return {"customers": [customer_dict(c) for c in cus],
            "contracts": [contract_dict(c, by_id.get(c.customer_id)) for c in {c.id: c for c in cons}.values()]}


def contract_by_code(db: Session, code: str) -> dict:
    c = db.scalar(select(Contract).where(Contract.code == code))
    if c is None:
        raise NotFound(f"Không tìm thấy hợp đồng '{code}'.")
    return contract_dict(c, db.get(Customer, c.customer_id))


# ---------- phân công (03/12): người phụ trách MẶC ĐỊNH của khách — hồ sơ mở mới của khách giao cho người này
def list_customers(db: Session) -> list[dict]:
    return [customer_dict(c) for c in db.scalars(select(Customer).order_by(Customer.code))]


def set_assignee(db: Session, user: Principal, customer_id: str, staff_id: str | None) -> dict:
    """Đổi người phụ trách mặc định (thay cho việc nạp lại CSV). Người nhận phải còn hoạt động, vai trò nghiệp vụ.
    KHÔNG tự chuyển hồ sơ đang mở — giao diện gọi riêng case-service (POST /admin/cases/reassign) nếu Kế toán trưởng chọn."""
    c = db.get(Customer, customer_id)
    if c is None:
        raise NotFound("Không tìm thấy khách hàng.")
    if staff_id:
        try:
            u = remote.get("identity").user(staff_id)
        except NotFound:
            raise Invalid("Không tìm thấy nhân viên.") from None
        if not u.get("active", True):
            raise Invalid("Nhân viên này đang bị khoá.")
        if u.get("role") not in ("finance_staff", "manager"):       # quản trị hệ thống không phụ trách hồ sơ (K15)
            raise Invalid("Chỉ giao cho nhân viên tài chính hoặc Kế toán trưởng.")
    before = c.assigned_staff_id
    c.assigned_staff_id = staff_id or None
    mark(db, Pending, "customers", [c.id])          # chiếu lại nút khách lên đồ thị (cùng giao dịch)
    events.audit(db, user.id, "set_assignee", "customer", c.id, before={"assigned_staff_id": before},
                 after={"assigned_staff_id": c.assigned_staff_id})
    db.commit()
    return customer_dict(c)
