"""Pytest fixtures for VoiceGuard API tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without requiring live DB/Redis."""
    return Settings(
        app_name="VoiceGuard",
        app_env="test",
        app_version="0.1.0",
        otel_enabled=False,
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient with clean dependency overrides."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
