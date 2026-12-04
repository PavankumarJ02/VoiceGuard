"""Tests for durable outbox dispatch, crash recovery, and idempotent worker execution."""

import uuid
from datetime import UTC, datetime

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import FakeJobDispatcher
from voiceguard.models.enums import AuditEventType, CallSourceType, CallStatus, JobStatus, JobType
from voiceguard.models.foundation import AuditLog, Call, ProcessingJob
from voiceguard.services.ingestion import compute_job_idempotency_key
from voiceguard.worker.tasks import dispatch_pending_jobs, execute_processing_job


def test_queue_failure_leaves_visible_recoverable_job_and_audit_event(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    fake_dispatcher.should_fail = True

    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-queue-fail-1"},
        json={
            "external_call_id": "call-queue-fail-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Hello world"},
        },
    )
    assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    detail = resp.json()["detail"]
    call_id = uuid.UUID(detail["call_id"])
    job_id = uuid.UUID(detail["job_id"])

    with db_session_factory() as session:
        call = session.get(Call, call_id)
        job = session.get(ProcessingJob, job_id)
        assert call is not None and call.status == CallStatus.ENQUEUE_FAILED.value
        assert job is not None and job.status == JobStatus.ENQUEUE_FAILED.value
        events = list(
            session.scalars(select(AuditLog.event_type).where(AuditLog.call_id == call_id)).all()
        )
        assert AuditEventType.JOB_ENQUEUE_FAILED.value in events

    # Now recover when broker comes back
    fake_dispatcher.should_fail = False
    with db_session_factory() as session:
        summary = dispatch_pending_jobs(session, fake_dispatcher)
        assert summary == {"scanned": 1, "dispatched": 1, "failed": 0}

        # Re-running recovery dispatcher does not duplicate logical jobs or re-dispatch
        summary_again = dispatch_pending_jobs(session, fake_dispatcher)
        assert summary_again == {"scanned": 0, "dispatched": 0, "failed": 0}

        jobs = list(session.scalars(select(ProcessingJob).where(ProcessingJob.call_id == call_id)))
        assert len(jobs) == 1
        assert jobs[0].status == JobStatus.ENQUEUED.value
        assert len(fake_dispatcher.dispatched) == 1


def test_committed_pending_dispatch_job_recovered_after_crash(
    db_session_factory: sessionmaker[Session],
) -> None:
    call_id = uuid.uuid4()
    job_id = uuid.uuid4()
    with db_session_factory() as session:
        session.add(
            Call(
                id=call_id,
                external_call_id="call-crash-gap-1",
                agent_id="agent-1",
                conversation_timestamp=datetime.now(UTC),
                source_type=CallSourceType.TRANSCRIPT.value,
                status=CallStatus.ACCEPTED.value,
                trace_id="trace-crash-1",
                request_fingerprint="fp-1",
            )
        )
        session.add(
            ProcessingJob(
                id=job_id,
                call_id=call_id,
                job_type=JobType.EVALUATION_PREP.value,
                idempotency_key=compute_job_idempotency_key(
                    call_id, JobType.EVALUATION_PREP, "hash-1"
                ),
                status=JobStatus.PENDING_DISPATCH.value,
                max_attempts=3,
            )
        )
        session.commit()

    dispatcher = FakeJobDispatcher()
    with db_session_factory() as session:
        res = dispatch_pending_jobs(session, dispatcher)
        assert res == {"scanned": 1, "dispatched": 1, "failed": 0}
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        assert job.status == JobStatus.ENQUEUED.value
        assert job.queue_task_id is not None


def test_duplicate_worker_delivery_is_idempotent(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-worker-1"},
        json={
            "external_call_id": "call-worker-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Customer confirmed address."},
        },
    )
    job_id = uuid.UUID(resp.json()["job_id"])
    call_id = uuid.UUID(resp.json()["call_id"])

    first_run = execute_processing_job(job_id=job_id, session_factory=db_session_factory)
    assert first_run["status"] == "completed"

    second_run = execute_processing_job(job_id=job_id, session_factory=db_session_factory)
    assert second_run["status"] == "already_completed"

    with db_session_factory() as session:
        completed_events = list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.call_id == call_id,
                    AuditLog.event_type == AuditEventType.JOB_COMPLETED.value,
                )
            ).all()
        )
        assert len(completed_events) == 1
