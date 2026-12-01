"""Khung tạo một service FastAPI đồng nhất: xử lý lỗi, request id, /health, luồng nền (outbox relay, consumer)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Iterable, Protocol

from fastapi import APIRouter, FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from collectflow_common.context import RequestContextMiddleware
from collectflow_common.errors import install_handlers


class Background(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...


def make_engine(url: str):
    if url.startswith("sqlite"):
        from sqlalchemy.pool import StaticPool

        kw = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url in ("sqlite://", "sqlite:///"):
            kw["poolclass"] = StaticPool
        return create_engine(url, **kw)
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_service_app(name: str, routers: Iterable[APIRouter], *, prefix: str = "/api",
                       background: Iterable[Background] | None = None, version: str = "0.1.0",
                       description: str = "") -> FastAPI:
    bg = list(background or [])

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        for b in bg:
            b.start()
        yield
        for b in reversed(bg):
            b.stop()

    app = FastAPI(title=f"CollectFlow {name}", version=version, description=description, lifespan=lifespan)
    app.add_middleware(RequestContextMiddleware)
    install_handlers(app)
    for r in routers:
        app.include_router(r, prefix=prefix)

    @app.get(f"{prefix}/health", tags=["misc"])
    def health():
        return {"status": "ok", "service": name}

    app.state.background = bg
    return app
