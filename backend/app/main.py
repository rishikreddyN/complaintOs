"""FastAPI application entry point."""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes.complaints import router as complaints_router
from app.routes.health import router as health_router
from app.routes.intelligence import router as intelligence_router
from app.routes.workflow import router as workflow_router

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="ComplaintOS API", version=settings.app_version)
logger = logging.getLogger(__name__)
ALLOWED_FRONTEND_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(ALLOWED_FRONTEND_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router)
app.include_router(complaints_router)
app.include_router(intelligence_router)
app.include_router(workflow_router)


@app.exception_handler(RequestValidationError)
async def request_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Log safe validation diagnostics without logging request contents."""
    body_type = type(exc.body).__name__
    safe_errors = [{key: value for key, value in error.items() if key not in {"input", "ctx"}} for error in exc.errors()]
    validation_model = "ComplaintRequest" if request.method == "POST" and request.url.path == "/complaints" else "unknown"
    logger.error(
        "workflow_stage=fastapi_request_validation path=%s method=%s input_type=%s validation_model=%s errors=%s",
        request.url.path,
        request.method,
        body_type,
        validation_model,
        safe_errors,
        exc_info=True,
    )
    return JSONResponse(status_code=422, content={"detail": safe_errors})


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "ComplaintOS API is running", "version": settings.app_version}
