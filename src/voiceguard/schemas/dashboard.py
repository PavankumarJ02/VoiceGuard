"""Pydantic response schemas for Phase 5 read-only dashboard analytics APIs."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from voiceguard.schemas.audit import AuditEventResponse
from voiceguard.schemas.reviews import ReviewDecisionResponse, TranscriptContextSegment


class ViolationTrendPoint(BaseModel):
    """Daily violation counts for a UTC date bucket."""

    date: str
    total: int
    critical: int


class AgentViolationSummary(BaseModel):
    """Agent-level call and violation summary."""

    agent_id: str
    total_calls: int
    flagged_calls: int
    violation_count: int


class DashboardOverviewResponse(BaseModel):
    """SQL-aggregated overview metrics for the dashboard."""

    total_calls: int
    evaluated_calls: int
    flagged_calls: int
    critical_findings: int
    processing_failures: int
    violation_trend: list[ViolationTrendPoint]
    agent_summary: list[AgentViolationSummary]


class CallExplorerItem(BaseModel):
    """Paginated call summary row (no raw transcript segments)."""

    id: uuid.UUID
    external_call_id: str
    agent_id: str
    source_type: str
    status: str
    aggregate_outcome: str | None = None
    conversation_timestamp: datetime
    language: str | None = None
    duration_seconds: float | None = None
    violation_count: int
    pending_review_count: int
    created_at: datetime


class CallExplorerResponse(BaseModel):
    """Paginated Call Explorer response."""

    items: list[CallExplorerItem]
    total: int
    limit: int
    offset: int


class CallEvaluationSummary(BaseModel):
    """Per-policy evaluation summary for Call Investigation."""

    id: uuid.UUID
    policy_id: uuid.UUID
    policy_key: str
    policy_version: int
    status: str
    outcome: str | None = None
    confidence: float | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    reconciliation_reason: str | None = None
    completed_at: datetime | None = None


class CallViolationInvestigationItem(BaseModel):
    """Persisted violation with evidence span and review decision history."""

    id: uuid.UUID
    evaluation_id: uuid.UUID
    policy_id: uuid.UUID
    policy_key: str
    policy_version: int
    rule_id: str
    severity: str
    detection_method: str
    confidence: float | None = None
    requires_review: bool
    evaluation_outcome: str | None = None
    review_status: str
    evidence_span: dict[str, Any]
    rationale: str
    review_decisions: list[ReviewDecisionResponse]
    created_at: datetime


class CallInvestigationResponse(BaseModel):
    """Safe, complete Call Investigation view."""

    id: uuid.UUID
    external_call_id: str
    agent_id: str
    source_type: str
    status: str
    aggregate_outcome: str | None = None
    conversation_timestamp: datetime
    trace_id: str
    language: str | None = None
    duration_seconds: float | None = None
    transcript_segments: list[TranscriptContextSegment]
    evaluations: list[CallEvaluationSummary]
    violations: list[CallViolationInvestigationItem]
    audit_events: list[AuditEventResponse]
    created_at: datetime
    updated_at: datetime


class ProcessingLatencyStats(BaseModel):
    """Latency computed strictly from persisted ProcessingJob timestamps."""

    avg_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None
    sample_count: int


class SystemHealthResponse(BaseModel):
    """Honest operational health response."""

    api_status: str
    api_status_note: str
    postgres_status: str
    redis_status: str
    queue_name: str
    queue_depth: int | str
    job_counts_by_state: dict[str, int]
    retryable_jobs_count: int
    processing_latency_ms: ProcessingLatencyStats


class BenchmarkReportsResponse(BaseModel):
    """Honest benchmark status until Phase 6 persists real benchmark runs."""

    status: str
    runs: list[dict[str, Any]]
