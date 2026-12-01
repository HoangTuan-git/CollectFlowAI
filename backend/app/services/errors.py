"""Lỗi nghiệp vụ; main.py ánh xạ sang HTTP {"detail": "..."}.

D15: dùng CHUNG lớp lỗi với `collectflow_common.errors` — lỗi từ service khác (qua client HTTP) và lỗi của monolith là
một cây duy nhất, cùng một trình xử lý."""
from collectflow_common.errors import (Conflict, Forbidden, Invalid, NotFound, ServiceError, Unauthorized,  # noqa: F401
                                       Unavailable)
