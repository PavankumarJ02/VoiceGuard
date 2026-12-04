"""Versioned policy management endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from voiceguard.core.security import AuthContext, require_roles
from voiceguard.db.session import get_db
from voiceguard.models.enums import ActorRole
from voiceguard.schemas.policies import (
    PolicyCreateRequest,
    PolicyResponse,
    PolicyStatusUpdateRequest,
)
from voiceguard.services.policies import create_policy_version, list_policies, update_policy_status

router = APIRouter(prefix="/api/v1/policies", tags=["policies"])


@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
def create_policy(
    request: Request,
    payload: PolicyCreateRequest,
    auth: Annotated[AuthContext, Depends(require_roles(ActorRole.COMPLIANCE_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> PolicyResponse:
    """Create a new policy or immutable next version for an existing policy_key."""
    trace_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return create_policy_version(session=db, payload=payload, actor=auth.subject, trace_id=trace_id)


@router.get("", response_model=list[PolicyResponse], status_code=status.HTTP_200_OK)
def get_policies(
    _auth: Annotated[
        AuthContext,
        Depends(require_roles(ActorRole.COMPLIANCE_ADMIN, ActorRole.COMPLIANCE_REVIEWER)),
    ],
    db: Annotated[Session, Depends(get_db)],
    active_only: Annotated[bool, Query()] = False,
) -> list[PolicyResponse]:
    """List policies (all or active only)."""
    return list_policies(session=db, active_only=active_only)


@router.patch(
    "/{policy_id}/status",
    response_model=PolicyResponse,
    status_code=status.HTTP_200_OK,
)
def patch_policy_status(
    request: Request,
    policy_id: uuid.UUID,
    payload: PolicyStatusUpdateRequest,
    auth: Annotated[AuthContext, Depends(require_roles(ActorRole.COMPLIANCE_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> PolicyResponse:
    """Activate or deactivate a policy version."""
    trace_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return update_policy_status(
        session=db,
        policy_id=policy_id,
        is_active=payload.is_active,
        actor=auth.subject,
        trace_id=trace_id,
    )
