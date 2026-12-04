"""API and invariant tests for /api/v1/calls endpoints."""

import uuid

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import FakeJobDispatcher
from voiceguard.models.enums import AuditEventType, CallStatus, JobStatus
from voiceguard.models.foundation import AudioAsset, AuditLog, Call, ProcessingJob, Transcript


def _valid_transcript_call_payload(external_id: str = "call-001") -> dict:
    return {
        "external_call_id": external_id,
        "agent_id": "agent-alpha",
        "conversation_timestamp": "2026-12-04T10:00:00Z",
        "source_type": "transcript",
        "customer_reference": "cust-anon-991",
        "language": "en",
        "transcript": {
            "language": "en",
            "segments": [
                {
                    "speaker": "agent",
                    "start_ms": 0,
                    "end_ms": 1200,
                    "text": "Hello, how can I help?",
                },
                {"speaker": "customer", "start_ms": 1300, "end_ms": 2400, "text": "Check balance."},
            ],
        },
    }


def test_ingest_transcript_call_success_and_audit_trail(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-001"},
        json=_valid_transcript_call_payload("call-001"),
    )
    assert resp.status_code == status.HTTP_201_CREATED
    body = resp.json()
    assert body["status"] == CallStatus.QUEUED.value
    assert body["job_status"] == JobStatus.ENQUEUED.value
    assert body["idempotent_replay"] is False
    assert len(fake_dispatcher.dispatched) == 1

    call_id = uuid.UUID(body["call_id"])
    with db_session_factory() as session:
        call = session.get(Call, call_id)
        assert call is not None
        events = list(
            session.scalars(select(AuditLog.event_type).where(AuditLog.call_id == call_id)).all()
        )
        assert AuditEventType.CALL_ACCEPTED.value in events
        assert AuditEventType.TRANSCRIPT_ATTACHED.value in events
        assert AuditEventType.JOB_CREATED.value in events
        assert AuditEventType.JOB_ENQUEUED.value in events


def test_ingest_call_exact_retry_is_idempotent_and_conflict_rejected(
    client: TestClient,
    auth_headers: dict[str, str],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    payload = _valid_transcript_call_payload("call-idem-1")
    first = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-key-1"},
        json=payload,
    )
    assert first.status_code == status.HTTP_201_CREATED

    retry = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-key-1"},
        json=payload,
    )
    assert retry.status_code == status.HTTP_200_OK
    assert retry.json()["call_id"] == first.json()["call_id"]
    assert retry.json()["idempotent_replay"] is True
    assert len(fake_dispatcher.dispatched) == 1

    modified = {**payload, "agent_id": "agent-beta"}
    conflict = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-key-1"},
        json=modified,
    )
    assert conflict.status_code == status.HTTP_409_CONFLICT
    assert len(fake_dispatcher.dispatched) == 1


def test_attach_transcript_idempotent_and_conflict_rules(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    create_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-audio-pending-1"},
        json={
            "external_call_id": "call-audio-1",
            "agent_id": "agent-alpha",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "audio_pending",
        },
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    call_id = create_resp.json()["call_id"]

    # Attach audio first
    audio_resp = client.post(
        f"/api/v1/calls/{call_id}/audio",
        headers=auth_headers,
        files={"file": ("recording.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
    )
    assert audio_resp.status_code == status.HTTP_201_CREATED
    assert audio_resp.json()["status"] == CallStatus.PENDING_TRANSCRIPTION.value

    # Attaching a transcript later to a call that already has audio is valid
    transcript_body = {"language": "en", "text": "Agent greeted customer."}
    t1 = client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=auth_headers,
        json=transcript_body,
    )
    assert t1.status_code == status.HTTP_201_CREATED
    assert t1.json()["idempotent_replay"] is False

    # Identical transcript replay is idempotent
    t2 = client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=auth_headers,
        json=transcript_body,
    )
    assert t2.status_code == status.HTTP_200_OK
    assert t2.json()["idempotent_replay"] is True

    # Conflicting transcript replacement is rejected
    t3 = client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=auth_headers,
        json={"language": "en", "text": "Different tampered transcript."},
    )
    assert t3.status_code == status.HTTP_409_CONFLICT


def test_get_call_status_hides_raw_transcript_and_audio(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-status-1"},
        json=_valid_transcript_call_payload("call-status-1"),
    )
    call_id = resp.json()["call_id"]

    status_resp = client.get(f"/api/v1/calls/{call_id}", headers=auth_headers)
    assert status_resp.status_code == status.HTTP_200_OK
    data = status_resp.json()
    assert data["has_transcript"] is True
    assert data["has_audio"] is False
    assert "transcript" not in data
    assert "segments_json" not in data
    assert "customer_reference" not in data


def test_invalid_input_never_enters_queue(
    client: TestClient,
    auth_headers: dict[str, str],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    bad_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-bad-1"},
        json={
            "external_call_id": "call-bad-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "   "},
        },
    )
    assert bad_resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    assert len(fake_dispatcher.dispatched) == 0


def test_audio_upload_does_not_store_raw_bytes_in_db(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    create_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-audio-2"},
        json={
            "external_call_id": "call-audio-2",
            "agent_id": "agent-alpha",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "audio_pending",
        },
    )
    call_id = uuid.UUID(create_resp.json()["call_id"])
    up_resp = client.post(
        f"/api/v1/calls/{call_id}/audio",
        headers=auth_headers,
        files={"file": ("sample.wav", b"RIFF1234WAVE", "audio/wav")},
    )
    assert up_resp.status_code == status.HTTP_201_CREATED

    with db_session_factory() as session:
        asset = session.scalar(select(AudioAsset).where(AudioAsset.call_id == call_id))
        assert asset is not None
        assert asset.storage_backend == "local_fs"
        assert asset.size_bytes == 12
        assert session.scalar(select(Transcript).where(Transcript.call_id == call_id)) is None
        job = session.scalar(select(ProcessingJob).where(ProcessingJob.call_id == call_id))
        assert job is not None
        assert job.status == JobStatus.ENQUEUED.value
