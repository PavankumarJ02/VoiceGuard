"""Violation investigation and human review workflow endpoints."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings, get_settings
from voiceguard.core.security import AuthContext, require_roles
from voiceguard.db.session import get_db
from voiceguard.models.enums import (
    ActorRole,
    DetectionMethod,
    EvaluationOutcome,
    ReviewStatus,
    Severity,
)
from voiceguard.schemas.reviews import (
    ReviewDecisionCreateRequest,
    ReviewDecisionResponse,
    ViolationDetailResponse,
    ViolationSummaryResponse,
)
from voiceguard.services.reviews import (
    get_violation_detail,
    list_violations,
    submit_review_decision,
)

router = APIRouter(prefix="/api/v1/violations", tags=["violations"])

_ReviewerOrAdmin = Annotated[
    AuthContext,
    Depends(require_roles(ActorRole.COMPLIANCE_REVIEWER, ActorRole.COMPLIANCE_ADMIN)),
]


@router.get("", response_model=list[ViolationSummaryResponse], status_code=status.HTTP_200_OK)
def get_violations(
    _auth: _ReviewerOrAdmin,
    db: Annotated[Session, Depends(get_db)],
    call_id: Annotated[uuid.UUID | None, Query()] = None,
    agent_id: Annotated[str | None, Query()] = None,
    policy_key: Annotated[str | None, Query()] = None,
    severity: Annotated[Severity | None, Query()] = None,
    detection_method: Annotated[DetectionMethod | None, Query()] = None,
    review_status: Annotated[ReviewStatus | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    call_outcome: Annotated[EvaluationOutcome | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ViolationSummaryResponse]:
    """List violations with operational investigation filters."""
    return list_violations(
        session=db,
        call_id=call_id,
        agent_id=agent_id,
        policy_key=policy_key,
        severity=severity.value if severity else None,
        detection_method=detection_method.value if detection_method else None,
        review_status=review_status.value if review_status else None,
        date_from=date_from,
        date_to=date_to,
        call_outcome=call_outcome.value if call_outcome else None,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{violation_id}",
    response_model=ViolationDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_violation(
    violation_id: uuid.UUID,
    _auth: _ReviewerOrAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> ViolationDetailResponse:
    """Return detailed violation evidence, bounded transcript context, audit, & review history."""
    return get_violation_detail(session=db, violation_id=violation_id)


@router.post(
    "/{violation_id}/review",
    response_model=ReviewDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_review_decision(
    request: Request,
    violation_id: uuid.UUID,
    payload: ReviewDecisionCreateRequest,
    auth: _ReviewerOrAdmin,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewDecisionResponse:
    """Submit an immutable human review decision or explicit revision."""
    trace_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return submit_review_decision(
        session=db,
        violation_id=violation_id,
        payload=payload,
        auth=auth,
        trace_id=trace_id,
        settings=settings,
    )
