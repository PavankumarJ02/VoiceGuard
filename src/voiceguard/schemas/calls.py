"""Pydantic schemas for Phase 2 conversation, transcript, and audio ingestion."""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from voiceguard.models.enums import CallSourceType


class TranscriptSegmentInput(BaseModel):
    """Single speaker-labelled, timestamped transcript segment."""

    speaker: str = Field(..., min_length=1, max_length=64)
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)
    text: str = Field(..., min_length=1)

    @field_validator("speaker", "text")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be blank or whitespace-only.")
        return stripped

    @model_validator(mode="after")
    def _validate_time_range(self) -> "TranscriptSegmentInput":
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms must be greater than or equal to start_ms.")
        return self


class TranscriptPayload(BaseModel):
    """Transcript submission payload accepting plain text or structured segments."""

    language: str = Field(default="en", min_length=2, max_length=32)
    text: str | None = Field(default=None)
    segments: list[TranscriptSegmentInput] | None = Field(default=None)

    @field_validator("language")
    @classmethod
    def _normalize_language(cls, value: str) -> str:
        return value.strip()

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _require_content(self) -> "TranscriptPayload":
        has_text = bool(self.text)
        has_segments = bool(self.segments and len(self.segments) > 0)
        if not has_text and not has_segments:
            raise ValueError("Transcript must include non-empty text or at least one segment.")
        return self


class CallCreateRequest(BaseModel):
    """Request body for POST /api/v1/calls."""

    external_call_id: str = Field(..., min_length=1, max_length=255)
    agent_id: str = Field(..., min_length=1, max_length=128)
    conversation_timestamp: datetime
    source_type: CallSourceType
    customer_reference: str | None = Field(default=None, min_length=1, max_length=128)
    duration_seconds: float | None = Field(default=None, gt=0.0)
    language: str | None = Field(default="en", min_length=2, max_length=32)
    metadata: dict[str, Any] = Field(default_factory=dict)
    transcript: TranscriptPayload | None = None

    @field_validator("external_call_id", "agent_id")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be blank.")
        return stripped

    @field_validator("conversation_timestamp")
    @classmethod
    def _ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_source_and_transcript(self) -> "CallCreateRequest":
        if self.source_type == CallSourceType.TRANSCRIPT and self.transcript is None:
            raise ValueError("transcript is required when source_type is 'transcript'.")
        if self.source_type == CallSourceType.AUDIO_PENDING and self.transcript is not None:
            raise ValueError("transcript must not be provided when source_type is 'audio_pending'.")
        return self


class CallIngestResponse(BaseModel):
    """Response for POST /api/v1/calls."""

    call_id: uuid.UUID
    external_call_id: str
    status: str
    source_type: str
    trace_id: str
    job_id: uuid.UUID | None = None
    job_status: str | None = None
    idempotent_replay: bool = False


class TranscriptAttachResponse(BaseModel):
    """Response for POST /api/v1/calls/{call_id}/transcript."""

    call_id: uuid.UUID
    transcript_id: uuid.UUID
    content_hash: str
    status: str
    job_id: uuid.UUID
    job_status: str
    idempotent_replay: bool = False


class AudioUploadResponse(BaseModel):
    """Response for POST /api/v1/calls/{call_id}/audio."""

    call_id: uuid.UUID
    asset_id: uuid.UUID
    checksum_sha256: str
    media_type: str
    size_bytes: int
    status: str
    job_id: uuid.UUID
    job_status: str
    idempotent_replay: bool = False


class CallStatusResponse(BaseModel):
    """Safe status projection for GET /api/v1/calls/{call_id} (no raw transcript/audio)."""

    call_id: uuid.UUID
    external_call_id: str
    agent_id: str
    source_type: str
    status: str
    conversation_timestamp: datetime
    trace_id: str
    has_transcript: bool
    has_audio: bool
    latest_job_id: uuid.UUID | None = None
    latest_job_status: str | None = None
    created_at: datetime
    updated_at: datetime
