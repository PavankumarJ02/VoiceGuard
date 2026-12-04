"""Read-only chronological audit history endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from voiceguard.core.security import AuthContext, require_roles
from voiceguard.db.session import get_db
from voiceguard.models.enums import ActorRole
from voiceguard.schemas.audit import AuditEventResponse
from voiceguard.services.audit import list_call_audit_logs

router = APIRouter(prefix="/api/v1/calls", tags=["audit"])


@router.get(
    "/{call_id}/audit-logs",
    response_model=list[AuditEventResponse],
    status_code=status.HTTP_200_OK,
)
def get_call_audit_logs(
    call_id: uuid.UUID,
    _auth: Annotated[
        AuthContext,
        Depends(
            require_roles(
                ActorRole.COMPLIANCE_REVIEWER,
                ActorRole.COMPLIANCE_ADMIN,
                ActorRole.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> list[AuditEventResponse]:
    """Return read-only chronological audit events for a call."""
    return list_call_audit_logs(session=db, call_id=call_id)
