"""Lỗi nghiệp vụ dùng chung; `install_handlers` ánh xạ sang HTTP {"detail": "..."} (giữ đúng định dạng của monolith)."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ServiceError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail
        self.payload: dict = {}


class Unauthorized(ServiceError):
    status_code = 401


class Forbidden(ServiceError):
    status_code = 403


class NotFound(ServiceError):
    status_code = 404


class Conflict(ServiceError):
    status_code = 409


class Invalid(ServiceError):
    status_code = 422


class Unavailable(ServiceError):
    """Service phụ thuộc không trả lời được. KHÔNG được thay bằng giá trị mặc định (docs/08 §3)."""
    status_code = 503


BY_STATUS: dict[int, type[ServiceError]] = {401: Unauthorized, 403: Forbidden, 404: NotFound, 409: Conflict,
                                            422: Invalid, 503: Unavailable}


def from_status(status: int, detail: str) -> ServiceError:
    cls = BY_STATUS.get(status)
    if cls is None:
        cls = Unavailable if status >= 500 else ServiceError
    err = cls(detail)
    if cls is ServiceError:
        err.status_code = status
    return err


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def _service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        msgs = "; ".join(f"{'.'.join(str(x) for x in e['loc'] if x not in ('body', 'query', 'path'))}: {e['msg']}"
                         for e in exc.errors())
        return JSONResponse(status_code=422, content={"detail": f"Dữ liệu không hợp lệ: {msgs}"})
