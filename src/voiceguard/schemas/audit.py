"""Schemas for read-only audit history."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditEventResponse(BaseModel):
    """Sanitized chronological audit event entry."""

    id: uuid.UUID
    call_id: uuid.UUID | None = None
    violation_id: uuid.UUID | None = None
    processing_job_id: uuid.UUID | None = None
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    trace_id: str
    event_type: str
    actor: str
    payload: dict[str, Any]
    created_at: datetime
