"""Application configuration managed via Pydantic settings."""

from functools import lru_cache

from pydantic import Field, field_validator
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

    # Security: API_KEY is for ingestion client; role-specific keys must be set via env.
    api_key: str = Field(default="dev-voiceguard-api-key-change-me", min_length=8)
    system_admin_api_key: str | None = Field(default=None, min_length=8)
    compliance_admin_api_key: str | None = Field(default=None, min_length=8)
    compliance_reviewer_api_key: str | None = Field(default=None, min_length=8)

    stale_pending_dispatch_seconds: int = Field(default=300, ge=1, le=86400)
    max_review_comment_chars: int = Field(default=2000, ge=100, le=10000)

    database_url: str = Field(
        default="postgresql+psycopg://voiceguard:voiceguard@localhost:5432/voiceguard",
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/1")
    celery_queue_name: str = Field(default="celery", min_length=1)
    celery_max_retries: int = Field(default=3, ge=0, le=20)
    celery_retry_backoff_seconds: int = Field(default=5, ge=1, le=300)

    audio_storage_dir: str = Field(default="./storage/audio")
    max_request_body_bytes: int = Field(default=26_214_400, ge=1024)
    max_audio_bytes: int = Field(default=26_214_400, ge=1024)
    max_transcript_bytes: int = Field(default=1_048_576, ge=256)
    max_transcript_segments: int = Field(default=5000, ge=1)

    allowed_languages: str = "en,en-US,en-GB,hi,hi-IN"
    allowed_audio_extensions: str = ".wav,.mp3,.m4a,.ogg,.flac,.webm"
    allowed_audio_mime_types: str = (
        "audio/wav,audio/x-wav,audio/wave,audio/mpeg,audio/mp3,"
        "audio/mp4,audio/m4a,audio/ogg,audio/flac,audio/webm"
    )

    llm_provider: str = "disabled"
    llm_model: str = "none"
    llm_prompt_version: str = "v1"
    llm_api_url: str | None = None
    llm_api_key: str | None = None
    llm_timeout_seconds: float = Field(default=10.0, gt=0.1, le=120.0)
    llm_confidence_threshold: float = Field(default=0.75, ge=0.0, le=1.0)

    transcription_provider: str = "disabled"
    transcription_model: str = "none"
    transcription_api_url: str | None = None
    transcription_api_key: str | None = None
    transcription_timeout_seconds: float = Field(default=30.0, gt=0.1, le=300.0)

    otel_service_name: str = "voiceguard-api"
    otel_enabled: bool = True
    otel_exporter_otlp_endpoint: str | None = None

    readiness_check_timeout_seconds: float = Field(default=2.0, gt=0.0, le=30.0)

    @field_validator(
        "system_admin_api_key",
        "compliance_admin_api_key",
        "compliance_reviewer_api_key",
        "llm_api_url",
        "llm_api_key",
        "transcription_api_url",
        "transcription_api_key",
        "otel_exporter_otlp_endpoint",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def allowed_languages_set(self) -> set[str]:
        """Normalized set of allowed language codes."""
        return {item.strip().lower() for item in self.allowed_languages.split(",") if item.strip()}

    @property
    def allowed_audio_extensions_set(self) -> set[str]:
        """Normalized set of allowed lowercase file extensions."""
        return {
            item.strip().lower()
            for item in self.allowed_audio_extensions.split(",")
            if item.strip()
        }

    @property
    def allowed_audio_mime_types_set(self) -> set[str]:
        """Normalized set of allowed lowercase MIME types."""
        return {
            item.strip().lower()
            for item in self.allowed_audio_mime_types.split(",")
            if item.strip()
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
