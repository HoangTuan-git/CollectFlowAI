"""K10: bộ ba case + ledger + customer chạy TRONG TIẾN TRÌNH dùng SQLite bộ nhớ với StaticPool (MỘT kết nối chung cho mọi
luồng) + phiên SQLAlchemy dùng chung của bản giả ⇒ KHÔNG an toàn đa luồng. Trên cụm thật mỗi service là tiến trình riêng
(Postgres, nhận nhiều request đồng thời) nên không có giới hạn này.

`serialize(obj)` bọc client tới service khác: mỗi lời gọi giữ một khoá chung ⇒ phía "service" xử lý lần lượt (như một
server một worker), còn phía agent vẫn chạy tool đọc ở nhiều luồng thật (ContextVar, thứ tự, gộp vết… vẫn được kiểm)."""
from __future__ import annotations

import threading

LOCK = threading.RLock()


class Serialized:
    def __init__(self, impl):
        object.__setattr__(self, "_impl", impl)

    def __getattr__(self, name):
        val = getattr(self._impl, name)
        if not callable(val):
            return val

        def locked(*a, **k):
            with LOCK:
                return val(*a, **k)
        return locked

    def __setattr__(self, name, value):
        setattr(self._impl, name, value)


def serialize(impl):
    return impl if isinstance(impl, Serialized) else Serialized(impl)
