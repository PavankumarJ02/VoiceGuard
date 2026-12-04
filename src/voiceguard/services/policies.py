"""Concurrency-safe policy management service with audit logging."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voiceguard.models.enums import AuditEventType
from voiceguard.models.foundation import AuditLog, Policy
from voiceguard.schemas.policies import (
    PolicyCreateRequest,
    PolicyDefinitionSchema,
    PolicyResponse,
)

MAX_VERSION_RETRY_ATTEMPTS = 5


def _to_policy_response(policy: Policy) -> PolicyResponse:
    return PolicyResponse(
        id=policy.id,
        policy_key=policy.policy_key,
        version=policy.version,
        name=policy.name,
        definition=PolicyDefinitionSchema.model_validate(policy.definition_json),
        is_active=policy.is_active,
        created_at=policy.created_at,
    )


def create_policy_version(
    session: Session,
    payload: PolicyCreateRequest,
    actor: str,
    trace_id: str,
) -> PolicyResponse:
    """Create a new policy or concurrency-safe next immutable version for policy_key."""
    definition_dict = payload.definition.model_dump(mode="json")

    for _attempt in range(MAX_VERSION_RETRY_ATTEMPTS):
        current_max = session.scalar(
            select(func.max(Policy.version)).where(Policy.policy_key == payload.policy_key)
        )
        next_version = (current_max or 0) + 1
        policy = Policy(
            id=uuid.uuid4(),
            policy_key=payload.policy_key,
            version=next_version,
            name=payload.name,
            definition_json=definition_dict,
            is_active=payload.is_active,
        )
        event_type = (
            AuditEventType.POLICY_CREATED.value
            if next_version == 1
            else AuditEventType.POLICY_VERSION_CREATED.value
        )

        try:
            session.add(policy)
            session.flush()
            session.add(
                AuditLog(
                    call_id=None,
                    trace_id=trace_id,
                    event_type=event_type,
                    actor=actor,
                    payload_json={
                        "policy_id": str(policy.id),
                        "policy_key": policy.policy_key,
                        "version": policy.version,
                        "is_active": policy.is_active,
                    },
                )
            )
            session.commit()
            session.refresh(policy)
            return _to_policy_response(policy)
        except IntegrityError:
            session.rollback()

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Concurrent policy version conflict; please retry.",
    )


def list_policies(session: Session, active_only: bool = False) -> list[PolicyResponse]:
    """List policies ordered deterministically by policy_key and version."""
    stmt = select(Policy).order_by(Policy.policy_key.asc(), Policy.version.asc())
    if active_only:
        stmt = stmt.where(Policy.is_active.is_(True))
    policies = list(session.scalars(stmt).all())
    return [_to_policy_response(p) for p in policies]


def update_policy_status(
    session: Session,
    policy_id: uuid.UUID,
    is_active: bool,
    actor: str,
    trace_id: str,
) -> PolicyResponse:
    """Activate or deactivate an existing policy version without mutating its definition."""
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")

    previous_status = policy.is_active
    policy.is_active = is_active
    session.add(
        AuditLog(
            call_id=None,
            trace_id=trace_id,
            event_type=AuditEventType.POLICY_STATUS_CHANGED.value,
            actor=actor,
            payload_json={
                "policy_id": str(policy.id),
                "policy_key": policy.policy_key,
                "version": policy.version,
                "previous_is_active": previous_status,
                "is_active": is_active,
            },
        )
    )
    session.commit()
    session.refresh(policy)
    return _to_policy_response(policy)
