"""Schemas for violation investigation and human review workflow."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from voiceguard.models.enums import ReviewDecisionChoice, ReviewStatus
from voiceguard.schemas.audit import AuditEventResponse


class ViolationSummaryResponse(BaseModel):
    """List item for filtered violation investigation."""

    id: uuid.UUID
    evaluation_id: uuid.UUID
    call_id: uuid.UUID
    agent_id: str
    policy_id: uuid.UUID
    policy_key: str
    policy_version: int
    rule_id: str
    severity: str
    detection_method: str
    review_status: str
    confidence: float | None = None
    call_outcome: str | None = None
    created_at: datetime


class ReviewDecisionResponse(BaseModel):
    """Immutable human review decision record."""

    id: uuid.UUID
    violation_id: uuid.UUID
    reviewer_id: str
    reviewer_role: str
    decision: str
    notes: str | None = None
    sequence_number: int
    previous_decision_id: uuid.UUID | None = None
    reviewed_at: datetime
    created_at: datetime


class TranscriptContextSegment(BaseModel):
    """Bounded transcript segment around violation evidence."""

    segment_index: int
    speaker: str
    start_ms: int | None = None
    end_ms: int | None = None
    text: str


class ViolationDetailResponse(BaseModel):
    """Detailed violation view with policy snapshot ref, bounded context, audit & reviews."""

    id: uuid.UUID
    evaluation_id: uuid.UUID
    call_id: uuid.UUID
    agent_id: str
    policy_id: uuid.UUID
    policy_key: str
    policy_version: int
    policy_snapshot_json: dict[str, Any]
    rule_id: str
    severity: str
    detection_method: str
    confidence: float | None = None
    requires_review: bool
    evaluation_outcome: str | None = None
    call_outcome: str | None = None
    review_status: str
    evidence_span: dict[str, Any]
    rationale: str
    transcript_context: list[TranscriptContextSegment]
    review_decisions: list[ReviewDecisionResponse]
    audit_events: list[AuditEventResponse]
    created_at: datetime


class ReviewDecisionCreateRequest(BaseModel):
    """Request body for submitting or revising a human review decision."""

    decision: ReviewDecisionChoice
    notes: str | None = Field(default=None, max_length=10000)
    allow_revision: bool = False
    expected_current_status: ReviewStatus | None = None
    expected_sequence_number: int | None = Field(default=None, ge=0)
