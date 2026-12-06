"""Tests for durable outbox dispatch, crash recovery, and idempotent worker execution."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import FakeJobDispatcher
from voiceguard.models.enums import AuditEventType, CallSourceType, CallStatus, JobStatus, JobType
from voiceguard.models.foundation import AuditLog, Call, ProcessingJob
from voiceguard.services.ingestion import compute_job_idempotency_key
from voiceguard.worker.celery_app import celery_app
from voiceguard.worker.tasks import (
    dispatch_pending_jobs,
    dispatch_single_job,
    execute_processing_job,
    process_ingestion_job,
)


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
                created_at=datetime.now(UTC) - timedelta(seconds=600),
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


def test_fresh_pending_dispatch_skipped_and_beat_schedule_configured(
    db_session_factory: sessionmaker[Session],
) -> None:
    schedule = celery_app.conf.beat_schedule or {}
    assert "recover-pending-jobs" in schedule
    assert schedule["recover-pending-jobs"]["task"] == "voiceguard.dispatch_pending_jobs"

    call_id = uuid.uuid4()
    fresh_job_id = uuid.uuid4()
    with db_session_factory() as session:
        session.add(
            Call(
                id=call_id,
                external_call_id="call-fresh-pending-1",
                agent_id="agent-1",
                conversation_timestamp=datetime.now(UTC),
                source_type=CallSourceType.TRANSCRIPT.value,
                status=CallStatus.ACCEPTED.value,
                trace_id="trace-fresh-1",
                request_fingerprint="fp-fresh-1",
            )
        )
        session.add(
            ProcessingJob(
                id=fresh_job_id,
                call_id=call_id,
                job_type=JobType.EVALUATION_PREP.value,
                idempotency_key=compute_job_idempotency_key(
                    call_id, JobType.EVALUATION_PREP, "hash-fresh-1"
                ),
                status=JobStatus.PENDING_DISPATCH.value,
                max_attempts=3,
                created_at=datetime.now(UTC),
            )
        )
        session.commit()

    dispatcher = FakeJobDispatcher()
    with db_session_factory() as session:
        res = dispatch_pending_jobs(session, dispatcher, stale_pending_seconds=300)
        assert res == {"scanned": 0, "dispatched": 0, "failed": 0}
        assert len(dispatcher.dispatched) == 0


def test_concurrent_dispatch_single_job_prevents_duplicate_enqueue(
    db_session_factory: sessionmaker[Session],
) -> None:
    call_id = uuid.uuid4()
    job_id = uuid.uuid4()
    with db_session_factory() as session:
        session.add(
            Call(
                id=call_id,
                external_call_id="call-conc-dispatch-1",
                agent_id="agent-1",
                conversation_timestamp=datetime.now(UTC),
                source_type=CallSourceType.TRANSCRIPT.value,
                status=CallStatus.ACCEPTED.value,
                trace_id="trace-conc-dispatch-1",
                request_fingerprint="fp-conc-dispatch-1",
            )
        )
        session.add(
            ProcessingJob(
                id=job_id,
                call_id=call_id,
                job_type=JobType.EVALUATION_PREP.value,
                idempotency_key=compute_job_idempotency_key(
                    call_id, JobType.EVALUATION_PREP, "hash-conc-1"
                ),
                status=JobStatus.PENDING_DISPATCH.value,
                max_attempts=3,
            )
        )
        session.commit()

    dispatcher = FakeJobDispatcher()

    def _run(_idx: int) -> bool:
        with db_session_factory() as s:
            c = s.get(Call, call_id)
            j = s.get(ProcessingJob, job_id)
            assert c is not None and j is not None
            return dispatch_single_job(s, c, j, dispatcher)

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(_run, range(4)))

    assert all(outcomes)
    assert len(dispatcher.dispatched) == 1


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


def test_worker_cas_claim_blocks_running_and_concurrent_duplicate_execution(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-worker-cas-1"},
        json={
            "external_call_id": "call-worker-cas-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Hello, this call may be recorded."},
        },
    )
    job_id = uuid.UUID(resp.json()["job_id"])
    call_id = uuid.UUID(resp.json()["call_id"])

    # Simulate an active RUNNING claim on another worker
    with db_session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        job.status = JobStatus.RUNNING.value
        session.commit()

    blocked = execute_processing_job(job_id=job_id, session_factory=db_session_factory)
    assert blocked["status"] == "already_running"

    # Reset back to ENQUEUED and race 4 concurrent workers for the same job_id
    with db_session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        job.status = JobStatus.ENQUEUED.value
        session.commit()

    def _exec(_idx: int) -> str:
        return execute_processing_job(job_id=job_id, session_factory=db_session_factory)["status"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_exec, range(4)))

    assert results.count("completed") == 1
    assert all(r in ("completed", "already_running", "already_completed") for r in results)

    with db_session_factory() as session:
        started_events = list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.call_id == call_id,
                    AuditLog.event_type == AuditEventType.JOB_STARTED.value,
                )
            ).all()
        )
        assert len(started_events) == 1


def test_celery_retry_resets_running_job_to_enqueued(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-celery-retry-reset-1"},
        json={
            "external_call_id": "call-celery-retry-reset-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Hello retry test."},
        },
    )
    job_id = uuid.UUID(resp.json()["job_id"])

    def _boom(**_kwargs: object) -> dict[str, object]:
        with db_session_factory() as s:
            j = s.get(ProcessingJob, job_id)
            assert j is not None
            j.status = JobStatus.RUNNING.value
            s.commit()
        raise RuntimeError("transient worker error")

    class _RetryTriggered(Exception):
        pass

    with (
        patch("voiceguard.worker.tasks.get_session_factory", return_value=db_session_factory),
        patch("voiceguard.worker.tasks.execute_processing_job", side_effect=_boom),
        patch.object(process_ingestion_job, "retry", side_effect=_RetryTriggered()),
    ):
        with pytest.raises(_RetryTriggered):
            process_ingestion_job(str(job_id))

    with db_session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        assert job.status == JobStatus.ENQUEUED.value
        assert job.error_code == "RuntimeError"
