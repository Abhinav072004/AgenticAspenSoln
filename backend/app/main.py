import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    account,
    admin,
    agents,
    analytics,
    auth,
    calculators,
    conversations,
    documents,
    industrial,
    meta,
    projects,
    research,
    simulation,
    sketch,
)
from app.core.config import get_settings
from app.services.llm import LLMError, LLMNotConfigured

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("aspen")

app = FastAPI(
    title="ASPEN.AI API",
    version="0.1.0",
    description="AI intelligence platform for chemical & process industries.",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    request.state.request_id = rid
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path != "/api/health":
        log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path, response.status_code, (time.perf_counter() - start) * 1000, rid)
    return response


@app.exception_handler(LLMNotConfigured)
async def llm_not_configured(_: Request, exc: LLMNotConfigured):
    return JSONResponse({"detail": exc.public_message, "code": "llm_not_configured"}, status_code=503)


@app.exception_handler(LLMError)
async def llm_error(_: Request, exc: LLMError):
    log.warning("llm error: %s", exc)
    return JSONResponse({"detail": exc.public_message, "code": "llm_error"}, status_code=502)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    msg = errors[0]["message"] if errors else "Invalid request"
    return JSONResponse({"detail": msg, "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):  # pragma: no cover - handled by FastAPI
        raise exc
    rid = getattr(request.state, "request_id", "")
    log.exception("unhandled error rid=%s", rid)
    return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)


for r in (meta.router, auth.router, projects.router, conversations.router, documents.router, research.router, calculators.router, analytics.router, industrial.router, simulation.router, sketch.router, agents.router, account.router, admin.router):
    app.include_router(r, prefix="/api")
