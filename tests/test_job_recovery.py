"""Tests for failed/stale job listing, CAS-guarded retries, & concurrency safety."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.conftest import FakeJobDispatcher
from voiceguard.models.enums import AuditEventType, JobStatus
from voiceguard.models.foundation import AuditLog, ProcessingJob


def _create_enqueue_failed_job(
    client: TestClient,
    auth_headers: dict[str, str],
    fake_dispatcher: FakeJobDispatcher,
    ext_id: str = "call-retry-1",
) -> tuple[uuid.UUID, uuid.UUID]:
    fake_dispatcher.should_fail = True
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": f"idem-{ext_id}"},
        json={
            "external_call_id": ext_id,
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Hello world"},
        },
    )
    assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    detail = resp.json()["detail"]
    fake_dispatcher.should_fail = False
    return uuid.UUID(detail["call_id"]), uuid.UUID(detail["job_id"])


def test_list_and_retry_failed_job_preserves_metadata_and_audit(
    client: TestClient,
    auth_headers: dict[str, str],
    system_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    call_id, job_id = _create_enqueue_failed_job(client, auth_headers, fake_dispatcher)

    jobs_resp = client.get(
        "/api/v1/jobs?retryable_only=true",
        headers=system_admin_headers,
    )
    assert jobs_resp.status_code == status.HTTP_200_OK
    assert len(jobs_resp.json()) == 1
    assert jobs_resp.json()[0]["id"] == str(job_id)

    retry_resp = client.post(
        f"/api/v1/jobs/{job_id}/retry",
        headers=system_admin_headers,
    )
    assert retry_resp.status_code == status.HTTP_200_OK
    body = retry_resp.json()
    assert body["dispatched"] is True
    assert body["job"]["status"] == JobStatus.ENQUEUED.value
    assert body["job"]["retry_count"] == 1
    assert body["job"]["attempts"] == 1
    assert body["job"]["last_retried_by"] == "system-admin"

    # Retrying an already enqueued job is rejected with 409 Conflict
    second = client.post(
        f"/api/v1/jobs/{job_id}/retry",
        headers=system_admin_headers,
    )
    assert second.status_code == status.HTTP_409_CONFLICT

    # No duplicate ProcessingJob rows and full audit trail preserved
    with db_session_factory() as session:
        jobs = list(session.scalars(select(ProcessingJob).where(ProcessingJob.call_id == call_id)))
        assert len(jobs) == 1
        events = list(
            session.scalars(
                select(AuditLog.event_type).where(AuditLog.processing_job_id == job_id)
            ).all()
        )
        assert AuditEventType.JOB_ENQUEUE_FAILED.value in events
        assert AuditEventType.JOB_RETRY_REQUESTED.value in events
        assert AuditEventType.JOB_RETRY_DISPATCHED.value in events


def test_stale_vs_fresh_pending_dispatch_retry_eligibility(
    client: TestClient,
    auth_headers: dict[str, str],
    system_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    _, job_id = _create_enqueue_failed_job(
        client, auth_headers, fake_dispatcher, ext_id="call-stale-1"
    )
    with db_session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        job.status = JobStatus.PENDING_DISPATCH.value
        job.created_at = datetime.now(UTC)  # fresh
        session.commit()

    fresh_retry = client.post(f"/api/v1/jobs/{job_id}/retry", headers=system_admin_headers)
    assert fresh_retry.status_code == status.HTTP_409_CONFLICT

    with db_session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        assert job is not None
        job.created_at = datetime.now(UTC) - timedelta(minutes=10)  # stale
        session.commit()

    stale_retry = client.post(f"/api/v1/jobs/{job_id}/retry", headers=system_admin_headers)
    assert stale_retry.status_code == status.HTTP_200_OK


def test_concurrent_job_retry_allows_only_one_dispatch(
    client: TestClient,
    auth_headers: dict[str, str],
    system_admin_headers: dict[str, str],
    fake_dispatcher: FakeJobDispatcher,
) -> None:
    _, job_id = _create_enqueue_failed_job(
        client, auth_headers, fake_dispatcher, ext_id="call-retry-race"
    )

    def _retry(_idx: int) -> int:
        return client.post(f"/api/v1/jobs/{job_id}/retry", headers=system_admin_headers).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(_retry, range(5)))

    assert codes.count(status.HTTP_200_OK) == 1
    assert codes.count(status.HTTP_409_CONFLICT) == 4
    assert len(fake_dispatcher.dispatched) == 1
