"""Phase 2 idempotent ingestion service with durable outbox & audit logging."""

import hashlib
import json
import uuid
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings
from voiceguard.core.logging import get_logger
from voiceguard.models.enums import AuditEventType, CallSourceType, CallStatus, JobStatus, JobType
from voiceguard.models.foundation import AudioAsset, AuditLog, Call, ProcessingJob, Transcript
from voiceguard.schemas.calls import (
    AudioUploadResponse,
    CallCreateRequest,
    CallIngestResponse,
    CallStatusResponse,
    TranscriptAttachResponse,
    TranscriptPayload,
)
from voiceguard.services.storage import AudioStorageBackend, validate_and_read_audio
from voiceguard.worker.tasks import JobDispatcher, dispatch_single_job

logger = get_logger("voiceguard.services.ingestion")


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def normalize_transcript(
    payload: TranscriptPayload,
    settings: Settings,
) -> tuple[str, list[dict[str, Any]], str]:
    """Validate transcript size/language and return (language, segments, content_hash)."""
    language = payload.language.strip()
    if language.lower() not in settings.allowed_languages_set:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported transcript language '{language}'.",
        )

    if payload.segments:
        if len(payload.segments) > settings.max_transcript_segments:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Transcript exceeds maximum segment count of "
                    f"{settings.max_transcript_segments}."
                ),
            )
        segments = [seg.model_dump() for seg in payload.segments]
    else:
        segments = [
            {
                "speaker": "unknown",
                "start_ms": 0,
                "end_ms": 0,
                "text": payload.text or "",
            }
        ]

    serialized = _canonical_json({"language": language.lower(), "segments": segments})
    if len(serialized.encode("utf-8")) > settings.max_transcript_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Transcript exceeds maximum size of {settings.max_transcript_bytes} bytes.",
        )

    content_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return language, segments, content_hash


def compute_request_fingerprint(payload: CallCreateRequest, settings: Settings) -> str:
    """Compute a deterministic SHA-256 fingerprint for call creation idempotency."""
    transcript_hash: str | None = None
    if payload.transcript is not None:
        _, _, transcript_hash = normalize_transcript(payload.transcript, settings)

    canonical = {
        "external_call_id": payload.external_call_id,
        "agent_id": payload.agent_id,
        "conversation_timestamp": payload.conversation_timestamp.isoformat(),
        "source_type": payload.source_type.value,
        "customer_reference": payload.customer_reference,
        "duration_seconds": payload.duration_seconds,
        "language": payload.language,
        "metadata": payload.metadata,
        "transcript_hash": transcript_hash,
    }
    return hashlib.sha256(_canonical_json(canonical).encode("utf-8")).hexdigest()


def compute_job_idempotency_key(
    call_id: uuid.UUID,
    job_type: JobType,
    input_revision_hash: str,
) -> str:
    """Deterministic internal job key: call_id + job_type + input_revision_or_content_hash."""
    raw = f"{call_id}:{job_type.value}:{input_revision_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _latest_job_for_call(session: Session, call_id: uuid.UUID) -> ProcessingJob | None:
    stmt = (
        select(ProcessingJob)
        .where(ProcessingJob.call_id == call_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )
    return session.scalar(stmt)


def _find_existing_call(
    session: Session,
    external_call_id: str,
    idempotency_key: str,
) -> Call | None:
    stmt = select(Call).where(
        (Call.external_call_id == external_call_id) | (Call.idempotency_key == idempotency_key)
    )
    return session.scalar(stmt)


def _handle_existing_call(
    session: Session,
    existing: Call,
    external_call_id: str,
    idempotency_key: str,
    fingerprint: str,
) -> CallIngestResponse:
    same_external = existing.external_call_id == external_call_id
    same_idem = existing.idempotency_key == idempotency_key
    if same_external and same_idem and existing.request_fingerprint == fingerprint:
        latest_job = _latest_job_for_call(session, existing.id)
        return CallIngestResponse(
            call_id=existing.id,
            external_call_id=existing.external_call_id,
            status=existing.status,
            source_type=existing.source_type,
            trace_id=existing.trace_id,
            job_id=latest_job.id if latest_job else None,
            job_status=latest_job.status if latest_job else None,
            idempotent_replay=True,
        )

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Conflicting call submission for external_call_id or Idempotency-Key.",
    )


def create_call(
    session: Session,
    payload: CallCreateRequest,
    idempotency_key: str,
    trace_id: str,
    actor: str,
    settings: Settings,
    dispatcher: JobDispatcher,
) -> tuple[CallIngestResponse, int]:
    """Persist a new call (and optional inline transcript + durable job), then dispatch."""
    fingerprint = compute_request_fingerprint(payload, settings)
    if payload.language and payload.language.strip().lower() not in settings.allowed_languages_set:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported language '{payload.language}'.",
        )

    existing = _find_existing_call(session, payload.external_call_id, idempotency_key)
    if existing is not None:
        return (
            _handle_existing_call(
                session,
                existing,
                payload.external_call_id,
                idempotency_key,
                fingerprint,
            ),
            status.HTTP_200_OK,
        )

    call_id = uuid.uuid4()
    initial_status = (
        CallStatus.ACCEPTED.value
        if payload.source_type == CallSourceType.TRANSCRIPT
        else CallStatus.PENDING_AUDIO.value
    )
    call = Call(
        id=call_id,
        external_call_id=payload.external_call_id,
        agent_id=payload.agent_id,
        conversation_timestamp=payload.conversation_timestamp,
        customer_reference=payload.customer_reference,
        duration_seconds=payload.duration_seconds,
        language=payload.language,
        metadata_json=payload.metadata,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        source_type=payload.source_type.value,
        status=initial_status,
        trace_id=trace_id,
    )

    job: ProcessingJob | None = None
    try:
        session.add(call)
        session.flush()
        session.add(
            AuditLog(
                call_id=call.id,
                trace_id=trace_id,
                event_type=AuditEventType.CALL_ACCEPTED.value,
                actor=actor,
                payload_json={
                    "external_call_id": call.external_call_id,
                    "source_type": call.source_type,
                },
            )
        )

        if payload.transcript is not None:
            lang, segments, content_hash = normalize_transcript(payload.transcript, settings)
            transcript = Transcript(
                call_id=call.id,
                language=lang,
                segments_json=segments,
                content_hash=content_hash,
            )
            session.add(transcript)
            session.add(
                AuditLog(
                    call_id=call.id,
                    trace_id=trace_id,
                    event_type=AuditEventType.TRANSCRIPT_ATTACHED.value,
                    actor=actor,
                    payload_json={"content_hash": content_hash, "segment_count": len(segments)},
                )
            )
            job = ProcessingJob(
                id=uuid.uuid4(),
                call_id=call.id,
                job_type=JobType.EVALUATION_PREP.value,
                idempotency_key=compute_job_idempotency_key(
                    call.id, JobType.EVALUATION_PREP, content_hash
                ),
                status=JobStatus.PENDING_DISPATCH.value,
                max_attempts=settings.celery_max_retries + 1,
            )
            session.add(job)
            session.add(
                AuditLog(
                    call_id=call.id,
                    trace_id=trace_id,
                    event_type=AuditEventType.JOB_CREATED.value,
                    actor="system.ingestion",
                    payload_json={"job_id": str(job.id), "job_type": job.job_type},
                )
            )

        session.commit()
    except IntegrityError:
        session.rollback()
        concurrent_existing = _find_existing_call(
            session, payload.external_call_id, idempotency_key
        )
        if concurrent_existing is not None:
            return (
                _handle_existing_call(
                    session,
                    concurrent_existing,
                    payload.external_call_id,
                    idempotency_key,
                    fingerprint,
                ),
                status.HTTP_200_OK,
            )
        raise

    if job is not None:
        dispatched = dispatch_single_job(session, call, job, dispatcher)
        if not dispatched:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "Call accepted but queue dispatch failed; job is pending retry.",
                    "call_id": str(call.id),
                    "job_id": str(job.id),
                    "status": call.status,
                    "job_status": job.status,
                },
            )

    logger.info("call_ingested", call_id=str(call.id), source_type=call.source_type)
    return (
        CallIngestResponse(
            call_id=call.id,
            external_call_id=call.external_call_id,
            status=call.status,
            source_type=call.source_type,
            trace_id=call.trace_id,
            job_id=job.id if job else None,
            job_status=job.status if job else None,
            idempotent_replay=False,
        ),
        status.HTTP_201_CREATED,
    )


def attach_transcript(
    session: Session,
    call_id: uuid.UUID,
    payload: TranscriptPayload,
    actor: str,
    settings: Settings,
    dispatcher: JobDispatcher,
) -> tuple[TranscriptAttachResponse, int]:
    """Attach one immutable transcript to an existing call and dispatch evaluation prep."""
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    lang, segments, content_hash = normalize_transcript(payload, settings)
    job_key = compute_job_idempotency_key(call.id, JobType.EVALUATION_PREP, content_hash)

    existing_transcript = session.scalar(select(Transcript).where(Transcript.call_id == call.id))
    if existing_transcript is not None:
        if existing_transcript.content_hash == content_hash:
            existing_job = session.scalar(
                select(ProcessingJob).where(ProcessingJob.idempotency_key == job_key)
            )
            return (
                TranscriptAttachResponse(
                    call_id=call.id,
                    transcript_id=existing_transcript.id,
                    content_hash=existing_transcript.content_hash,
                    status=call.status,
                    job_id=existing_job.id if existing_job else uuid.uuid4(),
                    job_status=existing_job.status if existing_job else JobStatus.PENDING_DISPATCH,
                    idempotent_replay=True,
                ),
                status.HTTP_200_OK,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflicting transcript already exists for this call.",
        )

    transcript = Transcript(
        id=uuid.uuid4(),
        call_id=call.id,
        language=lang,
        segments_json=segments,
        content_hash=content_hash,
    )
    job = ProcessingJob(
        id=uuid.uuid4(),
        call_id=call.id,
        job_type=JobType.EVALUATION_PREP.value,
        idempotency_key=job_key,
        status=JobStatus.PENDING_DISPATCH.value,
        max_attempts=settings.celery_max_retries + 1,
    )
    try:
        session.add(transcript)
        session.add(job)
        session.add(
            AuditLog(
                call_id=call.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.TRANSCRIPT_ATTACHED.value,
                actor=actor,
                payload_json={"content_hash": content_hash, "segment_count": len(segments)},
            )
        )
        session.add(
            AuditLog(
                call_id=call.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.JOB_CREATED.value,
                actor="system.ingestion",
                payload_json={"job_id": str(job.id), "job_type": job.job_type},
            )
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        existing_transcript = session.scalar(
            select(Transcript).where(Transcript.call_id == call.id)
        )
        if existing_transcript is not None and existing_transcript.content_hash == content_hash:
            existing_job = session.scalar(
                select(ProcessingJob).where(ProcessingJob.idempotency_key == job_key)
            )
            return (
                TranscriptAttachResponse(
                    call_id=call.id,
                    transcript_id=existing_transcript.id,
                    content_hash=existing_transcript.content_hash,
                    status=call.status,
                    job_id=existing_job.id if existing_job else uuid.uuid4(),
                    job_status=existing_job.status if existing_job else JobStatus.PENDING_DISPATCH,
                    idempotent_replay=True,
                ),
                status.HTTP_200_OK,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflicting transcript already exists for this call.",
        ) from None

    dispatched = dispatch_single_job(session, call, job, dispatcher)
    if not dispatched:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Transcript attached but queue dispatch failed; job is pending retry.",
                "call_id": str(call.id),
                "job_id": str(job.id),
                "status": call.status,
                "job_status": job.status,
            },
        )

    return (
        TranscriptAttachResponse(
            call_id=call.id,
            transcript_id=transcript.id,
            content_hash=transcript.content_hash,
            status=call.status,
            job_id=job.id,
            job_status=job.status,
            idempotent_replay=False,
        ),
        status.HTTP_201_CREATED,
    )


async def attach_audio(
    session: Session,
    call_id: uuid.UUID,
    upload: UploadFile,
    duration_seconds: float | None,
    actor: str,
    settings: Settings,
    storage: AudioStorageBackend,
    dispatcher: JobDispatcher,
) -> tuple[AudioUploadResponse, int]:
    """Validate, store raw audio outside PostgreSQL, and dispatch transcription prep job."""
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    data, ext, media_type = await validate_and_read_audio(upload, settings)
    checksum = hashlib.sha256(data).hexdigest()
    job_key = compute_job_idempotency_key(call.id, JobType.TRANSCRIPTION, checksum)

    existing_asset = session.scalar(select(AudioAsset).where(AudioAsset.call_id == call.id))
    if existing_asset is not None:
        if existing_asset.checksum_sha256 == checksum:
            existing_job = session.scalar(
                select(ProcessingJob).where(ProcessingJob.idempotency_key == job_key)
            )
            return (
                AudioUploadResponse(
                    call_id=call.id,
                    asset_id=existing_asset.id,
                    checksum_sha256=existing_asset.checksum_sha256,
                    media_type=existing_asset.media_type,
                    size_bytes=existing_asset.size_bytes,
                    status=call.status,
                    job_id=existing_job.id if existing_job else uuid.uuid4(),
                    job_status=existing_job.status if existing_job else JobStatus.PENDING_DISPATCH,
                    idempotent_replay=True,
                ),
                status.HTTP_200_OK,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflicting audio asset already exists for this call.",
        )

    stored = storage.save(call_id=call.id, extension=ext, data=data, media_type=media_type)
    asset = AudioAsset(
        id=uuid.uuid4(),
        call_id=call.id,
        storage_backend=stored.storage_backend,
        storage_key=stored.storage_key,
        checksum_sha256=stored.checksum_sha256,
        media_type=stored.media_type,
        size_bytes=stored.size_bytes,
        duration_seconds=duration_seconds,
    )
    job = ProcessingJob(
        id=uuid.uuid4(),
        call_id=call.id,
        job_type=JobType.TRANSCRIPTION.value,
        idempotency_key=job_key,
        status=JobStatus.PENDING_DISPATCH.value,
        max_attempts=settings.celery_max_retries + 1,
    )
    call.status = CallStatus.PENDING_TRANSCRIPTION.value

    try:
        session.add(asset)
        session.add(job)
        session.add(
            AuditLog(
                call_id=call.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.AUDIO_UPLOADED.value,
                actor=actor,
                payload_json={
                    "asset_id": str(asset.id),
                    "checksum_sha256": asset.checksum_sha256,
                    "size_bytes": asset.size_bytes,
                    "media_type": asset.media_type,
                },
            )
        )
        session.add(
            AuditLog(
                call_id=call.id,
                trace_id=call.trace_id,
                event_type=AuditEventType.JOB_CREATED.value,
                actor="system.ingestion",
                payload_json={"job_id": str(job.id), "job_type": job.job_type},
            )
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        storage.delete(stored.storage_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflicting audio asset already exists for this call.",
        ) from None
    except Exception:
        session.rollback()
        storage.delete(stored.storage_key)
        raise

    dispatched = dispatch_single_job(session, call, job, dispatcher)
    if not dispatched:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Audio uploaded but queue dispatch failed; job is pending retry.",
                "call_id": str(call.id),
                "job_id": str(job.id),
                "status": call.status,
                "job_status": job.status,
            },
        )

    return (
        AudioUploadResponse(
            call_id=call.id,
            asset_id=asset.id,
            checksum_sha256=asset.checksum_sha256,
            media_type=asset.media_type,
            size_bytes=asset.size_bytes,
            status=call.status,
            job_id=job.id,
            job_status=job.status,
            idempotent_replay=False,
        ),
        status.HTTP_201_CREATED,
    )


def get_call_status(session: Session, call_id: uuid.UUID) -> CallStatusResponse:
    """Return safe call status metadata without raw transcript or audio contents."""
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    has_transcript = (
        session.scalar(select(Transcript.id).where(Transcript.call_id == call.id)) is not None
    )
    has_audio = (
        session.scalar(select(AudioAsset.id).where(AudioAsset.call_id == call.id)) is not None
    )
    latest_job = _latest_job_for_call(session, call.id)

    return CallStatusResponse(
        call_id=call.id,
        external_call_id=call.external_call_id,
        agent_id=call.agent_id,
        source_type=call.source_type,
        status=call.status,
        conversation_timestamp=call.conversation_timestamp,
        trace_id=call.trace_id,
        has_transcript=has_transcript,
        has_audio=has_audio,
        latest_job_id=latest_job.id if latest_job else None,
        latest_job_status=latest_job.status if latest_job else None,
        created_at=call.created_at,
        updated_at=call.updated_at,
    )
