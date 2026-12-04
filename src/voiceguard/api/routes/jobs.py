"""Operational job inspection and retry recovery endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from voiceguard.api.routes.calls import get_job_dispatcher
from voiceguard.core.config import Settings, get_settings
from voiceguard.core.security import AuthContext, require_roles
from voiceguard.db.session import get_db
from voiceguard.models.enums import ActorRole, JobStatus, JobType
from voiceguard.schemas.jobs import JobRetryResponse, ProcessingJobResponse
from voiceguard.services.job_recovery import list_jobs, retry_job
from voiceguard.worker.tasks import JobDispatcher

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

_SystemAdmin = Annotated[AuthContext, Depends(require_roles(ActorRole.SYSTEM_ADMIN))]


@router.get("", response_model=list[ProcessingJobResponse], status_code=status.HTTP_200_OK)
def get_jobs(
    _auth: _SystemAdmin,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    job_type: Annotated[JobType | None, Query()] = None,
    call_id: Annotated[uuid.UUID | None, Query()] = None,
    retryable_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ProcessingJobResponse]:
    """List failed or recoverable ProcessingJob records (system_admin only)."""
    return list_jobs(
        session=db,
        settings=settings,
        status_filter=status_filter.value if status_filter else None,
        job_type=job_type.value if job_type else None,
        call_id=call_id,
        retryable_only=retryable_only,
        limit=limit,
        offset=offset,
    )


@router.post("/{job_id}/retry", response_model=JobRetryResponse, status_code=status.HTTP_200_OK)
def post_retry_job(
    request: Request,
    job_id: uuid.UUID,
    auth: _SystemAdmin,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    dispatcher: Annotated[JobDispatcher, Depends(get_job_dispatcher)],
) -> JobRetryResponse:
    """Safely retry a failed, enqueue_failed, or stale pending_dispatch job."""
    trace_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return retry_job(
        session=db,
        job_id=job_id,
        actor=auth.subject,
        trace_id=trace_id,
        settings=settings,
        dispatcher=dispatcher,
    )
