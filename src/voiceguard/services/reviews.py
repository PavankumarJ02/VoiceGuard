"""Violation investigation and immutable human review decision service."""

import uuid
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings
from voiceguard.core.security import AuthContext
from voiceguard.models.enums import AuditEventType, ReviewStatus
from voiceguard.models.foundation import (
    AuditLog,
    Call,
    Evaluation,
    ReviewDecision,
    Transcript,
    Violation,
)
from voiceguard.schemas.reviews import (
    ReviewDecisionCreateRequest,
    ReviewDecisionResponse,
    TranscriptContextSegment,
    ViolationDetailResponse,
    ViolationSummaryResponse,
)
from voiceguard.services.audit import to_audit_event_response


def _to_decision_response(row: ReviewDecision) -> ReviewDecisionResponse:
    return ReviewDecisionResponse(
        id=row.id,
        violation_id=row.violation_id,
        reviewer_id=row.reviewer_id,
        reviewer_role=row.reviewer_role,
        decision=row.decision,
        notes=row.notes,
        sequence_number=row.sequence_number,
        previous_decision_id=row.previous_decision_id,
        reviewed_at=row.reviewed_at,
        created_at=row.created_at,
    )


def list_violations(
    session: Session,
    *,
    call_id: uuid.UUID | None = None,
    agent_id: str | None = None,
    policy_key: str | None = None,
    severity: str | None = None,
    detection_method: str | None = None,
    review_status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    call_outcome: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ViolationSummaryResponse]:
    """List violations with operational investigation filters."""
    stmt = (
        select(Violation, Evaluation, Call)
        .join(Evaluation, Violation.evaluation_id == Evaluation.id)
        .join(Call, Evaluation.call_id == Call.id)
    )

    if call_id is not None:
        stmt = stmt.where(Call.id == call_id)
    if agent_id is not None:
        stmt = stmt.where(Call.agent_id == agent_id)
    if policy_key is not None:
        stmt = stmt.where(Evaluation.policy_key == policy_key)
    if severity is not None:
        stmt = stmt.where(Violation.severity == severity)
    if detection_method is not None:
        stmt = stmt.where(Violation.detection_method == detection_method)
    if review_status is not None:
        stmt = stmt.where(Violation.review_status == review_status)
    if date_from is not None:
        stmt = stmt.where(Violation.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Violation.created_at <= date_to)
    if call_outcome is not None:
        stmt = stmt.where(Call.aggregate_outcome == call_outcome)

    stmt = (
        stmt.order_by(Violation.created_at.desc(), Violation.id.asc()).limit(limit).offset(offset)
    )
    rows = session.execute(stmt).all()
    return [
        ViolationSummaryResponse(
            id=v.id,
            evaluation_id=v.evaluation_id,
            call_id=c.id,
            agent_id=c.agent_id,
            policy_id=v.policy_id,
            policy_key=e.policy_key,
            policy_version=e.policy_version,
            rule_id=v.rule_id,
            severity=v.severity,
            detection_method=v.detection_method,
            review_status=v.review_status,
            confidence=v.confidence,
            call_outcome=c.aggregate_outcome,
            created_at=v.created_at,
        )
        for v, e, c in rows
    ]


def _extract_bounded_transcript_context(
    transcript: Transcript | None,
    evidence_span: dict,
) -> list[TranscriptContextSegment]:
    if transcript is None or not transcript.segments_json:
        return []
    segments = transcript.segments_json
    seg_idx = evidence_span.get("segment_index")
    if isinstance(seg_idx, int) and 0 <= seg_idx < len(segments):
        start = max(0, seg_idx - 1)
        end = min(len(segments), seg_idx + 2)
    else:
        start = 0
        end = min(len(segments), 3)

    context: list[TranscriptContextSegment] = []
    for idx in range(start, end):
        seg = segments[idx]
        context.append(
            TranscriptContextSegment(
                segment_index=idx,
                speaker=str(seg.get("speaker", "unknown")),
                start_ms=seg.get("start_ms"),
                end_ms=seg.get("end_ms"),
                text=str(seg.get("text", "")),
            )
        )
    return context


def get_violation_detail(session: Session, violation_id: uuid.UUID) -> ViolationDetailResponse:
    """Return detailed violation with policy ref, bounded context, reviews, & relevant audit."""
    row = session.execute(
        select(Violation, Evaluation, Call, Transcript)
        .join(Evaluation, Violation.evaluation_id == Evaluation.id)
        .join(Call, Evaluation.call_id == Call.id)
        .outerjoin(Transcript, Violation.transcript_id == Transcript.id)
        .where(Violation.id == violation_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found.")

    violation, evaluation, call, transcript = row

    decisions = list(
        session.scalars(
            select(ReviewDecision)
            .where(ReviewDecision.violation_id == violation.id)
            .order_by(ReviewDecision.sequence_number.asc())
        ).all()
    )

    # Retrieve only audit events directly related to this violation + evaluation/call accept.
    audit_rows = list(
        session.scalars(
            select(AuditLog)
            .where(
                or_(
                    AuditLog.violation_id == violation.id,
                    and_(
                        AuditLog.entity_type == "evaluation",
                        AuditLog.entity_id == evaluation.id,
                    ),
                    and_(
                        AuditLog.call_id == call.id,
                        AuditLog.event_type == AuditEventType.CALL_ACCEPTED.value,
                    ),
                )
            )
            .order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        ).all()
    )

    return ViolationDetailResponse(
        id=violation.id,
        evaluation_id=evaluation.id,
        call_id=call.id,
        agent_id=call.agent_id,
        policy_id=violation.policy_id,
        policy_key=evaluation.policy_key,
        policy_version=evaluation.policy_version,
        policy_snapshot_json=evaluation.policy_snapshot_json,
        rule_id=violation.rule_id,
        severity=violation.severity,
        detection_method=violation.detection_method,
        confidence=violation.confidence,
        requires_review=violation.requires_review,
        evaluation_outcome=evaluation.outcome,
        call_outcome=call.aggregate_outcome,
        review_status=violation.review_status,
        evidence_span=violation.evidence_span,
        rationale=violation.rationale,
        transcript_context=_extract_bounded_transcript_context(
            transcript, violation.evidence_span or {}
        ),
        review_decisions=[_to_decision_response(d) for d in decisions],
        audit_events=[to_audit_event_response(a) for a in audit_rows],
        created_at=violation.created_at,
    )


def submit_review_decision(
    session: Session,
    violation_id: uuid.UUID,
    payload: ReviewDecisionCreateRequest,
    auth: AuthContext,
    trace_id: str,
    settings: Settings,
) -> ReviewDecisionResponse:
    """Append an immutable ReviewDecision with CAS concurrency & revision guards."""
    if payload.notes is not None and len(payload.notes) > settings.max_review_comment_chars:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Review comments exceed maximum length of "
                f"{settings.max_review_comment_chars} characters."
            ),
        )

    row = session.execute(
        select(Violation, Evaluation)
        .join(Evaluation, Violation.evaluation_id == Evaluation.id)
        .where(Violation.id == violation_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found.")

    violation, evaluation = row

    latest_decision = session.scalar(
        select(ReviewDecision)
        .where(ReviewDecision.violation_id == violation.id)
        .order_by(ReviewDecision.sequence_number.desc())
        .limit(1)
    )
    current_seq = latest_decision.sequence_number if latest_decision else 0

    if not payload.allow_revision:
        if violation.review_status != ReviewStatus.PENDING_REVIEW.value or current_seq != 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Violation already has a review decision; "
                    "use allow_revision=true with expected_current_status and "
                    "expected_sequence_number to record a revision."
                ),
            )
        expected_status = ReviewStatus.PENDING_REVIEW.value
        next_seq = 1
        previous_id = None
        event_type = AuditEventType.REVIEW_DECISION_CREATED.value
    else:
        if payload.expected_current_status is None or payload.expected_sequence_number is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "allow_revision=true requires both expected_current_status "
                    "and expected_sequence_number."
                ),
            )
        if (
            violation.review_status != payload.expected_current_status.value
            or current_seq != payload.expected_sequence_number
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Review state or sequence number changed concurrently.",
            )
        expected_status = payload.expected_current_status.value
        next_seq = payload.expected_sequence_number + 1
        previous_id = latest_decision.id if latest_decision else None
        event_type = AuditEventType.REVIEW_DECISION_REVISED.value

    new_status = payload.decision.value
    decision = ReviewDecision(
        id=uuid.uuid4(),
        violation_id=violation.id,
        reviewer_id=auth.subject,
        reviewer_role=auth.role.value,
        decision=new_status,
        notes=payload.notes.strip() if payload.notes else None,
        sequence_number=next_seq,
        previous_decision_id=previous_id,
    )

    try:
        cas_res = session.execute(
            update(Violation)
            .where(
                Violation.id == violation.id,
                Violation.review_status == expected_status,
            )
            .values(review_status=new_status)
        )
        if cas_res.rowcount != 1:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent review decision conflict.",
            )

        session.add(decision)
        session.flush()
        session.add(
            AuditLog(
                call_id=evaluation.call_id,
                violation_id=violation.id,
                entity_type="violation",
                entity_id=violation.id,
                trace_id=trace_id,
                event_type=event_type,
                actor=auth.subject,
                payload_json={
                    "decision_id": str(decision.id),
                    "decision": new_status,
                    "previous_status": expected_status,
                    "sequence_number": next_seq,
                    "previous_decision_id": str(previous_id) if previous_id else None,
                    "reviewer_role": auth.role.value,
                },
            )
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent review decision conflict.",
        ) from None

    session.refresh(decision)
    return _to_decision_response(decision)
