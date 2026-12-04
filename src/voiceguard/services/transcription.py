"""Configurable audio transcription provider interface and validation."""

import json
from enum import StrEnum
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from voiceguard.core.config import Settings
from voiceguard.schemas.calls import TranscriptSegmentInput


class TranscriptionExecutionStatus(StrEnum):
    """Execution status of a transcription provider call."""

    SUCCEEDED = "succeeded"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    INVALID_OUTPUT = "invalid_output"
    ERROR = "error"


class TranscriptionOutputSchema(BaseModel):
    """Validated structured transcript output returned by transcription providers."""

    language: str = Field(default="en", min_length=2, max_length=32)
    segments: list[TranscriptSegmentInput] = Field(..., min_length=1)

    @field_validator("language")
    @classmethod
    def _strip_language(cls, value: str) -> str:
        return value.strip()


class TranscriptionProviderResponse(BaseModel):
    """Normalized response from any TranscriptionProvider."""

    status: TranscriptionExecutionStatus
    provider: str
    model: str
    output: TranscriptionOutputSchema | None = None
    error_detail: str | None = None


class TranscriptionProvider(Protocol):
    """Interface for audio-to-transcript providers."""

    provider_name: str
    model_name: str

    def transcribe(
        self,
        audio_bytes: bytes,
        media_type: str,
        language: str | None,
        timeout_seconds: float,
    ) -> TranscriptionProviderResponse:
        """Transcribe audio bytes into structured speaker/timestamped segments."""


def validate_transcription_output(
    raw_payload: dict[str, Any],
    settings: Settings,
) -> tuple[TranscriptionOutputSchema | None, str | None]:
    """Validate structured transcript output against schema, language, and size limits."""
    try:
        output = TranscriptionOutputSchema.model_validate(raw_payload)
    except (ValidationError, TypeError) as exc:
        return None, f"Invalid transcription output: {type(exc).__name__}"

    if output.language.lower() not in settings.allowed_languages_set:
        return None, f"Unsupported transcription language '{output.language}'."

    if len(output.segments) > settings.max_transcript_segments:
        return None, "Transcription exceeds maximum segment count."

    serialized_bytes = len(json.dumps(output.model_dump(), ensure_ascii=False).encode("utf-8"))
    if serialized_bytes > settings.max_transcript_bytes:
        return None, "Transcription output exceeds maximum transcript byte limit."

    return output, None


class DisabledTranscriptionProvider:
    """Default provider when no live transcription credentials/endpoint are configured."""

    def __init__(self) -> None:
        self.provider_name = "disabled"
        self.model_name = "none"

    def transcribe(
        self,
        audio_bytes: bytes,
        media_type: str,
        language: str | None,
        timeout_seconds: float,
    ) -> TranscriptionProviderResponse:
        return TranscriptionProviderResponse(
            status=TranscriptionExecutionStatus.UNAVAILABLE,
            provider=self.provider_name,
            model=self.model_name,
            error_detail="No live transcription provider is configured.",
        )


class OpenAIWhisperCompatibleProvider:
    """OpenAI-Whisper-compatible multipart audio transcription provider."""

    def __init__(self, api_url: str, api_key: str, model_name: str, settings: Settings) -> None:
        self.provider_name = "openai_compatible"
        self.api_url = api_url
        self.api_key = api_key
        self.model_name = model_name
        self._settings = settings

    def transcribe(
        self,
        audio_bytes: bytes,
        media_type: str,
        language: str | None,
        timeout_seconds: float,
    ) -> TranscriptionProviderResponse:
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                data: dict[str, Any] = {
                    "model": self.model_name,
                    "response_format": "verbose_json",
                }
                if language:
                    data["language"] = language
                resp = client.post(
                    self.api_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    data=data,
                    files={"file": ("audio", audio_bytes, media_type)},
                )
                resp.raise_for_status()
                payload = resp.json()
        except httpx.TimeoutException:
            return TranscriptionProviderResponse(
                status=TranscriptionExecutionStatus.TIMEOUT,
                provider=self.provider_name,
                model=self.model_name,
                error_detail="Transcription provider request timed out.",
            )
        except Exception as exc:
            return TranscriptionProviderResponse(
                status=TranscriptionExecutionStatus.ERROR,
                provider=self.provider_name,
                model=self.model_name,
                error_detail=f"Transcription provider error: {type(exc).__name__}",
            )

        raw_segments = payload.get("segments")
        if isinstance(raw_segments, list) and raw_segments:
            segments_data = [
                {
                    "speaker": str(s.get("speaker") or "unknown"),
                    "start_ms": int(float(s.get("start", 0.0)) * 1000),
                    "end_ms": int(float(s.get("end", 0.0)) * 1000),
                    "text": str(s.get("text", "")).strip(),
                }
                for s in raw_segments
            ]
        elif isinstance(payload.get("text"), str) and payload["text"].strip():
            segments_data = [
                {
                    "speaker": "unknown",
                    "start_ms": 0,
                    "end_ms": 0,
                    "text": payload["text"].strip(),
                }
            ]
        else:
            segments_data = []

        validated, err = validate_transcription_output(
            {
                "language": str(payload.get("language") or language or "en"),
                "segments": segments_data,
            },
            self._settings,
        )
        if validated is None:
            return TranscriptionProviderResponse(
                status=TranscriptionExecutionStatus.INVALID_OUTPUT,
                provider=self.provider_name,
                model=self.model_name,
                error_detail=err,
            )

        return TranscriptionProviderResponse(
            status=TranscriptionExecutionStatus.SUCCEEDED,
            provider=self.provider_name,
            model=self.model_name,
            output=validated,
        )


def get_transcription_provider(settings: Settings) -> TranscriptionProvider:
    """Instantiate configured transcription provider without faking transcripts."""
    if (
        settings.transcription_provider == "openai_compatible"
        and settings.transcription_api_url
        and settings.transcription_api_key
    ):
        return OpenAIWhisperCompatibleProvider(
            api_url=settings.transcription_api_url,
            api_key=settings.transcription_api_key,
            model_name=settings.transcription_model,
            settings=settings,
        )
    return DisabledTranscriptionProvider()
