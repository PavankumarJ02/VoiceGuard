"""FastAPI application factory and lifespan configuration."""

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from voiceguard.api.routes.audit import router as audit_router
from voiceguard.api.routes.calls import router as calls_router
from voiceguard.api.routes.dashboard import router as dashboard_router
from voiceguard.api.routes.health import router as health_router
from voiceguard.api.routes.jobs import router as jobs_router
from voiceguard.api.routes.policies import router as policies_router
from voiceguard.api.routes.violations import router as violations_router
from voiceguard.core.config import Settings, get_settings
from voiceguard.core.logging import configure_logging, configure_telemetry, get_logger
from voiceguard.core.metrics import (
    increment_http_error,
    increment_http_request,
    record_ingestion_latency,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging and telemetry without requiring optional future services."""
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    configure_telemetry(
        settings.otel_service_name,
        enabled=settings.otel_enabled,
        otlp_endpoint=settings.otel_exporter_otlp_endpoint,
    )

    logger = get_logger("voiceguard.main")
    logger.info(
        "application_startup",
        app_name=settings.app_name,
        app_env=settings.app_env,
        app_version=settings.app_version,
    )
    yield
    logger.info("application_shutdown", app_name=settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the VoiceGuard FastAPI application."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > resolved_settings.max_request_body_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request body exceeds maximum allowed size."},
                    )
            except ValueError:
                pass

        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        attrs = {
            "method": request.method,
            "route": request.url.path,
            "status_code": response.status_code,
        }
        increment_http_request(attrs)
        if response.status_code >= 500:
            increment_http_error(attrs)
        if request.url.path.startswith("/api/v1/calls") and request.method == "POST":
            record_ingestion_latency(elapsed_ms, attrs)
        response.headers["X-Request-ID"] = request_id
        return response

    app.include_router(health_router)
    app.include_router(calls_router)
    app.include_router(policies_router)
    app.include_router(audit_router)
    app.include_router(violations_router)
    app.include_router(jobs_router)
    app.include_router(dashboard_router)

    if resolved_settings.otel_enabled:
        FastAPIInstrumentor.instrument_app(app)

    return app


app = create_app()
