"""Phong bì sự kiện (docs/08 §5.1): {event_id, type, version, occurred_at, producer, aggregate_id, actor_id, data}."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from collectflow_common.ids import new_id


def stream_of(producer: str) -> str:
    """Mỗi service phát vào một stream riêng: `events.<tên service>`."""
    return f"events.{producer}"


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, ensure_ascii=False, default=str))


@dataclass
class Envelope:
    type: str
    producer: str
    aggregate_id: str | None
    data: dict
    actor_id: str | None = None
    version: int = 1
    event_id: str = field(default_factory=new_id)
    occurred_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_fields(self) -> dict[str, str]:
        """Dạng phẳng chuỗi cho Redis Streams."""
        return {"event": json.dumps(_jsonable(asdict(self)), ensure_ascii=False)}

    @classmethod
    def from_fields(cls, fields: dict) -> "Envelope":
        raw = fields.get("event") or fields.get(b"event")
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return cls(**json.loads(raw))
