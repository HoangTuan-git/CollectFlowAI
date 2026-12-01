"""Bảng của kg-rag: `chunks` (chuyển từ monolith; thêm meta/scope/source_label do nguồn gửi kèm, để chiếu Chunk không
phải hỏi lại service nguồn) + inbox chống lặp sự kiện."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from collectflow_common.ids import new_id
from collectflow_common.inbox import make_inbox_model


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_type: Mapped[str] = mapped_column(String(20))       # policy_version | document | response
    source_id: Mapped[str] = mapped_column(String(36))
    source_label: Mapped[str] = mapped_column(String(40))      # nhãn nút nguồn trong đồ thị
    ord: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(100), default="")
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer, default=0)
    char_end: Mapped[int] = mapped_column(Integer, default=0)
    mentions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    embedding: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    embed_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    embed_dim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)     # valid_from/to, doc_code, title, version, kind
    scope: Mapped[dict | None] = mapped_column(JSON, nullable=True)    # {public, owners}
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DeferredEdge(Base):
    """Cạnh xuyên service tới TRƯỚC nút đầu kia (D15 M4: Invoice của ledger tới trước Contract của customer…). Giữ lại,
    nối khi nút còn thiếu tới (`graph.resolve_deferred`). `src` = nguồn sở hữu cạnh: chiếu lại nguồn đó thì thay hết."""
    __tablename__ = "deferred_edges"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    src: Mapped[str] = mapped_column(String(120))
    from_label: Mapped[str] = mapped_column(String(40))
    from_id: Mapped[str] = mapped_column(String(64))
    rel: Mapped[str] = mapped_column(String(40))
    to_label: Mapped[str] = mapped_column(String(40))
    to_id: Mapped[str] = mapped_column(String(64))
    props: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AppliedVersion(Base):
    """Thời điểm (occurred_at) của sự kiện MỚI NHẤT đã áp cho một nút đồ thị / một nguồn đoạn văn (D15 M6).
    Tin cũ hơn ⇒ bỏ qua: consumer thử lại tin lỗi SAU các tin tới sau nó (claim lại khi quá hạn) ⇒ không còn đúng thứ tự
    trong stream; thiếu kiểm này thì 'upsert' thử lại sau 'delete' làm SỐNG LẠI nút/đoạn đã xoá (lỗi tìm ra khi thử prod)."""
    __tablename__ = "applied_versions"
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)      # node | source
    key: Mapped[str] = mapped_column(String(160), primary_key=True)      # "<label>:<id>" | "<source_type>:<source_id>"
    last_at: Mapped[datetime] = mapped_column(DateTime)


Inbox = make_inbox_model(Base)
