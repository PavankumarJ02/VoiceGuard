"""Phase 2 conversation, transcript, and audio ingestion endpoints."""

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings, get_settings
from voiceguard.core.security import AuthContext, require_api_key
from voiceguard.db.session import get_db
from voiceguard.schemas.calls import (
    AudioUploadResponse,
    CallCreateRequest,
    CallIngestResponse,
    CallStatusResponse,
    TranscriptAttachResponse,
    TranscriptPayload,
)
from voiceguard.services.ingestion import (
    attach_audio,
    attach_transcript,
    create_call,
    get_call_status,
)
from voiceguard.services.storage import AudioStorageBackend, LocalAudioStorageBackend
from voiceguard.worker.tasks import CeleryJobDispatcher, JobDispatcher

router = APIRouter(prefix="/api/v1/calls", tags=["calls"])


def get_job_dispatcher() -> JobDispatcher:
    """Return the configured background job dispatcher."""
    return CeleryJobDispatcher()


def get_audio_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AudioStorageBackend:
    """Return the configured audio storage backend."""
    return LocalAudioStorageBackend(settings.audio_storage_dir)


@router.post("", response_model=CallIngestResponse)
def ingest_call(
    request: Request,
    response: Response,
    payload: CallCreateRequest,
    auth: Annotated[AuthContext, Depends(require_api_key)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    dispatcher: Annotated[JobDispatcher, Depends(get_job_dispatcher)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> CallIngestResponse:
    """Ingest a new voice-agent call with inline transcript or audio-pending flow."""
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required.",
        )

    trace_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    result, status_code = create_call(
        session=db,
        payload=payload,
        idempotency_key=idempotency_key.strip(),
        trace_id=trace_id,
        actor=auth.subject,
        settings=settings,
        dispatcher=dispatcher,
    )
    response.status_code = status_code
    return result


@router.post("/{call_id}/transcript", response_model=TranscriptAttachResponse)
def submit_transcript(
    call_id: uuid.UUID,
    response: Response,
    payload: TranscriptPayload,
    auth: Annotated[AuthContext, Depends(require_api_key)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    dispatcher: Annotated[JobDispatcher, Depends(get_job_dispatcher)],
) -> TranscriptAttachResponse:
    """Attach an immutable transcript to an existing call."""
    result, status_code = attach_transcript(
        session=db,
        call_id=call_id,
        payload=payload,
        actor=auth.subject,
        settings=settings,
        dispatcher=dispatcher,
    )
    response.status_code = status_code
    return result


@router.post("/{call_id}/audio", response_model=AudioUploadResponse)
async def upload_audio(
    call_id: uuid.UUID,
    response: Response,
    auth: Annotated[AuthContext, Depends(require_api_key)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[AudioStorageBackend, Depends(get_audio_storage)],
    dispatcher: Annotated[JobDispatcher, Depends(get_job_dispatcher)],
    file: Annotated[UploadFile, File(...)],
    duration_seconds: Annotated[float | None, Form(gt=0.0)] = None,
) -> AudioUploadResponse:
    """Upload audio for an existing call without storing raw audio in PostgreSQL."""
    result, status_code = await attach_audio(
        session=db,
        call_id=call_id,
        upload=file,
        duration_seconds=duration_seconds,
        actor=auth.subject,
        settings=settings,
        storage=storage,
        dispatcher=dispatcher,
    )
    response.status_code = status_code
    return result


@router.get("/{call_id}", response_model=CallStatusResponse, status_code=status.HTTP_200_OK)
def read_call_status(
    call_id: uuid.UUID,
    _auth: Annotated[AuthContext, Depends(require_api_key)],
    db: Annotated[Session, Depends(get_db)],
) -> CallStatusResponse:
    """Return safe call ingestion and processing status without raw transcript/audio."""
    return get_call_status(session=db, call_id=call_id)
