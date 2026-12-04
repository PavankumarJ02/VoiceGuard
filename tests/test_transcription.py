"""Integration, corruption, retry-recovery, & adversarial tests for Phase 6 transcription."""

import uuid
from pathlib import Path

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import FakeJobDispatcher
from tests.test_evaluation_pipeline import DeterministicMockLLMProvider
from voiceguard.core.config import Settings
from voiceguard.models.enums import (
    AuditEventType,
    CallStatus,
    EvaluationOutcome,
    JobStatus,
    JobType,
)
from voiceguard.models.foundation import AudioAsset, AuditLog, Call, ProcessingJob, Transcript
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.services.storage import LocalAudioStorageBackend
from voiceguard.services.transcription import (
    DisabledTranscriptionProvider,
    TranscriptionExecutionStatus,
    TranscriptionOutputSchema,
    TranscriptionProviderResponse,
    validate_transcription_output,
)
from voiceguard.worker.tasks import execute_processing_job


class DeterministicMockTranscriptionProvider:
    """Test-only deterministic transcription provider."""

    def __init__(self, response: TranscriptionProviderResponse | None = None) -> None:
        self.provider_name = "test_whisper_mock"
        self.model_name = "whisper-mock-v1"
        self.calls = 0
        self._response = response

    def transcribe(
        self,
        audio_bytes: bytes,
        media_type: str,
        language: str | None,
        timeout_seconds: float,
    ) -> TranscriptionProviderResponse:
        self.calls += 1
        if self._response is not None:
            return self._response
        return TranscriptionProviderResponse(
            status=TranscriptionExecutionStatus.SUCCEEDED,
            provider=self.provider_name,
            model=self.model_name,
            output=TranscriptionOutputSchema(
                language=language or "en",
                segments=[
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1200,
                        "text": "This call may be recorded. We offer a guaranteed return.",
                    }
                ],
            ),
        )


def _upload_audio_call(
    client: TestClient,
    auth_headers: dict[str, str],
    ext_id: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    create_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": f"idem-{ext_id}"},
        json={
            "external_call_id": ext_id,
            "agent_id": "agent-audio-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "audio_pending",
            "language": "en",
        },
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    call_id = uuid.UUID(create_resp.json()["call_id"])

    up_resp = client.post(
        f"/api/v1/calls/{call_id}/audio",
        headers=auth_headers,
        files={"file": ("sample.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
    )
    assert up_resp.status_code == status.HTTP_201_CREATED
    return call_id, uuid.UUID(up_resp.json()["job_id"])


def test_audio_upload_to_transcription_to_evaluation_end_to_end(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    call_id, trans_job_id = _upload_audio_call(client, auth_headers, "call-e2e-audio-1")

    storage = LocalAudioStorageBackend(test_settings.audio_storage_dir)
    mock_trans = DeterministicMockTranscriptionProvider()

    res1 = execute_processing_job(
        job_id=trans_job_id,
        session_factory=db_session_factory,
        transcription_provider=mock_trans,
        storage_backend=storage,
        dispatcher=fake_dispatcher,
    )
    assert res1["status"] == "completed"
    eval_job_id = uuid.UUID(res1["eval_job_id"])

    res2 = execute_processing_job(
        job_id=eval_job_id,
        session_factory=db_session_factory,
        llm_provider=DeterministicMockLLMProvider({}),
    )
    assert res2["status"] == "completed"
    assert res2["call_status"] == EvaluationOutcome.FLAGGED.value

    with db_session_factory() as session:
        transcript = session.scalar(select(Transcript).where(Transcript.call_id == call_id))
        assert transcript is not None
        assert transcript.provider_name == "test_whisper_mock"
        assert transcript.model_name == "whisper-mock-v1"
        call = session.get(Call, call_id)
        assert call is not None and call.aggregate_outcome == EvaluationOutcome.FLAGGED.value


def test_corrupted_stored_audio_rejected_before_provider_call(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    call_id, trans_job_id = _upload_audio_call(client, auth_headers, "call-corrupt-1")

    with db_session_factory() as session:
        asset = session.scalar(select(AudioAsset).where(AudioAsset.call_id == call_id))
        assert asset is not None
        storage_key = asset.storage_key

    # Corrupt stored audio bytes on disk
    corrupt_path = Path(test_settings.audio_storage_dir) / storage_key
    corrupt_path.write_bytes(b"TAMPERED_BYTES")

    storage = LocalAudioStorageBackend(test_settings.audio_storage_dir)
    mock_trans = DeterministicMockTranscriptionProvider()
    res = execute_processing_job(
        job_id=trans_job_id,
        session_factory=db_session_factory,
        transcription_provider=mock_trans,
        storage_backend=storage,
        dispatcher=fake_dispatcher,
    )
    assert res["status"] == "failed"
    assert mock_trans.calls == 0

    with db_session_factory() as session:
        job = session.get(ProcessingJob, trans_job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED.value
        assert job.error_code == "AudioChecksumMismatch"
        failed_audit = session.scalar(
            select(AuditLog).where(
                AuditLog.processing_job_id == trans_job_id,
                AuditLog.event_type == AuditEventType.JOB_FAILED.value,
            )
        )
        assert failed_audit is not None
        assert storage_key not in str(failed_audit.payload_json)


def test_transcription_failure_and_retry_restores_call_without_duplicates(
    client: TestClient,
    auth_headers: dict[str, str],
    system_admin_headers: dict[str, str],
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    call_id, trans_job_id = _upload_audio_call(client, auth_headers, "call-retry-trans-1")
    storage = LocalAudioStorageBackend(test_settings.audio_storage_dir)

    # First run with DisabledTranscriptionProvider -> visible failure
    fail_res = execute_processing_job(
        job_id=trans_job_id,
        session_factory=db_session_factory,
        transcription_provider=DisabledTranscriptionProvider(),
        storage_backend=storage,
        dispatcher=fake_dispatcher,
    )
    assert fail_res["status"] == "failed"

    with db_session_factory() as session:
        call = session.get(Call, call_id)
        assert call is not None and call.status == CallStatus.FAILED.value

    # Retry via Phase 4 protected endpoint
    retry_resp = client.post(
        f"/api/v1/jobs/{trans_job_id}/retry",
        headers=system_admin_headers,
    )
    assert retry_resp.status_code == status.HTTP_200_OK

    # Second run succeeds with real/mock transcription provider
    mock_trans = DeterministicMockTranscriptionProvider()
    ok_res = execute_processing_job(
        job_id=trans_job_id,
        session_factory=db_session_factory,
        transcription_provider=mock_trans,
        storage_backend=storage,
        dispatcher=fake_dispatcher,
    )
    assert ok_res["status"] == "completed"

    # Re-delivery of completed transcription job is idempotent
    dup_res = execute_processing_job(
        job_id=trans_job_id,
        session_factory=db_session_factory,
        transcription_provider=mock_trans,
        storage_backend=storage,
        dispatcher=fake_dispatcher,
    )
    assert dup_res["status"] == "already_completed"

    with db_session_factory() as session:
        call = session.get(Call, call_id)
        assert call is not None and call.status == CallStatus.QUEUED.value
        transcripts = list(
            session.scalars(select(Transcript).where(Transcript.call_id == call_id)).all()
        )
        assert len(transcripts) == 1
        eval_jobs = list(
            session.scalars(
                select(ProcessingJob).where(
                    ProcessingJob.call_id == call_id,
                    ProcessingJob.job_type == JobType.EVALUATION_PREP.value,
                )
            ).all()
        )
        assert len(eval_jobs) == 1
        events = list(
            session.scalars(select(AuditLog.event_type).where(AuditLog.call_id == call_id)).all()
        )
        assert AuditEventType.JOB_FAILED.value in events
        assert AuditEventType.JOB_RETRY_REQUESTED.value in events
        assert AuditEventType.JOB_RETRY_DISPATCHED.value in events


def test_oversized_or_unsupported_transcription_output_rejected(tmp_path: Path) -> None:
    settings = Settings(audio_storage_dir=str(tmp_path), max_transcript_bytes=300)
    out, err = validate_transcription_output(
        {
            "language": "fr",
            "segments": [{"speaker": "agent", "start_ms": 0, "end_ms": 100, "text": "Bonjour"}],
        },
        settings,
    )
    assert out is None and err is not None

    huge_out, huge_err = validate_transcription_output(
        {
            "language": "en",
            "segments": [{"speaker": "agent", "start_ms": 0, "end_ms": 100, "text": "A" * 500}],
        },
        settings,
    )
    assert huge_out is None and huge_err is not None
