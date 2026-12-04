"""Pytest fixtures for VoiceGuard API, DB, storage, and worker tests."""

import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.api.routes.calls import get_audio_storage, get_job_dispatcher
from voiceguard.core.config import Settings, get_settings
from voiceguard.db.base import Base
from voiceguard.db.session import get_db
from voiceguard.main import create_app
from voiceguard.models import foundation  # noqa: F401
from voiceguard.services.storage import LocalAudioStorageBackend


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type: JSONB, _compiler: object, **_kw: object) -> str:
    return "JSON"


@compiles(UUID, "sqlite")
def _compile_uuid_sqlite(_type: UUID, _compiler: object, **_kw: object) -> str:
    return "CHAR(36)"


class FakeJobDispatcher:
    """In-memory JobDispatcher mock for unit, API, and failure-recovery tests."""

    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.dispatched: list[tuple[uuid.UUID, str, str]] = []

    def dispatch(self, job_id: uuid.UUID, job_type: str) -> str:
        if self.should_fail:
            raise ConnectionError("Simulated Redis/Celery broker outage")
        task_id = f"fake-task-{uuid.uuid4().hex[:12]}"
        self.dispatched.append((job_id, job_type, task_id))
        return task_id


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Isolated test settings with safe local limits and test API key."""
    return Settings(
        app_name="VoiceGuard",
        app_env="test",
        app_version="0.1.0",
        api_key="test-api-key-123456",
        system_admin_api_key="test-system-admin-key-123456",
        compliance_admin_api_key="test-compliance-admin-key-123456",
        compliance_reviewer_api_key="test-compliance-reviewer-key-123456",
        audio_storage_dir=str(tmp_path / "audio"),
        max_audio_bytes=1024 * 1024,
        max_transcript_bytes=4096,
        max_transcript_segments=50,
        otel_enabled=False,
    )


@pytest.fixture
def db_session_factory(tmp_path: Path) -> Generator[sessionmaker[Session], None, None]:
    """Thread-safe file-backed SQLite session factory for Phase 2 tests."""
    db_file = tmp_path / "test_voiceguard.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def fake_dispatcher() -> FakeJobDispatcher:
    """Provide a controllable FakeJobDispatcher."""
    return FakeJobDispatcher()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Valid ingestion client API-key header matching test_settings."""
    return {"X-API-Key": "test-api-key-123456"}


@pytest.fixture
def compliance_admin_headers() -> dict[str, str]:
    """Valid compliance_admin API-key header matching test_settings."""
    return {"X-API-Key": "test-compliance-admin-key-123456"}


@pytest.fixture
def compliance_reviewer_headers() -> dict[str, str]:
    """Valid compliance_reviewer API-key header matching test_settings."""
    return {"X-API-Key": "test-compliance-reviewer-key-123456"}


@pytest.fixture
def system_admin_headers() -> dict[str, str]:
    """Valid system_admin API-key header matching test_settings."""
    return {"X-API-Key": "test-system-admin-key-123456"}


@pytest.fixture
def client(
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to isolated SQLite DB, temp storage, and fake dispatcher."""
    storage = LocalAudioStorageBackend(test_settings.audio_storage_dir)
    app = create_app(settings=test_settings)

    def _override_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_job_dispatcher] = lambda: fake_dispatcher
    app.dependency_overrides[get_audio_storage] = lambda: storage

    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
