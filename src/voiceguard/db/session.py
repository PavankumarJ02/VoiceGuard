"""PostgreSQL engine and SQLAlchemy session management."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy Engine without connecting at import time."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Create and cache the SQLAlchemy sessionmaker."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a transactional database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_postgres_ready(timeout_seconds: float | None = None) -> bool:
    """Return True if PostgreSQL responds to a lightweight SELECT 1 probe."""
    settings = get_settings()
    timeout = timeout_seconds or settings.readiness_check_timeout_seconds
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"), execution_options={"timeout": timeout})
        return True
    except Exception:
        return False
