"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import auth, notifications, release, results, student, system, ws
from app.config import settings
from app.db import Base, check_database, engine
from app.logging_conf import configure_logging, get_logger
from app.monitoring.scheduler import scheduler
from app.timeutils import utcnow

configure_logging()
logger = get_logger("app.main")


def init_schema() -> None:
    """Create tables for local/dev runs. Production uses Alembic migrations."""
    import app.models  # noqa: F401  (register metadata before create_all)

    Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_encryption_key()
    if not settings.secret_key:
        raise RuntimeError("SECRET_KEY is not configured")
    if settings.database_url.startswith("sqlite"):
        init_schema()
    db_ok, db_error = check_database()
    logger.info("database check ok=%s dialect=%s", db_ok, "sqlite" if "sqlite" in settings.database_url else "postgresql")
    if not db_ok:
        logger.warning("database not reachable at startup: %s", db_error)
    if settings.is_production and ("localhost" in settings.app_origin or "127.0.0.1" in settings.app_origin):
        logger.warning(
            "APP_ORIGIN still points at %s; set it to the public https origin so "
            "cookies, push links and CORS target the deployed host",
            settings.app_origin,
        )
    if settings.monitor_enabled and db_ok:
        await scheduler.start()
    else:
        logger.warning("monitoring scheduler not started (monitor_enabled=%s, db_ok=%s)", settings.monitor_enabled, db_ok)
    yield
    await scheduler.stop()
    logger.info("application shutdown complete")


class SPAStaticFiles(StaticFiles):
    """Serve the built SPA, falling back to index.html for client-side routes.

    Without this a page reload on /dashboard or /history would 404 on the
    deployed host. API paths are never rewritten, so unknown endpoints still
    return a real 404 instead of the HTML shell.
    """

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not scope.get("path", "").startswith("/api/"):
                return await super().get_response("index.html", scope)
            raise


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Accept"],
        max_age=600,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "private, no-store")
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal error occurred. Reference the server logs."},
        )

    app.include_router(auth.router)
    app.include_router(release.router)
    app.include_router(student.router)
    app.include_router(results.router)
    app.include_router(notifications.router)
    app.include_router(system.router)
    app.include_router(ws.router)

    @app.get("/api/health", tags=["system"])
    def health() -> dict:
        db_ok, error = check_database()
        return {
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "database_error": error,
            "time": utcnow().isoformat(),
            "version": settings.version,
        }

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", SPAStaticFiles(directory=str(dist), html=True), name="frontend")
        logger.info("serving built frontend from %s", dist)

    return app


app = create_app()
