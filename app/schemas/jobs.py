"""Schemas for failed/recoverable processing job inspection and retry."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class ProcessingJobResponse(BaseModel):
    """Operational view of a durable ProcessingJob."""

    id: uuid.UUID
    call_id: uuid.UUID
    job_type: str
    idempotency_key: str
    status: str
    attempts: int
    max_attempts: int
    retry_count: int
    last_retried_by: str | None = None
    last_retried_at: datetime | None = None
    queue_task_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime


class JobRetryResponse(BaseModel):
    """Response returned after a CAS-guarded job retry attempt."""

    job: ProcessingJobResponse
    dispatched: bool
    message: str
