"""CollectFlow AI — FastAPI monolith."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes import admin, agent, auth, cases, documents, misc, payments, proposals
from app.services.errors import ServiceError

app = FastAPI(title="CollectFlow AI", version="0.1.0",
              description="Điều tra công nợ có kiểm soát: Rule Engine + phê duyệt + thanh toán mock.")

app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    msgs = "; ".join(f"{'.'.join(str(x) for x in e['loc'] if x not in ('body', 'query', 'path'))}: {e['msg']}" for e in exc.errors())
    return JSONResponse(status_code=422, content={"detail": f"Dữ liệu không hợp lệ: {msgs}"})


app.include_router(agent.router, prefix="/api")  # đăng ký TRƯỚC cases.router: thay route investigate 501 cũ
for r in (auth.router, admin.router, cases.router, documents.router, proposals.router, payments.router, misc.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["misc"])
def health():
    return {"status": "ok"}
