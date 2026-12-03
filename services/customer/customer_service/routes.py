"""API customer-service. Công khai (admin): POST /api/admin/imports/customers|contracts. Nội bộ (token dịch vụ):
tra cứu theo lô/mã, ảnh chụp đồ thị, đặt lại dữ liệu demo."""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Forbidden
from customer_service import events, remote, service
from customer_service.db import get_db

router = APIRouter()
admin_only = remote.auth.require_role("manager")   # nhập CSV/xem khách/người phụ trách: chỉ Quản trị (K22 — dữ liệu nghiệp vụ)
manager_only = remote.auth.require_role("manager")          # phân công người phụ trách = nghiệp vụ (K15)


@router.post("/admin/imports/{entity}", tags=["admin"])
async def import_csv(entity: str, file: UploadFile = File(...), user: Principal = Depends(admin_only),
                     db: Session = Depends(get_db)):
    return service.import_csv(db, user, entity, await file.read())


@router.get("/admin/customers", tags=["admin"])
def list_customers(_u: Principal = Depends(admin_only), db: Session = Depends(get_db)):
    return service.list_customers(db)


class AssigneeIn(BaseModel):
    staff_id: str | None = None


@router.patch("/admin/customers/{customer_id}/assignee", tags=["admin"])
def set_assignee(customer_id: str, body: AssigneeIn, user: Principal = Depends(manager_only), db: Session = Depends(get_db)):
    """Phân công: người phụ trách mặc định của khách (thay nạp lại CSV)."""
    return service.set_assignee(db, user, customer_id, body.staff_id)


class LookupIn(BaseModel):
    customer_ids: list[str] = []
    contract_ids: list[str] = []
    customer_codes: list[str] = []
    contract_codes: list[str] = []


@router.post("/internal/lookup", tags=["internal"])
def lookup(body: LookupIn, _p: Principal = Depends(remote.auth.require_scope("customer:read")),
           db: Session = Depends(get_db)):
    return service.lookup(db, customer_ids=body.customer_ids, contract_ids=body.contract_ids,
                          customer_codes=body.customer_codes, contract_codes=body.contract_codes)


@router.get("/internal/contracts/by-code/{code}", tags=["internal"])
def contract_by_code(code: str, _p: Principal = Depends(remote.auth.require_scope("customer:read")),
                     db: Session = Depends(get_db)):
    return service.contract_by_code(db, code)


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(remote.auth.require_scope("customer:graph")), db: Session = Depends(get_db)):
    return {"projections": events.project(db, None)}


@router.post("/internal/admin/reset-demo", tags=["internal"])
def reset_demo(_p: Principal = Depends(remote.auth.require_scope("demo:reset")), db: Session = Depends(get_db)):
    """Eval/demo: seed lại khách + hợp đồng demo. CHỈ khi DEMO_RESET_ENABLED=on."""
    if os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")
    from scripts.seed_demo import seed
    return seed(db)
