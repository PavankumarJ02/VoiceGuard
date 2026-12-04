"""Read-only chronological audit history service."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from voiceguard.models.foundation import AuditLog, Call
from voiceguard.schemas.audit import AuditEventResponse

_SENSITIVE_KEYS = frozenset({"api_key", "raw_audio", "customer_reference", "authorization"})


def sanitize_audit_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip any accidentally included sensitive keys before API exposure."""
    return {k: v for k, v in payload.items() if k.lower() not in _SENSITIVE_KEYS}


def to_audit_event_response(row: AuditLog) -> AuditEventResponse:
    """Map an AuditLog ORM row to a sanitized API response."""
    return AuditEventResponse(
        id=row.id,
        call_id=row.call_id,
        violation_id=row.violation_id,
        processing_job_id=row.processing_job_id,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        trace_id=row.trace_id,
        event_type=row.event_type,
        actor=row.actor,
        payload=sanitize_audit_payload(row.payload_json or {}),
        created_at=row.created_at,
    )


def list_call_audit_logs(session: Session, call_id: uuid.UUID) -> list[AuditEventResponse]:
    """Return chronological audit events for a call (read-only)."""
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    rows = list(
        session.scalars(
            select(AuditLog)
            .where(AuditLog.call_id == call_id)
            .order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        ).all()
    )
    return [to_audit_event_response(r) for r in rows]
