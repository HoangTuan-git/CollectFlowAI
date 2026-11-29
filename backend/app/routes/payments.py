from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import CallbackIn, CallbackOut, PaymentRequestCreate, PaymentRequestOut
from app.security import get_current_user
from app.services import payment_requests as pr_service

router = APIRouter(tags=["payments"])


@router.post("/payment-requests", response_model=PaymentRequestOut, status_code=201)
def issue(body: PaymentRequestCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return pr_service.issue(db, user, body.proposal_id)


@router.get("/payment-requests", response_model=list[PaymentRequestOut])
def list_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return pr_service.list_requests(db, user)


@router.get("/payment-requests/{request_id}", response_model=PaymentRequestOut)
def get_request(request_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return pr_service.get_request(db, user, request_id)


@router.post("/payments/mock/callback", response_model=CallbackOut)
def mock_callback(body: CallbackIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return pr_service.mock_callback(db, user, body.provider_ref, body.result)
