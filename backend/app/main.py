"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import auth as auth_router
from app.api.v1 import bookings as bookings_router
from app.api.v1 import companies as companies_router
from app.api.v1 import customer as customer_router
from app.api.v1 import customer_account as customer_account_router
from app.api.v1 import customer_services as customer_services_router
from app.api.v1 import customer_sms_auth as customer_sms_router
from app.api.v1 import deliveries as deliveries_router
from app.api.v1 import email_identity as email_identity_router
from app.api.v1 import image_edit as image_edit_router
from app.api.v1 import metadata_index as metadata_index_router
from app.api.v1 import metadata_overlay as metadata_overlay_router
from app.api.v1 import orders as orders_router
from app.api.v1 import password_initialization as password_initialization_router
from app.api.v1 import photo_annotation as photo_annotation_router
from app.api.v1 import photo_catalog as photo_catalog_router
from app.api.v1 import photo_edit_draft as photo_edit_draft_router
from app.api.v1 import photo_renditions as photo_renditions_router
from app.api.v1 import photo_metadata as photo_metadata_router
from app.api.v1 import photos as photos_router
from app.api.v1 import retouch as retouch_router
from app.api.v1 import selections as selections_router
from app.api.v1 import studio_storefront as studio_storefront_router
from app.api.v1 import todos as todos_router
from app.api.v1 import wechat_auth as wechat_auth_router
from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import (
    AppException,
    app_exception_handler,
    generic_exception_handler,
    database_exception_handler,
)
from app.core.logging import logger
from app.services.schema_readiness import REQUIRED_REVISION, schema_ready


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env == "staging":
        from app.core.staging import validate_staging
        validate_staging(settings)
    logger.info("Starting %s in %s mode", settings.app_name, settings.app_env)
    if not await run_in_threadpool(schema_ready, engine):
        logger.warning(
            "DAM schema not ready; review Alembic migrations to %s before serving DAM traffic",
            REQUIRED_REVISION,
        )
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    description="AI-driven photography booking and delivery platform",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.app_env == "staging" else "/docs",
    redoc_url=None if settings.app_env == "staging" else "/redoc",
    openapi_url=None if settings.app_env == "staging" else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Source-SHA256",
        "X-Render-Version",
        "X-Image-Width",
        "X-Image-Height",
        "X-Source-Width",
        "X-Source-Height",
    ],
)

app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
app.add_exception_handler(SQLAlchemyError, database_exception_handler)

if settings.app_env == "staging":
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "api", "testserver"])

    @app.middleware("http")
    async def staging_observability(request, call_next):
        import secrets
        import time
        started = time.monotonic()
        request_id = secrets.token_hex(16)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-LensFlow-Environment"] = "staging"
        route = request.scope.get("route")
        logger.info("S1_REQUEST", extra={"s1_event": {
            "request_id": request_id, "endpoint": getattr(route, "path", "unmatched"),
            "status": response.status_code, "duration_ms": round((time.monotonic() - started) * 1000, 2),
            "version": "0.1.0"}})
        return response


@app.middleware("http")
async def private_customer_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "private, no-store, max-age=0"
        response.headers["Vary"] = ", ".join(dict.fromkeys([
            *[v.strip() for v in response.headers.get("Vary", "").split(",") if v.strip()], "Authorization"
        ]))
    return response

app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(companies_router.router, prefix="/api/v1")
app.include_router(studio_storefront_router.router, prefix="/api/v1")
app.include_router(email_identity_router.router, prefix="/api/v1")
app.include_router(password_initialization_router.router, prefix="/api/v1")
app.include_router(wechat_auth_router.router, prefix="/api/v1")
app.include_router(bookings_router.router, prefix="/api/v1")
app.include_router(customer_router.router, prefix="/api/v1")
app.include_router(customer_account_router.router, prefix="/api/v1")
app.include_router(customer_services_router.router, prefix="/api/v1")
app.include_router(customer_sms_router.router, prefix="/api/v1")
app.include_router(orders_router.router, prefix="/api/v1")
app.include_router(photos_router.router, prefix="/api/v1")
app.include_router(photo_catalog_router.router, prefix="/api/v1")
app.include_router(photo_metadata_router.router, prefix="/api/v1")
app.include_router(metadata_index_router.router, prefix="/api/v1")
app.include_router(metadata_overlay_router.router, prefix="/api/v1")
app.include_router(photo_annotation_router.router, prefix="/api/v1")
app.include_router(image_edit_router.router, prefix="/api/v1")
app.include_router(photo_edit_draft_router.router, prefix="/api/v1")
app.include_router(photo_renditions_router.router, prefix="/api/v1")
app.include_router(selections_router.router, prefix="/api/v1")
app.include_router(retouch_router.router, prefix="/api/v1")
app.include_router(deliveries_router.router, prefix="/api/v1")
app.include_router(todos_router.router, prefix="/api/v1")


@app.get("/health", tags=["system"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "version": "0.1.0",
    }


@app.get("/", tags=["system"])
async def root():
    """Root endpoint redirect info."""
    return {
        "app": settings.app_name,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/ready", tags=["system"])
def readiness():
    if settings.app_env == "staging":
        from app.core.staging import storage_ready
        if not storage_ready(settings):
            return JSONResponse({"status": "not_ready", "code": "DEPENDENCY_NOT_READY"}, status_code=503)
    if schema_ready(engine):
        return {"status": "ready"}
    return JSONResponse(
        {
            "status": "not_ready",
            "code": "SCHEMA_NOT_READY",
            "required_revision": REQUIRED_REVISION,
            "action": "Review and apply Alembic migrations; startup never upgrades schema",
        },
        status_code=503,
    )
