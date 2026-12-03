"""Bảng của identity-service. `users` chuyển nguyên từ monolith (giữ id). Outbox phát user.upserted + audit.recorded."""
from sqlalchemy import BigInteger, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.outbox import make_outbox_model, track_entities
from identity_service.db import Base

PRODUCER = "identity"


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))           # admin | manager | finance_staff (collectflow_common.roles)
    approval_limit: Mapped[int] = mapped_column(BigInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


Outbox = make_outbox_model(Base)


def user_public(u: User) -> dict:
    """Dữ liệu người dùng được phép rời identity (KHÔNG có password_hash)."""
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "approval_limit": int(u.approval_limit or 0), "active": bool(u.active if u.active is not None else True)}


track_entities(Outbox, PRODUCER, {User: ("user", user_public)})
