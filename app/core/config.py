"""Application configuration managed via Pydantic settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed runtime settings for VoiceGuard."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "VoiceGuard"
    app_env: str = "local"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"

    database_url: str = Field(
        default="postgresql+psycopg://voiceguard:voiceguard@localhost:5432/voiceguard",
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    otel_service_name: str = "voiceguard-api"
    otel_enabled: bool = True

    readiness_check_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
