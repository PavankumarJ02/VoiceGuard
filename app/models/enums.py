"""Domain enums for VoiceGuard ingestion, jobs, policies, evaluations, and audit events."""

from enum import StrEnum


class CallSourceType(StrEnum):
    """Supported ingestion source types for a call."""

    TRANSCRIPT = "transcript"
    AUDIO_PENDING = "audio_pending"


class CallStatus(StrEnum):
    """Lifecycle and aggregate evaluation status of a call."""

    ACCEPTED = "accepted"
    PENDING_AUDIO = "pending_audio"
    PENDING_TRANSCRIPTION = "pending_transcription"
    QUEUED = "queued"
    ENQUEUE_FAILED = "enqueue_failed"
    PROCESSING = "processing"
    INGESTED = "ingested"
    COMPLIANT = "compliant"
    FLAGGED = "flagged"
    NEEDS_REVIEW = "needs_review"
    EVALUATION_FAILED = "evaluation_failed"
    FAILED = "failed"


class JobType(StrEnum):
    """Durable background job types."""

    TRANSCRIPTION = "transcription"
    EVALUATION_PREP = "evaluation_prep"


class JobStatus(StrEnum):
    """Durable processing job lifecycle states (outbox + worker)."""

    PENDING_DISPATCH = "pending_dispatch"
    ENQUEUED = "enqueued"
    ENQUEUE_FAILED = "enqueue_failed"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RuleType(StrEnum):
    """Supported deterministic policy rule types."""

    PROHIBITED_PHRASES = "prohibited_phrases"
    MANDATORY_DISCLOSURES = "mandatory_disclosures"
    PROHIBITED_PII_REQUESTS = "prohibited_pii_requests"


class Severity(StrEnum):
    """Configurable policy/violation severity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DetectionMethod(StrEnum):
    """How a finding or violation was detected."""

    DETERMINISTIC = "deterministic"
    LLM = "llm"


class EvaluationStatus(StrEnum):
    """Execution status of a policy-level evaluation."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationOutcome(StrEnum):
    """Explicit evaluation and call-aggregate outcomes."""

    COMPLIANT = "compliant"
    FLAGGED = "flagged"
    NEEDS_REVIEW = "needs_review"
    EVALUATION_FAILED = "evaluation_failed"


class AuditEventType(StrEnum):
    """Structured audit log event types."""

    CALL_ACCEPTED = "call_accepted"
    TRANSCRIPT_ATTACHED = "transcript_attached"
    AUDIO_UPLOADED = "audio_uploaded"
    JOB_CREATED = "job_created"
    JOB_ENQUEUED = "job_enqueued"
    JOB_ENQUEUE_FAILED = "job_enqueue_failed"
    JOB_STARTED = "job_started"
    JOB_COMPLETED = "job_completed"
    JOB_FAILED = "job_failed"
    POLICY_CREATED = "policy_created"
    POLICY_VERSION_CREATED = "policy_version_created"
    POLICY_STATUS_CHANGED = "policy_status_changed"
    EVALUATION_STARTED = "evaluation_started"
    EVALUATION_COMPLETED = "evaluation_completed"
    EVALUATION_FAILED = "evaluation_failed"
    VIOLATION_RECORDED = "violation_recorded"
    REVIEW_DECISION_CREATED = "review_decision_created"
    REVIEW_DECISION_REVISED = "review_decision_revised"
    JOB_RETRY_REQUESTED = "job_retry_requested"
    JOB_RETRY_DISPATCHED = "job_retry_dispatched"
    JOB_RETRY_FAILED = "job_retry_failed"


class ReviewStatus(StrEnum):
    """Explicit human review lifecycle states for a violation."""

    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    ESCALATED = "escalated"


class ReviewDecisionChoice(StrEnum):
    """Valid human review decision values."""

    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    ESCALATED = "escalated"


class ActorRole(StrEnum):
    """Explicit least-privilege RBAC roles."""

    INGESTION_CLIENT = "ingestion_client"
    COMPLIANCE_REVIEWER = "compliance_reviewer"
    COMPLIANCE_ADMIN = "compliance_admin"
    SYSTEM_ADMIN = "system_admin"
