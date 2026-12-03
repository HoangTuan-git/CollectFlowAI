"""API ledger-service. Công khai (admin): POST /api/admin/imports/invoices|payments|agreements.
Nội bộ (token dịch vụ đúng scope) — staff KHÔNG gọi thẳng; đọc theo phạm vi hồ sơ đi qua case-service (B8):
- ledger:read (case): `POST /internal/invoices/evaluate` (theo lô), `GET /internal/invoices/{id}`, `POST .../check`,
  `GET .../payments`, `GET .../agreements`, `GET /internal/rules/meta`.
- rules:check (approval, payment): `POST /internal/rules/check-action|check-approval` — gọi ĐỒNG BỘ lúc thực thi (B3).
- ledger:payments:write (CHỈ payment): `POST /internal/payments/record` — idempotent (B4). Agent không có (B1).
- ledger:graph (kg-rag), demo:reset."""
from __future__ import annotations

import os
from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Forbidden
from ledger_service import events, remote, service
from ledger_service.db import get_db

router = APIRouter()
admin_only = remote.auth.require_role("manager")   # nhập CSV (hoá đơn/giao dịch/thoả thuận = TIỀN): chỉ Quản trị (K22)
read = remote.auth.require_scope("ledger:read")


@router.post("/admin/imports/{entity}", tags=["admin"])
async def import_csv(entity: str, file: UploadFile = File(...), user: Principal = Depends(admin_only),
                     db: Session = Depends(get_db)):
    return service.import_csv(db, user, entity, await file.read())


class EvaluateIn(BaseModel):
    invoice_ids: list[str] = []
    all: bool = False
    as_of: date | None = None


@router.post("/internal/invoices/evaluate", tags=["internal"])
def evaluate(body: EvaluateIn, _p: Principal = Depends(read), db: Session = Depends(get_db)):
    return {"invoices": service.evaluate_many(db, body.invoice_ids, body.all, body.as_of)}


@router.get("/internal/invoices/{invoice_id}", tags=["internal"])
def invoice_detail(invoice_id: str, _p: Principal = Depends(read), db: Session = Depends(get_db)):
    return service.detail(db, invoice_id)


class CheckIn(BaseModel):
    action: str | None = None
    amount: int | None = None
    as_of: date | None = None


@router.post("/internal/invoices/{invoice_id}/check", tags=["internal"])
def invoice_check(invoice_id: str, body: CheckIn, _p: Principal = Depends(read), db: Session = Depends(get_db)):
    return service.check(db, invoice_id, body.action, body.amount, body.as_of)


@router.get("/internal/invoices/{invoice_id}/payments", tags=["internal"])
def invoice_payments(invoice_id: str, _p: Principal = Depends(read), db: Session = Depends(get_db)):
    return service.inspect_payments(db, invoice_id)


@router.get("/internal/invoices/{invoice_id}/agreements", tags=["internal"])
def invoice_agreements(invoice_id: str, _p: Principal = Depends(read), db: Session = Depends(get_db)):
    return service.inspect_agreements(db, invoice_id)


@router.get("/internal/rules/meta", tags=["internal"])
def rules_meta(_p: Principal = Depends(read)):
    return service.rules_meta()


class CheckActionIn(BaseModel):
    invoice_id: str
    action: str
    amount: int | None = None


class CheckApprovalIn(CheckActionIn):
    approver_role: str
    approver_limit: int


@router.post("/internal/rules/check-action", tags=["internal"])
def rules_check_action(body: CheckActionIn, _p: Principal = Depends(remote.auth.require_scope("rules:check")),
                       db: Session = Depends(get_db)):
    return service.check_action(db, body.invoice_id, body.action, body.amount)


@router.post("/internal/rules/check-approval", tags=["internal"])
def rules_check_approval(body: CheckApprovalIn, _p: Principal = Depends(remote.auth.require_scope("rules:check")),
                         db: Session = Depends(get_db)):
    return service.check_approval(db, body.invoice_id, body.action, body.amount, body.approver_role, body.approver_limit)


class SettledIn(BaseModel):
    request_id: str | None = None
    invoice_id: str
    case_id: str | None = None
    provider: str = "momo_mock"
    provider_ref: str
    amount: int | None = None
    verified_at: str | None = None


@router.post("/internal/payments/record", tags=["internal"])
def payments_record(body: SettledIn, _p: Principal = Depends(remote.auth.require_scope("ledger:payments:write")),
                    db: Session = Depends(get_db)):
    return service.record_settled(db, body.model_dump())


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(remote.auth.require_scope("ledger:graph")), db: Session = Depends(get_db)):
    return {"projections": events.project(db, None)}


@router.post("/internal/admin/reset-demo", tags=["internal"])
def reset_demo(_p: Principal = Depends(remote.auth.require_scope("demo:reset")), db: Session = Depends(get_db)):
    if os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")
    from scripts.seed_demo import seed
    return seed(db)
