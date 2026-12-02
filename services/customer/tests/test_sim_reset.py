"""K7 — reset demo xoá khách `KH-S###` + MỌI hợp đồng của họ + hợp đồng `HD-S###`, phát graph.delete từng nút; mã gần giống
nhưng không đúng mẫu (KH-SG, HD-SALE) thì GIỮ. (Luồng đầy đủ nạp → reset chạy ở services/case/tests/test_sim_load.py.)"""
import importlib.util
from datetime import date
from pathlib import Path

from sqlalchemy import select

from customer_service.models import Contract, Customer, Outbox


def test_delete_sim_customers_and_contracts(db):
    spec = importlib.util.spec_from_file_location("seed_cus_k7", Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s1, s2, k = Customer(code="KH-S001", name="[TEST] A"), Customer(code="KH-S060", name="[TEST] B"), Customer(code="KH-SG", name="[TEST] C")
    db.add_all([s1, s2, k])
    db.flush()
    d = date(2026, 1, 1)
    sim_cons = [Contract(customer_id=s1.id, code="HD-S001", start_date=d), Contract(customer_id=s2.id, code="HD-X9", start_date=d),
                Contract(customer_id=k.id, code="HD-S070", start_date=d)]
    keep_con = Contract(customer_id=k.id, code="HD-SALE", start_date=d)
    db.add_all(sim_cons + [keep_con])
    db.commit()
    n0 = len(db.scalars(select(Outbox)).all())

    assert mod.delete_sim(db) == 2
    db.commit()
    assert set(db.scalars(select(Customer.code))) == {"KH-SG"}
    assert set(db.scalars(select(Contract.code))) == {"HD-SALE"}
    ev = db.scalars(select(Outbox)).all()[n0:]
    deleted = {o.aggregate_id for o in ev if o.type == "graph.delete"}
    assert deleted == {s1.id, s2.id} | {c.id for c in sim_cons}
