"""Sự kiện do document-service phát (cùng giao dịch, qua outbox):

- `graph.upsert` / `graph.delete`: phép chiếu nút + cạnh của PolicyDocument, PolicyVersion, Document (chuyển từ monolith
  app/graph/projection.py). Cạnh sang thực thể của service khác (hồ sơ/hợp đồng/khách) tham chiếu bằng MÃ (`to_code`) —
  kg-rag tự tra id. Không mang số tiền (B10).
- `chunk.source_upserted` / `chunk.source_deactivated`: văn bản đã duyệt để kg-rag tách đoạn + embed + chiếu Chunk.
- `audit.recorded`.
"""
from __future__ import annotations

import contextvars
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.outbox import emit, emit_audit
from document_service.models import PRODUCER, Document, Outbox, PolicyDocument, PolicyVersion


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def _clean(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


def _edge(fl: str, fid: str | None, rel: str, tl: str, tid: str | None = None, *, to_code: str | None = None,
          **props: Any) -> dict | None:
    if not fid or not (tid or to_code):
        return None
    e = {"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "props": _clean(props)}
    if tid:
        e["to_id"] = tid
    else:
        e["to_code"] = to_code
    return e


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


# Khi xuất ảnh chụp (kg-rag dựng lại/đối soát): gom phép chiếu vào danh sách thay vì phát sự kiện
_collect: contextvars.ContextVar[list | None] = contextvars.ContextVar("graph_collect", default=None)


def _graph(db: Session, label: str, node: dict, src: str, edges: list[dict | None]) -> None:
    payload = {"label": label, "id": node["id"], "node": node, "src": src, "edges": [e for e in edges if e]}
    bucket = _collect.get()
    if bucket is not None:
        bucket.append(payload)
        return
    emit(db, Outbox, PRODUCER, "graph.upsert", node["id"], payload)


def project_policy_document(db: Session, d: PolicyDocument) -> None:
    _graph(db, "PolicyDocument", {"id": d.id, "code": d.code, "title": d.title, "public": True, "owners": []},
           f"policy_documents:{d.id}", [])


def project_policy_version(db: Session, v: PolicyVersion, *, cascade: bool = True) -> None:
    doc = db.get(PolicyDocument, v.document_id)
    node = _clean({"id": v.id, "version": v.version, "status": v.status, "effective_from": v.effective_from,
                   "effective_to": v.effective_to, "doc_code": doc.code if doc else None, "public": True, "owners": []})
    edges = [_edge("PolicyDocument", v.document_id, "HAS_VERSION", "PolicyVersion", v.id,
                   valid_from=v.effective_from, valid_to=v.effective_to)]
    prev = db.scalar(select(PolicyVersion).where(PolicyVersion.document_id == v.document_id,
                                                 PolicyVersion.effective_from < v.effective_from)
                     .order_by(PolicyVersion.effective_from.desc()).limit(1))
    if prev:
        edges.append(_edge("PolicyVersion", v.id, "SUPERSEDES", "PolicyVersion", prev.id))
    _graph(db, "PolicyVersion", node, f"policy_versions:{v.id}", edges)
    if cascade:   # bản sau (nếu có) cần cạnh SUPERSEDES trỏ về bản này
        nxt = db.scalar(select(PolicyVersion).where(PolicyVersion.document_id == v.document_id,
                                                    PolicyVersion.effective_from > v.effective_from)
                        .order_by(PolicyVersion.effective_from).limit(1))
        if nxt:
            project_policy_version(db, nxt, cascade=False)


def project_document(db: Session, d: Document) -> None:
    node = _clean({"id": d.id, "code": d.code, "kind": d.kind, "title": d.title, "status": d.status,
                   "effective_from": d.effective_from, "effective_to": d.effective_to, "public": False,
                   "owners": list(d.owners or [])})
    if d.case_code:
        attach = _edge("Document", d.id, "ATTACHED_TO", "DebtCase", to_code=d.case_code, at=d.created_at)
    elif d.contract_code:
        attach = _edge("Document", d.id, "ATTACHED_TO", "Contract", to_code=d.contract_code, at=d.created_at)
    else:
        attach = _edge("Document", d.id, "ATTACHED_TO", "Customer", to_code=d.customer_code, at=d.created_at)
    _graph(db, "Document", node, f"documents:{d.id}", [attach])


def policy_source(db: Session, v: PolicyVersion) -> None:
    """Bản duyệt ⇒ kg-rag tách đoạn (public, hiệu lực theo phiên bản); thu hồi ⇒ tắt đoạn (truy xuất bỏ qua ngay)."""
    doc = db.get(PolicyDocument, v.document_id)
    if v.status != "approved":
        emit(db, Outbox, PRODUCER, "chunk.source_deactivated", v.id, {"source_type": "policy_version", "source_id": v.id})
        return
    emit(db, Outbox, PRODUCER, "chunk.source_upserted", v.id, {
        "source_type": "policy_version", "source_id": v.id, "source_label": "PolicyVersion", "text": v.content,
        "meta": _clean({"valid_from": v.effective_from, "valid_to": v.effective_to, "doc_code": doc.code if doc else None,
                        "title": doc.title if doc else None, "version": v.version}),
        "scope": {"public": True, "owners": []}})


def document_source(db: Session, d: Document) -> None:
    if d.status != "approved":
        emit(db, Outbox, PRODUCER, "chunk.source_deactivated", d.id, {"source_type": "document", "source_id": d.id})
        return
    emit(db, Outbox, PRODUCER, "chunk.source_upserted", d.id, {
        "source_type": "document", "source_id": d.id, "source_label": "Document", "text": d.content,
        "meta": _clean({"valid_from": d.effective_from, "valid_to": d.effective_to, "doc_code": d.code, "title": d.title,
                        "kind": d.kind}),
        "scope": {"public": False, "owners": list(d.owners or [])},
        # hợp đồng đã duyệt nhắc mã chính sách ⇒ kg-rag dựng Contract-GOVERNED_BY→PolicyDocument (provenance = mã tài liệu)
        "governs": {"contract_code": d.contract_code, "via": d.code} if d.kind == "contract_text" and d.contract_code else None})


_SOURCE_TYPE = {"Document": "document", "PolicyVersion": "policy_version"}


def emit_deleted(db: Session, label: str, node_id: str) -> None:
    """Thực thể bị xoá (seed lại) ⇒ kg-rag xoá nút (kèm cạnh) và mọi đoạn văn của nguồn đó."""
    emit(db, Outbox, PRODUCER, "graph.delete", node_id, {"label": label, "id": node_id, "src": None})
    if label in _SOURCE_TYPE:
        emit(db, Outbox, PRODUCER, "chunk.source_deleted", node_id, {"source_type": _SOURCE_TYPE[label], "source_id": node_id})


def export_graph(db: Session) -> list[dict]:
    """Ảnh chụp phép chiếu của MỌI thực thể service này sở hữu (không phát sự kiện). Hợp đồng đã duyệt kèm `governs`
    (mã hợp đồng + văn bản) để kg-rag dựng Contract-GOVERNED_BY→PolicyDocument khi dựng lại."""
    token = _collect.set([])
    try:
        for d in db.scalars(select(PolicyDocument)):
            project_policy_document(db, d)
        for v in db.scalars(select(PolicyVersion)):
            project_policy_version(db, v, cascade=False)
        for d in db.scalars(select(Document)):
            project_document(db, d)
        out = list(_collect.get())
    finally:
        _collect.reset(token)
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.kind == "contract_text",
                                                                 Document.status == "approved"))}
    for p in out:
        d = docs.get(p["id"]) if p["label"] == "Document" else None
        if d is not None and d.contract_code:
            p["governs"] = {"contract_code": d.contract_code, "via": d.code, "text": d.content}
    return out


def republish_all(db: Session) -> int:
    """kg-rag dựng lại đồ thị: phát lại TOÀN BỘ phép chiếu + nguồn đoạn văn của service này."""
    n = 0
    for d in db.scalars(select(PolicyDocument)):
        project_policy_document(db, d)
        n += 1
    for v in db.scalars(select(PolicyVersion)):
        project_policy_version(db, v, cascade=False)
        policy_source(db, v) if v.status == "approved" else None
        n += 1
    for d in db.scalars(select(Document)):
        project_document(db, d)
        document_source(db, d) if d.status == "approved" else None
        n += 1
    return n
