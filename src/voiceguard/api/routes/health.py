"""Liveness and readiness endpoints."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from voiceguard.core.config import Settings, get_settings
from voiceguard.db.redis import check_redis_ready
from voiceguard.db.session import check_postgres_ready

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response payload."""

    status: str
    service: str
    version: str


class ReadinessChecks(BaseModel):
    """Per-dependency readiness status."""

    postgres: str
    redis: str


class ReadinessResponse(BaseModel):
    """Readiness response payload."""

    status: str
    checks: ReadinessChecks


def get_postgres_checker() -> Callable[[], bool]:
    """Return callable that checks PostgreSQL readiness."""
    return check_postgres_ready


def get_redis_checker() -> Callable[[], bool]:
    """Return callable that checks Redis readiness."""
    return check_redis_ready


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Liveness probe: verifies the API process is running."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get("/ready", response_model=ReadinessResponse)
def ready(
    response: Response,
    postgres_check: Annotated[Callable[[], bool], Depends(get_postgres_checker)],
    redis_check: Annotated[Callable[[], bool], Depends(get_redis_checker)],
) -> ReadinessResponse:
    """Readiness probe: verifies PostgreSQL and Redis connectivity."""
    pg_ok = postgres_check()
    redis_ok = redis_check()

    checks = ReadinessChecks(
        postgres="ok" if pg_ok else "unavailable",
        redis="ok" if redis_ok else "unavailable",
    )

    if pg_ok and redis_ok:
        response.status_code = status.HTTP_200_OK
        return ReadinessResponse(status="ready", checks=checks)

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="degraded", checks=checks)
