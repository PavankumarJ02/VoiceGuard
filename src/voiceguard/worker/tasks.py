"""Durable job dispatch, recovery, and idempotent Phase 2 worker tasks.

Delivery semantics:
    VoiceGuard uses a transactional outbox pattern (ProcessingJob initialized as
    ``pending_dispatch`` in the same transaction as Call/AuditLog) followed by
    post-commit dispatch and ``dispatch_pending_jobs`` recovery. This provides
    at-least-once delivery; worker execution must therefore remain idempotent.
"""

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.core.config import get_settings
from voiceguard.core.logging import get_logger
from voiceguard.core.metrics import (
    increment_job_failure,
    record_queue_wait,
    record_transcription_latency,
)
from voiceguard.db.session import get_session_factory
from voiceguard.models.enums import AuditEventType, CallStatus, JobStatus, JobType
from voiceguard.models.foundation import AudioAsset, AuditLog, Call, ProcessingJob, Transcript
from voiceguard.services.evaluation_pipeline import EvaluationPipelineService
from voiceguard.services.llm_evaluator import LLMEvaluatorProvider
from voiceguard.services.storage import AudioStorageBackend, LocalAudioStorageBackend
from voiceguard.services.transcription import (
    TranscriptionExecutionStatus,
    TranscriptionProvider,
    get_transcription_provider,
)
from voiceguard.worker.celery_app import celery_app

logger = get_logger("voiceguard.worker.tasks")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class JobDispatcher(Protocol):
    """Abstraction over background queue dispatch for testability and decoupling."""

    def dispatch(self, job_id: uuid.UUID, job_type: str) -> str:
        """Enqueue a job and return the external queue task ID."""


class CeleryJobDispatcher:
    """Production dispatcher backed by Celery + Redis."""

    def dispatch(self, job_id: uuid.UUID, job_type: str) -> str:
        async_result = process_ingestion_job.delay(str(job_id))
        return str(async_result.id)


def _target_call_status_for_enqueued(job_type: str) -> str:
    if job_type == JobType.TRANSCRIPTION.value:
        return CallStatus.PENDING_TRANSCRIPTION.value
    return CallStatus.QUEUED.value


def _target_call_status_for_completed(job_type: str) -> str:
    if job_type == JobType.TRANSCRIPTION.value:
        return CallStatus.PENDING_TRANSCRIPTION.value
    return CallStatus.INGESTED.value


def dispatch_single_job(
    session: Session,
    call: Call,
    job: ProcessingJob,
    dispatcher: JobDispatcher,
) -> bool:
    """Attempt to dispatch a committed ProcessingJob using atomic CAS ownership.

    Returns True if enqueued successfully or already claimed/dispatched,
    False if broker dispatch failed.
    """
    if job.status in (
        JobStatus.ENQUEUED.value,
        JobStatus.RUNNING.value,
        JobStatus.COMPLETED.value,
    ):
        return True

    claim_token = f"claiming:{uuid.uuid4()}"
    claim_stmt = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job.id,
            ProcessingJob.status.in_(
                [JobStatus.PENDING_DISPATCH.value, JobStatus.ENQUEUE_FAILED.value]
            ),
            ProcessingJob.queue_task_id.is_(None),
        )
        .values(queue_task_id=claim_token)
    )
    claim_res = session.execute(claim_stmt)
    if claim_res.rowcount != 1:
        session.rollback()
        session.refresh(job)
        return job.status != JobStatus.ENQUEUE_FAILED.value
    session.commit()
    session.refresh(job)

    try:
        task_id = dispatcher.dispatch(job.id, job.job_type)
    except Exception as exc:
        job.status = JobStatus.ENQUEUE_FAILED.value
        job.queue_task_id = None
        job.attempts += 1
        job.error_code = type(exc).__name__
        job.error_message = str(exc)[:500]
        call.status = CallStatus.ENQUEUE_FAILED.value
        session.add(
            AuditLog(
                call_id=call.id,
                processing_job_id=job.id,
                entity_type="processing_job",
                entity_id=job.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.JOB_ENQUEUE_FAILED.value,
                actor="system.dispatcher",
                payload_json={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "error_code": job.error_code,
                    "attempts": job.attempts,
                },
            )
        )
        session.commit()
        logger.warning(
            "job_enqueue_failed",
            call_id=str(call.id),
            job_id=str(job.id),
            error_code=job.error_code,
        )
        return False

    job.queue_task_id = task_id
    job.status = JobStatus.ENQUEUED.value
    job.error_code = None
    job.error_message = None
    call.status = _target_call_status_for_enqueued(job.job_type)
    session.add(
        AuditLog(
            call_id=call.id,
            processing_job_id=job.id,
            entity_type="processing_job",
            entity_id=job.id,
            trace_id=call.trace_id,
            event_type=AuditEventType.JOB_ENQUEUED.value,
            actor="system.dispatcher",
            payload_json={
                "job_id": str(job.id),
                "job_type": job.job_type,
                "queue_task_id": task_id,
            },
        )
    )
    session.commit()
    return True


def dispatch_pending_jobs(
    session: Session,
    dispatcher: JobDispatcher,
    limit: int = 100,
    stale_pending_seconds: int | None = None,
) -> dict[str, int]:
    """Recover enqueue_failed jobs and stale pending_dispatch crash-gap jobs."""
    resolved_stale = (
        get_settings().stale_pending_dispatch_seconds
        if stale_pending_seconds is None
        else stale_pending_seconds
    )
    stale_cutoff = _utcnow() - timedelta(seconds=resolved_stale)

    stmt = (
        select(ProcessingJob)
        .where(
            or_(
                ProcessingJob.status == JobStatus.ENQUEUE_FAILED.value,
                (ProcessingJob.status == JobStatus.PENDING_DISPATCH.value)
                & (ProcessingJob.created_at <= stale_cutoff),
            ),
            ProcessingJob.attempts < ProcessingJob.max_attempts,
            ProcessingJob.queue_task_id.is_(None),
        )
        .order_by(ProcessingJob.created_at.asc())
        .limit(limit)
    )
    jobs = list(session.scalars(stmt).all())

    dispatched = 0
    failed = 0
    for job in jobs:
        call = session.get(Call, job.call_id)
        if call is None:
            continue
        if dispatch_single_job(session, call, job, dispatcher):
            dispatched += 1
        else:
            failed += 1

    return {"scanned": len(jobs), "dispatched": dispatched, "failed": failed}


def _fail_job(
    session: Session,
    call: Call,
    job: ProcessingJob,
    *,
    error_code: str,
    error_message: str,
    actor: str,
) -> dict[str, Any]:
    job.status = JobStatus.FAILED.value
    job.error_code = error_code
    job.error_message = error_message[:500]
    call.status = CallStatus.FAILED.value
    session.add(
        AuditLog(
            call_id=call.id,
            processing_job_id=job.id,
            entity_type="processing_job",
            entity_id=job.id,
            trace_id=call.trace_id,
            event_type=AuditEventType.JOB_FAILED.value,
            actor=actor,
            payload_json={
                "job_id": str(job.id),
                "job_type": job.job_type,
                "error_code": error_code,
                "attempts": job.attempts,
            },
        )
    )
    session.commit()
    increment_job_failure({"job_type": job.job_type})
    return {"status": "failed", "job_id": str(job.id), "call_status": call.status}


def execute_processing_job(
    job_id: uuid.UUID,
    session_factory: sessionmaker[Session],
    llm_provider: LLMEvaluatorProvider | None = None,
    transcription_provider: TranscriptionProvider | None = None,
    storage_backend: AudioStorageBackend | None = None,
    dispatcher: JobDispatcher | None = None,
) -> dict[str, Any]:
    """Atomic CAS-claimed idempotent job handler for Phase 3 evaluation & Phase 6 transcription."""
    settings = get_settings()
    with session_factory() as session:
        now = _utcnow()
        claim_stmt = (
            update(ProcessingJob)
            .where(
                ProcessingJob.id == job_id,
                ProcessingJob.status.in_(
                    [JobStatus.PENDING_DISPATCH.value, JobStatus.ENQUEUED.value]
                ),
            )
            .values(
                status=JobStatus.RUNNING.value,
                attempts=ProcessingJob.attempts + 1,
                started_at=func.coalesce(ProcessingJob.started_at, now),
            )
        )
        claim_res = session.execute(claim_stmt)
        if claim_res.rowcount != 1:
            session.rollback()
            existing = session.get(ProcessingJob, job_id)
            if existing is None:
                return {"status": "not_found", "job_id": str(job_id)}
            if existing.status == JobStatus.COMPLETED.value:
                return {"status": "already_completed", "job_id": str(existing.id)}
            if existing.status == JobStatus.RUNNING.value:
                return {"status": "already_running", "job_id": str(existing.id)}
            return {
                "status": "not_claimable",
                "job_id": str(existing.id),
                "job_status": existing.status,
            }

        session.commit()
        job = session.get(ProcessingJob, job_id)
        if job is None:
            return {"status": "not_found", "job_id": str(job_id)}

        call = session.get(Call, job.call_id)
        if call is None:
            return {"status": "call_not_found", "job_id": str(job.id)}

        if job.created_at is not None:
            created_utc = (
                job.created_at.replace(tzinfo=UTC)
                if job.created_at.tzinfo is None
                else job.created_at
            )
            record_queue_wait(
                max(0.0, (now - created_utc).total_seconds() * 1000.0),
                {"job_type": job.job_type},
            )

        call.status = CallStatus.PROCESSING.value
        session.add(
            AuditLog(
                call_id=call.id,
                processing_job_id=job.id,
                entity_type="processing_job",
                entity_id=job.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.JOB_STARTED.value,
                actor="worker.ingestion",
                payload_json={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "attempt": job.attempts,
                },
            )
        )
        session.commit()

        if job.job_type == JobType.EVALUATION_PREP.value:
            transcript = session.scalar(select(Transcript).where(Transcript.call_id == call.id))
            if transcript is None:
                call.aggregate_outcome = CallStatus.EVALUATION_FAILED.value
                res = _fail_job(
                    session,
                    call,
                    job,
                    error_code="TranscriptMissing",
                    error_message="No transcript attached for evaluation job.",
                    actor="worker.evaluator",
                )
                call.status = CallStatus.EVALUATION_FAILED.value
                session.commit()
                return res

            pipeline = EvaluationPipelineService()
            aggregate_outcome = pipeline.evaluate_call(
                session=session,
                call=call,
                transcript=transcript,
                settings=settings,
                llm_provider=llm_provider,
            )
            job.status = JobStatus.COMPLETED.value
            job.completed_at = _utcnow()
            session.add(
                AuditLog(
                    call_id=call.id,
                    processing_job_id=job.id,
                    entity_type="processing_job",
                    entity_id=job.id,
                    trace_id=call.trace_id,
                    event_type=AuditEventType.JOB_COMPLETED.value,
                    actor="worker.evaluator",
                    payload_json={
                        "job_id": str(job.id),
                        "job_type": job.job_type,
                        "call_status": aggregate_outcome.value,
                    },
                )
            )
            session.commit()
            return {"status": "completed", "job_id": str(job.id), "call_status": call.status}

        # Phase 6: Audio transcription pipeline
        asset = session.scalar(select(AudioAsset).where(AudioAsset.call_id == call.id))
        if asset is None:
            return _fail_job(
                session,
                call,
                job,
                error_code="AudioAssetMissing",
                error_message="No audio asset attached for transcription job.",
                actor="worker.transcription",
            )

        storage = storage_backend or LocalAudioStorageBackend(settings.audio_storage_dir)
        try:
            audio_bytes = storage.read(asset.storage_key)
        except Exception:
            return _fail_job(
                session,
                call,
                job,
                error_code="AudioStorageReadError",
                error_message="Unable to read stored audio object.",
                actor="worker.transcription",
            )

        actual_checksum = hashlib.sha256(audio_bytes).hexdigest()
        if not hmac.compare_digest(actual_checksum, asset.checksum_sha256):
            return _fail_job(
                session,
                call,
                job,
                error_code="AudioChecksumMismatch",
                error_message="Stored audio checksum verification failed.",
                actor="worker.transcription",
            )

        provider = transcription_provider or get_transcription_provider(settings)
        t0 = time.perf_counter()
        t_resp = provider.transcribe(
            audio_bytes=audio_bytes,
            media_type=asset.media_type,
            language=call.language,
            timeout_seconds=settings.transcription_timeout_seconds,
        )
        record_transcription_latency(
            (time.perf_counter() - t0) * 1000.0,
            {"job_type": job.job_type, "outcome": t_resp.status.value},
        )

        if t_resp.status != TranscriptionExecutionStatus.SUCCEEDED or t_resp.output is None:
            return _fail_job(
                session,
                call,
                job,
                error_code=f"Transcription_{t_resp.status.value}",
                error_message=t_resp.error_detail or "Audio transcription failed.",
                actor="worker.transcription",
            )

        segments = [seg.model_dump() for seg in t_resp.output.segments]
        serialized = json.dumps(
            {"language": t_resp.output.language.lower(), "segments": segments},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        content_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

        existing_transcript = session.scalar(
            select(Transcript).where(Transcript.call_id == call.id)
        )
        if existing_transcript is None:
            transcript = Transcript(
                id=uuid.uuid4(),
                call_id=call.id,
                language=t_resp.output.language,
                provider_name=t_resp.provider,
                model_name=t_resp.model,
                segments_json=segments,
                content_hash=content_hash,
            )
            session.add(transcript)
            session.add(
                AuditLog(
                    call_id=call.id,
                    processing_job_id=job.id,
                    entity_type="processing_job",
                    entity_id=job.id,
                    trace_id=call.trace_id,
                    event_type=AuditEventType.TRANSCRIPT_ATTACHED.value,
                    actor="worker.transcription",
                    payload_json={
                        "content_hash": content_hash,
                        "segment_count": len(segments),
                        "provider": t_resp.provider,
                        "model": t_resp.model,
                    },
                )
            )
            transcript_hash = content_hash
        else:
            transcript_hash = existing_transcript.content_hash

        eval_idem_key = hashlib.sha256(
            f"{call.id}:{JobType.EVALUATION_PREP.value}:{transcript_hash}".encode()
        ).hexdigest()
        eval_job = session.scalar(
            select(ProcessingJob).where(ProcessingJob.idempotency_key == eval_idem_key)
        )
        if eval_job is None:
            eval_job = ProcessingJob(
                id=uuid.uuid4(),
                call_id=call.id,
                job_type=JobType.EVALUATION_PREP.value,
                idempotency_key=eval_idem_key,
                status=JobStatus.PENDING_DISPATCH.value,
                max_attempts=settings.celery_max_retries + 1,
            )
            session.add(eval_job)
            session.flush()
            session.add(
                AuditLog(
                    call_id=call.id,
                    processing_job_id=eval_job.id,
                    entity_type="processing_job",
                    entity_id=eval_job.id,
                    trace_id=call.trace_id,
                    event_type=AuditEventType.JOB_CREATED.value,
                    actor="worker.transcription",
                    payload_json={
                        "job_id": str(eval_job.id),
                        "job_type": eval_job.job_type,
                    },
                )
            )

        job.status = JobStatus.COMPLETED.value
        job.completed_at = _utcnow()
        call.status = CallStatus.ACCEPTED.value
        session.add(
            AuditLog(
                call_id=call.id,
                processing_job_id=job.id,
                entity_type="processing_job",
                entity_id=job.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.JOB_COMPLETED.value,
                actor="worker.transcription",
                payload_json={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "eval_job_id": str(eval_job.id),
                },
            )
        )
        session.commit()

        active_dispatcher = dispatcher or CeleryJobDispatcher()
        dispatch_single_job(session, call, eval_job, active_dispatcher)
        return {
            "status": "completed",
            "job_id": str(job.id),
            "eval_job_id": str(eval_job.id),
            "call_status": call.status,
        }


@celery_app.task(bind=True, name="voiceguard.process_ingestion_job")
def process_ingestion_job(self: Any, job_id_str: str) -> dict[str, Any]:
    """Celery task wrapper with bounded, configurable retries."""
    settings = get_settings()
    job_id = uuid.UUID(job_id_str)
    session_factory = get_session_factory()

    try:
        return execute_processing_job(job_id=job_id, session_factory=session_factory)
    except Exception as exc:
        with session_factory() as session:
            job = session.get(ProcessingJob, job_id)
            if job is not None and self.request.retries >= settings.celery_max_retries:
                job.status = JobStatus.FAILED.value
                job.error_code = type(exc).__name__
                job.error_message = str(exc)[:500]
                call = session.get(Call, job.call_id)
                if call is not None:
                    call.status = CallStatus.FAILED.value
                    session.add(
                        AuditLog(
                            call_id=call.id,
                            processing_job_id=job.id,
                            entity_type="processing_job",
                            entity_id=job.id,
                            trace_id=call.trace_id,
                            event_type=AuditEventType.JOB_FAILED.value,
                            actor="worker.ingestion",
                            payload_json={
                                "job_id": str(job.id),
                                "error_code": job.error_code,
                            },
                        )
                    )
                session.commit()
                return {"status": "failed", "job_id": str(job.id)}

            # Reset RUNNING -> ENQUEUED so Celery's scheduled retry can re-claim via CAS.
            session.execute(
                update(ProcessingJob)
                .where(
                    ProcessingJob.id == job_id,
                    ProcessingJob.status == JobStatus.RUNNING.value,
                )
                .values(
                    status=JobStatus.ENQUEUED.value,
                    error_code=type(exc).__name__,
                    error_message=str(exc)[:500],
                )
            )
            session.commit()

        raise self.retry(
            exc=exc,
            max_retries=settings.celery_max_retries,
            countdown=settings.celery_retry_backoff_seconds,
        ) from exc


@celery_app.task(name="voiceguard.dispatch_pending_jobs")
def dispatch_pending_jobs_task(limit: int = 100) -> dict[str, int]:
    """Periodic/manual Celery task to recover pending_dispatch or enqueue_failed jobs."""
    session_factory = get_session_factory()
    dispatcher = CeleryJobDispatcher()
    with session_factory() as session:
        return dispatch_pending_jobs(session=session, dispatcher=dispatcher, limit=limit)
