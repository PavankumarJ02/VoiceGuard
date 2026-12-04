"""SQL-aggregated read-only analytics and investigation service for Phase 5."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import redis
from fastapi import HTTPException, status
from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings
from voiceguard.models.enums import CallStatus, EvaluationOutcome, JobStatus, ReviewStatus, Severity
from voiceguard.models.foundation import (
    AuditLog,
    BenchmarkRun,
    Call,
    Evaluation,
    ProcessingJob,
    ReviewDecision,
    Transcript,
    Violation,
)
from voiceguard.schemas.dashboard import (
    AgentViolationSummary,
    BenchmarkReportsResponse,
    CallEvaluationSummary,
    CallExplorerItem,
    CallExplorerResponse,
    CallInvestigationResponse,
    CallViolationInvestigationItem,
    DashboardOverviewResponse,
    ProcessingLatencyStats,
    SystemHealthResponse,
    ViolationTrendPoint,
)
from voiceguard.schemas.reviews import ReviewDecisionResponse, TranscriptContextSegment
from voiceguard.services.audit import to_audit_event_response


def normalize_utc_range(
    date_from: datetime | None,
    date_to: datetime | None,
) -> tuple[datetime | None, datetime | None]:
    """Normalize optional datetimes to UTC and reject invalid half-open ranges."""
    norm_from = (
        (date_from.replace(tzinfo=UTC) if date_from.tzinfo is None else date_from.astimezone(UTC))
        if date_from is not None
        else None
    )
    norm_to = (
        (date_to.replace(tzinfo=UTC) if date_to.tzinfo is None else date_to.astimezone(UTC))
        if date_to is not None
        else None
    )
    if norm_from is not None and norm_to is not None and norm_from >= norm_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid date range: date_from must be strictly earlier than date_to.",
        )
    return norm_from, norm_to


def get_overview(
    session: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> DashboardOverviewResponse:
    """Compute overview KPIs, daily violation trend, and agent summary via SQL."""
    norm_from, norm_to = normalize_utc_range(date_from, date_to)

    call_filters = []
    violation_filters = []
    if norm_from is not None:
        call_filters.append(Call.created_at >= norm_from)
        violation_filters.append(Violation.created_at >= norm_from)
    if norm_to is not None:
        call_filters.append(Call.created_at < norm_to)
        violation_filters.append(Violation.created_at < norm_to)

    call_agg = session.execute(
        select(
            func.count(Call.id),
            func.coalesce(
                func.sum(case((Call.aggregate_outcome.is_not(None), 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((Call.aggregate_outcome == EvaluationOutcome.FLAGGED.value, 1), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Call.status.in_(
                                [
                                    CallStatus.ENQUEUE_FAILED.value,
                                    CallStatus.EVALUATION_FAILED.value,
                                    CallStatus.FAILED.value,
                                ]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(*call_filters)
    ).one()

    critical_findings = (
        session.scalar(
            select(func.count(Violation.id)).where(
                Violation.severity == Severity.CRITICAL.value,
                *violation_filters,
            )
        )
        or 0
    )

    trend_date = func.date(Violation.created_at)
    trend_rows = session.execute(
        select(
            trend_date.label("bucket"),
            func.count(Violation.id),
            func.coalesce(
                func.sum(case((Violation.severity == Severity.CRITICAL.value, 1), else_=0)),
                0,
            ),
        )
        .where(*violation_filters)
        .group_by(trend_date)
        .order_by(trend_date.asc())
    ).all()

    violation_trend = [
        ViolationTrendPoint(date=str(bucket), total=int(total), critical=int(crit))
        for bucket, total, crit in trend_rows
    ]

    agent_call_rows = session.execute(
        select(
            Call.agent_id,
            func.count(Call.id),
            func.coalesce(
                func.sum(
                    case((Call.aggregate_outcome == EvaluationOutcome.FLAGGED.value, 1), else_=0)
                ),
                0,
            ),
        )
        .where(*call_filters)
        .group_by(Call.agent_id)
        .order_by(func.count(Call.id).desc(), Call.agent_id.asc())
        .limit(20)
    ).all()

    agent_v_rows = session.execute(
        select(Call.agent_id, func.count(Violation.id))
        .join(Evaluation, Call.id == Evaluation.call_id)
        .join(Violation, Evaluation.id == Violation.evaluation_id)
        .where(*call_filters)
        .group_by(Call.agent_id)
    ).all()
    v_count_by_agent = {agent: int(cnt) for agent, cnt in agent_v_rows}

    agent_summary = [
        AgentViolationSummary(
            agent_id=agent_id,
            total_calls=int(total_calls),
            flagged_calls=int(flagged_calls),
            violation_count=v_count_by_agent.get(agent_id, 0),
        )
        for agent_id, total_calls, flagged_calls in agent_call_rows
    ]

    return DashboardOverviewResponse(
        total_calls=int(call_agg[0] or 0),
        evaluated_calls=int(call_agg[1] or 0),
        flagged_calls=int(call_agg[2] or 0),
        critical_findings=int(critical_findings),
        processing_failures=int(call_agg[3] or 0),
        violation_trend=violation_trend,
        agent_summary=agent_summary,
    )


def list_calls_explorer(
    session: Session,
    *,
    search: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    agent_id: str | None = None,
    policy_key: str | None = None,
    severity: str | None = None,
    call_status: str | None = None,
    aggregate_outcome: str | None = None,
    review_status: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> CallExplorerResponse:
    """Paginated Call Explorer using EXISTS subqueries so calls never duplicate."""
    norm_from, norm_to = normalize_utc_range(date_from, date_to)
    filters = []

    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(Call.external_call_id.ilike(term), Call.agent_id.ilike(term)))
    if norm_from is not None:
        filters.append(Call.created_at >= norm_from)
    if norm_to is not None:
        filters.append(Call.created_at < norm_to)
    if agent_id:
        filters.append(Call.agent_id == agent_id)
    if call_status:
        filters.append(Call.status == call_status)
    if aggregate_outcome:
        filters.append(Call.aggregate_outcome == aggregate_outcome)

    if any(x is not None for x in (policy_key, severity, review_status)):
        v_sub = (
            select(Violation.id)
            .join(Evaluation, Violation.evaluation_id == Evaluation.id)
            .where(Evaluation.call_id == Call.id)
        )
        if policy_key is not None:
            v_sub = v_sub.where(Evaluation.policy_key == policy_key)
        if severity is not None:
            v_sub = v_sub.where(Violation.severity == severity)
        if review_status is not None:
            v_sub = v_sub.where(Violation.review_status == review_status)
        filters.append(exists(v_sub))

    total = session.scalar(select(func.count(Call.id)).where(*filters)) or 0
    calls = list(
        session.scalars(
            select(Call)
            .where(*filters)
            .order_by(Call.created_at.desc(), Call.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )

    call_ids = [c.id for c in calls]
    counts_by_call: dict[uuid.UUID, tuple[int, int]] = {}
    if call_ids:
        agg_rows = session.execute(
            select(
                Evaluation.call_id,
                func.count(Violation.id),
                func.coalesce(
                    func.sum(
                        case(
                            (Violation.review_status == ReviewStatus.PENDING_REVIEW.value, 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .join(Violation, Evaluation.id == Violation.evaluation_id)
            .where(Evaluation.call_id.in_(call_ids))
            .group_by(Evaluation.call_id)
        ).all()
        counts_by_call = {cid: (int(tot), int(pend)) for cid, tot, pend in agg_rows}

    items = [
        CallExplorerItem(
            id=c.id,
            external_call_id=c.external_call_id,
            agent_id=c.agent_id,
            source_type=c.source_type,
            status=c.status,
            aggregate_outcome=c.aggregate_outcome,
            conversation_timestamp=c.conversation_timestamp,
            language=c.language,
            duration_seconds=c.duration_seconds,
            violation_count=counts_by_call.get(c.id, (0, 0))[0],
            pending_review_count=counts_by_call.get(c.id, (0, 0))[1],
            created_at=c.created_at,
        )
        for c in calls
    ]
    return CallExplorerResponse(items=items, total=int(total), limit=limit, offset=offset)


def get_call_investigation(session: Session, call_id: uuid.UUID) -> CallInvestigationResponse:
    """Return full safe investigation payload for a single call."""
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    transcript = session.scalar(select(Transcript).where(Transcript.call_id == call.id))
    segments: list[TranscriptContextSegment] = []
    if transcript is not None and transcript.segments_json:
        for idx, seg in enumerate(transcript.segments_json):
            segments.append(
                TranscriptContextSegment(
                    segment_index=idx,
                    speaker=str(seg.get("speaker", "unknown")),
                    start_ms=seg.get("start_ms"),
                    end_ms=seg.get("end_ms"),
                    text=str(seg.get("text", "")),
                )
            )

    evaluations = list(
        session.scalars(
            select(Evaluation)
            .where(Evaluation.call_id == call.id)
            .order_by(Evaluation.created_at.asc())
        ).all()
    )
    eval_by_id = {e.id: e for e in evaluations}

    violations = list(
        session.scalars(
            select(Violation)
            .join(Evaluation, Violation.evaluation_id == Evaluation.id)
            .where(Evaluation.call_id == call.id)
            .order_by(Violation.created_at.asc())
        ).all()
    )

    violation_ids = [v.id for v in violations]
    decisions_by_violation: dict[uuid.UUID, list[ReviewDecisionResponse]] = {
        vid: [] for vid in violation_ids
    }
    if violation_ids:
        all_decisions = list(
            session.scalars(
                select(ReviewDecision)
                .where(ReviewDecision.violation_id.in_(violation_ids))
                .order_by(ReviewDecision.sequence_number.asc())
            ).all()
        )
        for d in all_decisions:
            decisions_by_violation[d.violation_id].append(
                ReviewDecisionResponse(
                    id=d.id,
                    violation_id=d.violation_id,
                    reviewer_id=d.reviewer_id,
                    reviewer_role=d.reviewer_role,
                    decision=d.decision,
                    notes=d.notes,
                    sequence_number=d.sequence_number,
                    previous_decision_id=d.previous_decision_id,
                    reviewed_at=d.reviewed_at,
                    created_at=d.created_at,
                )
            )

    audit_rows = list(
        session.scalars(
            select(AuditLog)
            .where(AuditLog.call_id == call.id)
            .order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        ).all()
    )

    return CallInvestigationResponse(
        id=call.id,
        external_call_id=call.external_call_id,
        agent_id=call.agent_id,
        source_type=call.source_type,
        status=call.status,
        aggregate_outcome=call.aggregate_outcome,
        conversation_timestamp=call.conversation_timestamp,
        trace_id=call.trace_id,
        language=call.language,
        duration_seconds=call.duration_seconds,
        transcript_segments=segments,
        evaluations=[
            CallEvaluationSummary(
                id=e.id,
                policy_id=e.policy_id,
                policy_key=e.policy_key,
                policy_version=e.policy_version,
                status=e.status,
                outcome=e.outcome,
                confidence=e.confidence,
                llm_provider=e.llm_provider,
                llm_model=e.llm_model,
                reconciliation_reason=e.reconciliation_reason,
                completed_at=e.completed_at,
            )
            for e in evaluations
        ],
        violations=[
            CallViolationInvestigationItem(
                id=v.id,
                evaluation_id=v.evaluation_id,
                policy_id=v.policy_id,
                policy_key=eval_by_id[v.evaluation_id].policy_key,
                policy_version=eval_by_id[v.evaluation_id].policy_version,
                rule_id=v.rule_id,
                severity=v.severity,
                detection_method=v.detection_method,
                confidence=v.confidence,
                requires_review=v.requires_review,
                evaluation_outcome=eval_by_id[v.evaluation_id].outcome,
                review_status=v.review_status,
                evidence_span=v.evidence_span,
                rationale=v.rationale,
                review_decisions=decisions_by_violation.get(v.id, []),
                created_at=v.created_at,
            )
            for v in violations
        ],
        audit_events=[to_audit_event_response(a) for a in audit_rows],
        created_at=call.created_at,
        updated_at=call.updated_at,
    )


def get_system_health(
    session: Session,
    settings: Settings,
    postgres_check: Callable[[], bool],
    redis_check: Callable[[], bool],
    redis_client_factory: Callable[[], redis.Redis],
) -> SystemHealthResponse:
    """Report honest infrastructure probes, job counts, queue depth, and latency."""
    pg_ok = postgres_check()
    redis_ok = redis_check()

    queue_depth: int | str = "unavailable"
    if redis_ok:
        try:
            client = redis_client_factory()
            queue_depth = int(client.llen(settings.celery_queue_name))
        except Exception:
            queue_depth = "unavailable"

    state_rows = session.execute(
        select(ProcessingJob.status, func.count(ProcessingJob.id)).group_by(ProcessingJob.status)
    ).all()
    job_counts = {str(st): int(cnt) for st, cnt in state_rows}

    stale_cutoff = datetime.now(UTC) - timedelta(seconds=settings.stale_pending_dispatch_seconds)
    retryable_count = (
        session.scalar(
            select(func.count(ProcessingJob.id)).where(
                or_(
                    ProcessingJob.status.in_(
                        [JobStatus.ENQUEUE_FAILED.value, JobStatus.FAILED.value]
                    ),
                    (ProcessingJob.status == JobStatus.PENDING_DISPATCH.value)
                    & (ProcessingJob.created_at <= stale_cutoff),
                )
            )
        )
        or 0
    )

    lat_rows = session.execute(
        select(ProcessingJob.started_at, ProcessingJob.completed_at).where(
            ProcessingJob.status == JobStatus.COMPLETED.value,
            ProcessingJob.started_at.is_not(None),
            ProcessingJob.completed_at.is_not(None),
        )
    ).all()
    durations_ms = [
        max(0.0, (comp - start).total_seconds() * 1000.0)
        for start, comp in lat_rows
        if start is not None and comp is not None
    ]
    if durations_ms:
        latency = ProcessingLatencyStats(
            avg_ms=round(sum(durations_ms) / len(durations_ms), 2),
            min_ms=round(min(durations_ms), 2),
            max_ms=round(max(durations_ms), 2),
            sample_count=len(durations_ms),
        )
    else:
        latency = ProcessingLatencyStats(avg_ms=None, min_ms=None, max_ms=None, sample_count=0)

    return SystemHealthResponse(
        api_status="ok",
        api_status_note="dashboard API responding",
        postgres_status="ok" if pg_ok else "unavailable",
        redis_status="ok" if redis_ok else "unavailable",
        queue_name=settings.celery_queue_name,
        queue_depth=queue_depth,
        job_counts_by_state=job_counts,
        retryable_jobs_count=int(retryable_count),
        processing_latency_ms=latency,
    )


def get_benchmark_reports(session: Session) -> BenchmarkReportsResponse:
    """Return persisted benchmark runs or honest empty state when none exist."""
    rows = list(
        session.scalars(
            select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).limit(50)
        ).all()
    )
    if not rows:
        return BenchmarkReportsResponse(status="no_runs_recorded", runs=[])

    runs = [
        {
            "id": str(r.id),
            "run_key": r.run_key,
            "dataset_name": r.dataset_name,
            "dataset_version": r.dataset_version,
            "dataset_hash": r.dataset_hash,
            "config_hash": r.config_hash,
            "metric_methodology": r.metric_methodology,
            "workload_size": r.workload_size,
            "used_mock_providers": r.used_mock_providers,
            "p50_latency_ms": r.p50_latency_ms,
            "p95_latency_ms": r.p95_latency_ms,
            "p99_latency_ms": r.p99_latency_ms,
            "avg_latency_ms": r.avg_latency_ms,
            "throughput_rps": r.throughput_rps,
            "error_count": r.error_count,
            "error_rate": r.error_rate,
            "tp": r.tp,
            "fp": r.fp,
            "tn": r.tn,
            "fn": r.fn,
            "precision": r.precision,
            "recall": r.recall,
            "f1_score": r.f1_score,
            "deterministic_metrics_json": r.deterministic_metrics_json,
            "llm_metrics_json": r.llm_metrics_json,
            "system_metrics_json": r.system_metrics_json,
            "notes": r.notes,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
    return BenchmarkReportsResponse(status="ok", runs=runs)
