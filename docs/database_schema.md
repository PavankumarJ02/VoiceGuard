# VoiceGuard Database Schema

All primary keys use UUIDs (`postgresql.UUID(as_uuid=True)`), and constraint names follow deterministic SQLAlchemy `MetaData` naming conventions.

## Tables

1. **`calls`** — Accepted call metadata (`external_call_id` unique, `idempotency_key` unique, `agent_id`, `conversation_timestamp`, `customer_reference`, `source_type`, `status`, `aggregate_outcome`, `trace_id`, `request_fingerprint`, `created_at` indexed).
2. **`transcripts`** — Immutable structured transcript segments (`call_id` unique FK, `language`, `provider_name`, `model_name`, `segments_json` JSONB, `content_hash` indexed).
3. **`audio_assets`** — Off-DB audio metadata (`call_id` unique FK, `storage_backend`, `storage_key` unique, `checksum_sha256`, `media_type`, `size_bytes`, `duration_seconds`). Never stores raw audio bytes.
4. **`processing_jobs`** — Durable outbox & worker jobs (`call_id` FK, `job_type`, `idempotency_key` unique, `status`, `attempts`, `max_attempts`, `retry_count`, `last_retried_by`, `last_retried_at`, `queue_task_id`, `error_code`, `error_message`).
5. **`policies`** — Versioned policies (`(policy_key, version)` unique constraint, `definition_json` JSONB, `is_active` indexed).
6. **`evaluations`** — Per-policy evaluation records (`call_id` FK, `policy_id` FK, `transcript_id` FK, `policy_key`, `policy_version`, `policy_snapshot_json` JSONB, `idempotency_key` unique, `status`, `outcome`, `confidence`, `llm_provider`, `llm_model`, `prompt_version`, `deterministic_result_json`, `llm_result_json`).
7. **`violations`** — Evidence-backed findings (`evaluation_id` FK, `policy_id` FK, `transcript_id` FK, `rule_id`, `detection_method`, `severity`, `review_status` indexed, `confidence`, `requires_review`, `evidence_span` JSONB, `rationale`).
8. **`review_decisions`** — Append-only review history (`violation_id` FK, `(violation_id, sequence_number)` unique constraint, `previous_decision_id` self-FK, `reviewer_id`, `reviewer_role`, `decision`, `notes`, `reviewed_at`).
9. **`audit_logs`** — Append-only audit trail (`call_id` FK, `violation_id` FK, `processing_job_id` FK, `entity_type`, `entity_id`, `trace_id`, `event_type`, `actor`, `payload_json`, `created_at`).
10. **`benchmark_runs`** — Persisted evaluation & performance benchmark runs (`run_key` unique, `dataset_name`, `dataset_version`, `dataset_hash`, `config_hash`, `metric_methodology`, latency percentiles, `tp`/`fp`/`tn`/`fn`, `precision`/`recall`/`f1_score`).

## Alembic Migrations

- `0001_initial_foundation`: Core 7 tables.
- `0002_phase2_ingestion`: Ingestion columns, `audio_assets`, `processing_jobs`.
- `0003_phase3_evaluation`: `calls.aggregate_outcome`, `evaluations` & `violations` fields.
- `0004_phase4_audit_review_recovery`: Review sequencing, `audit_logs` target FKs, job retry metadata, composite indexes.
- `0005_phase5_dashboard_indexes`: `calls(created_at)` and `violations(created_at)` indexes.
- `0006_phase6_transcription_benchmarks`: `transcripts` provider metadata and `benchmark_runs`.
