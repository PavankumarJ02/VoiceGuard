"""Tests for /health and /ready endpoints."""

from fastapi import status
from fastapi.testclient import TestClient

from voiceguard.api.routes.health import get_postgres_checker, get_redis_checker


def test_health_returns_ok(client: TestClient) -> None:
    """Liveness endpoint returns 200 OK with service metadata."""
    response = client.get("/health")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "status": "ok",
        "service": "VoiceGuard",
        "version": "0.1.0",
    }
    assert "X-Request-ID" in response.headers


def test_ready_returns_200_when_dependencies_healthy(client: TestClient) -> None:
    """Readiness endpoint returns 200 when both PostgreSQL and Redis are reachable."""
    client.app.dependency_overrides[get_postgres_checker] = lambda: (lambda: True)
    client.app.dependency_overrides[get_redis_checker] = lambda: (lambda: True)

    response = client.get("/ready")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "status": "ready",
        "checks": {
            "postgres": "ok",
            "redis": "ok",
        },
    }


def test_ready_returns_503_when_postgres_unavailable(client: TestClient) -> None:
    """Readiness endpoint returns 503 when PostgreSQL is unavailable."""
    client.app.dependency_overrides[get_postgres_checker] = lambda: (lambda: False)
    client.app.dependency_overrides[get_redis_checker] = lambda: (lambda: True)

    response = client.get("/ready")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "degraded",
        "checks": {
            "postgres": "unavailable",
            "redis": "ok",
        },
    }


def test_ready_returns_503_when_redis_unavailable(client: TestClient) -> None:
    """Readiness endpoint returns 503 when Redis is unavailable."""
    client.app.dependency_overrides[get_postgres_checker] = lambda: (lambda: True)
    client.app.dependency_overrides[get_redis_checker] = lambda: (lambda: False)

    response = client.get("/ready")

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "degraded",
        "checks": {
            "postgres": "ok",
            "redis": "unavailable",
        },
    }
