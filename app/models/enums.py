"""Domain enums for Phase 2 ingestion, jobs, audit events, and auth roles."""

from enum import StrEnum


class CallSourceType(StrEnum):
    """Supported ingestion source types for a call."""

    TRANSCRIPT = "transcript"
    AUDIO_PENDING = "audio_pending"


class CallStatus(StrEnum):
    """Lifecycle status of an ingested call in Phase 2."""

    ACCEPTED = "accepted"
    PENDING_AUDIO = "pending_audio"
    PENDING_TRANSCRIPTION = "pending_transcription"
    QUEUED = "queued"
    ENQUEUE_FAILED = "enqueue_failed"
    PROCESSING = "processing"
    INGESTED = "ingested"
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


class ActorRole(StrEnum):
    """Authorization roles for future RBAC expansion."""

    INGESTION_CLIENT = "ingestion_client"
    REVIEWER = "reviewer"
    ADMIN = "admin"
