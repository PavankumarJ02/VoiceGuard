"""FastAPI application factory and lifespan configuration."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, configure_telemetry, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging and telemetry without requiring optional future services."""
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    configure_telemetry(settings.otel_service_name, enabled=settings.otel_enabled)

    logger = get_logger("app.main")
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
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    app.include_router(health_router)

    if resolved_settings.otel_enabled:
        FastAPIInstrumentor.instrument_app(app)

    return app


app = create_app()
