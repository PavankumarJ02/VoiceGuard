"""Operational job inspection and CAS-guarded retry recovery service."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings
from voiceguard.core.metrics import increment_job_retry
from voiceguard.models.enums import AuditEventType, JobStatus
from voiceguard.models.foundation import AuditLog, Call, ProcessingJob
from voiceguard.schemas.jobs import JobRetryResponse, ProcessingJobResponse
from voiceguard.worker.tasks import JobDispatcher, dispatch_single_job


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _to_job_response(job: ProcessingJob) -> ProcessingJobResponse:
    return ProcessingJobResponse(
        id=job.id,
        call_id=job.call_id,
        job_type=job.job_type,
        idempotency_key=job.idempotency_key,
        status=job.status,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        retry_count=job.retry_count,
        last_retried_by=job.last_retried_by,
        last_retried_at=job.last_retried_at,
        queue_task_id=job.queue_task_id,
        error_code=job.error_code,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        updated_at=job.updated_at,
    )


def list_jobs(
    session: Session,
    settings: Settings,
    *,
    status_filter: str | None = None,
    job_type: str | None = None,
    call_id: uuid.UUID | None = None,
    retryable_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[ProcessingJobResponse]:
    """List ProcessingJob records with optional failed/recoverable filtering."""
    stmt = select(ProcessingJob)
    if status_filter is not None:
        stmt = stmt.where(ProcessingJob.status == status_filter)
    if job_type is not None:
        stmt = stmt.where(ProcessingJob.job_type == job_type)
    if call_id is not None:
        stmt = stmt.where(ProcessingJob.call_id == call_id)
    if retryable_only:
        stale_cutoff = _utcnow() - timedelta(seconds=settings.stale_pending_dispatch_seconds)
        stmt = stmt.where(
            or_(
                ProcessingJob.status.in_([JobStatus.ENQUEUE_FAILED.value, JobStatus.FAILED.value]),
                (ProcessingJob.status == JobStatus.PENDING_DISPATCH.value)
                & (ProcessingJob.created_at <= stale_cutoff),
            )
        )

    stmt = (
        stmt.order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.asc())
        .limit(limit)
        .offset(offset)
    )
    jobs = list(session.scalars(stmt).all())
    return [_to_job_response(j) for j in jobs]


def retry_job(
    session: Session,
    job_id: uuid.UUID,
    actor: str,
    trace_id: str,
    settings: Settings,
    dispatcher: JobDispatcher,
) -> JobRetryResponse:
    """Safely retry a failed, enqueue_failed, or stale pending_dispatch job via CAS."""
    job = session.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    call = session.get(Call, job.call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent call not found.")

    now = _utcnow()
    stale_cutoff = now - timedelta(seconds=settings.stale_pending_dispatch_seconds)
    previous_status = job.status

    if previous_status in (JobStatus.ENQUEUE_FAILED.value, JobStatus.FAILED.value):
        eligible = True
    elif previous_status == JobStatus.PENDING_DISPATCH.value:
        created_at = job.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        eligible = created_at <= stale_cutoff
    else:
        eligible = False

    if not eligible:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job in status '{previous_status}' is not eligible for retry.",
        )

    cas_stmt = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job.id,
            ProcessingJob.status == previous_status,
        )
        .values(
            status=JobStatus.PENDING_DISPATCH.value,
            retry_count=ProcessingJob.retry_count + 1,
            last_retried_by=actor,
            last_retried_at=now,
            queue_task_id=None,
            max_attempts=ProcessingJob.max_attempts + 1,
        )
    )
    cas_res = session.execute(cas_stmt)
    if cas_res.rowcount != 1:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent retry already claimed this job.",
        )

    # Preserve prior error metadata and record explicit retry audit event before dispatch.
    session.add(
        AuditLog(
            call_id=call.id,
            processing_job_id=job.id,
            entity_type="processing_job",
            entity_id=job.id,
            trace_id=trace_id,
            event_type=AuditEventType.JOB_RETRY_REQUESTED.value,
            actor=actor,
            payload_json={
                "job_id": str(job.id),
                "previous_status": previous_status,
                "previous_error_code": job.error_code,
                "attempts": job.attempts,
            },
        )
    )
    session.commit()
    session.refresh(job)
    increment_job_retry({"job_type": job.job_type})

    dispatched = dispatch_single_job(session, call, job, dispatcher)
    if dispatched:
        session.add(
            AuditLog(
                call_id=call.id,
                processing_job_id=job.id,
                entity_type="processing_job",
                entity_id=job.id,
                trace_id=trace_id,
                event_type=AuditEventType.JOB_RETRY_DISPATCHED.value,
                actor=actor,
                payload_json={
                    "job_id": str(job.id),
                    "queue_task_id": job.queue_task_id,
                    "retry_count": job.retry_count,
                },
            )
        )
        session.commit()
        session.refresh(job)
        return JobRetryResponse(
            job=_to_job_response(job),
            dispatched=True,
            message="Job retry dispatched.",
        )

    session.add(
        AuditLog(
            call_id=call.id,
            processing_job_id=job.id,
            entity_type="processing_job",
            entity_id=job.id,
            trace_id=trace_id,
            event_type=AuditEventType.JOB_RETRY_FAILED.value,
            actor=actor,
            payload_json={
                "job_id": str(job.id),
                "error_code": job.error_code,
                "retry_count": job.retry_count,
            },
        )
    )
    session.commit()
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "message": "Job retry dispatch failed; job remains recoverable.",
            "job_id": str(job.id),
            "status": job.status,
        },
    )
