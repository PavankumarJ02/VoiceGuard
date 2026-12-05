# VoiceGuard — Submission Document

- **Problem Number & Title:** Problem 4 - AI Voice Agent Safety & Invariant Verification
- **Candidate Name:** J PAVAN KUMAR
- **Institution & Roll Identifier:** VIT-AP University | 23BCE9309
- **GitHub Repository Link:** https://github.com/PavankumarJ02/VoiceGuard
- **Target Commit Hash:** `215fc3af5d93535e97b81b43091375f41e6edda3`

## 1. Problem Definition

Enterprises deploying AI voice agents face regulatory and financial liability when agents make unauthorized guarantees, omit mandatory disclosures, or solicit sensitive PII (CVV, PIN, SSN). Raw LLM-only moderation is non-deterministic, vulnerable to prompt injection, and often loses evidence traceability. Conversely, naive synchronous pipelines risk duplicate call records, queue-to-database crash gaps, and silent "compliant" defaults when models fail.

## 2. Solution Approach with Use Case

**VoiceGuard** provides an auditable, fail-closed safety and compliance platform. Consider a financial-services voice call where an agent promises a "guaranteed return" while omitting a recording disclaimer:
1. The ingestion API validates the request, persists the call and a `pending_dispatch` job atomically, and queues asynchronous processing.
2. If audio was uploaded, a transcription worker verifies SHA-256 integrity and generates structured segments via a configurable `TranscriptionProvider`.
3. A hybrid pipeline evaluates active versioned policies: `DeterministicPolicyEngine` catches exact rule matches, while an optional `LLMEvaluatorProvider` returns strictly validated JSON anchored to transcript segments.
4. `EvaluationReconciler` flags the call with persisted `Violation` evidence and routes it to human compliance reviewers, preserving an append-only `AuditLog`.

## 3. User Interface Design

The Next.js 15 + TypeScript + Tailwind CSS dashboard (`frontend/`) connects exclusively through a server-side BFF proxy (`/api/bff/*`) so API keys never reach browser code:
- **Overview (`/`):** SQL-aggregated KPIs (total, evaluated, flagged, critical findings, processing failures), UTC daily violation trend, and agent summary.
- **Call Explorer (`/calls`):** Paginated, deduplicated (`EXISTS`) call search and multi-facet filtering.
- **Call Investigation (`/calls/[callId]`):** Safe inert transcript viewer highlighting persisted `evidence_span` segments, audit trail, review history, and role-gated review actions.
- **Policy Management (`/policies`):** Immutable versioned policy listing with `compliance_admin`-only creation and status toggling.
- **System Health (`/system-health`):** Live API/PostgreSQL/Redis probes, honest `"unavailable"` queue depth when Redis is unreachable, persisted latency, and `system_admin`-only job retry.
- **Benchmark Reports (`/benchmarks`):** Displays persisted `BenchmarkRun` rows or an honest `"No benchmark runs recorded yet"` empty state.

## 4. System Architecture & Technical Approach

- **Backend (`src/voiceguard/`):** Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic (`0001`–`0006`), Pydantic v2, Redis, Celery, structlog, and OpenTelemetry (`MeterProvider` + optional OTLP HTTP export with allowlisted low-cardinality labels).
- **Decoupled Storage & Queuing:** Audio bytes are stored outside PostgreSQL via `AudioStorageBackend` (`LocalAudioStorageBackend` for dev). Database writes precede Celery dispatch, with `dispatch_pending_jobs` recovering crash-gap jobs.
- **RBAC:** Constant-time `X-API-Key` verification across `ingestion_client`, `compliance_reviewer`, `compliance_admin`, and `system_admin`.

## 5. Invariants, Concurrency & Edge Conditions

- **INV-01 / INV-06:** Unique DB constraints (`external_call_id`, `idempotency_key`, `uq_policies_policy_key_version`, `uq_review_decisions_violation_seq`) plus CAS updates prevent duplicate calls, policy-version collisions, and concurrent review/retry races.
- **INV-02 / INV-03:** Every accepted call and violation links to append-only `AuditLog` entries, `policy_id`, `transcript_id`, and `evidence_span`.
- **INV-04 / INV-05:** Critical deterministic violations cannot be overridden as `compliant`; LLM/transcription timeouts, corruption (`AudioChecksumMismatch`), or invalid outputs become `evaluation_failed` or `needs_review`.
- **INV-07 / INV-09 / INV-10:** Evaluations snapshot `policy_version` and `policy_snapshot_json`; retries reuse internal job keys; deterministic rules are 100% reproducible.

## 6. Empirical Benchmarks & Performance Metrics

Executed locally in `output-json` mode (in-process, deterministic mock providers, not persisted to PostgreSQL):
- `dev_v1` (`smoke`, 16 items): `tp=10, fp=0, tn=32, fn=0`, `precision=1.0, recall=1.0, f1_score=1.0`, `needs_review_pairs=6`, `error_count=2`, `p50=0.058 ms`, `p95=0.219 ms`, `throughput=14456.09 req/s`.
- `holdout_v1` (`small`, 104 items): `tp=52, fp=0, tn=221, fn=0`, `precision=1.0, recall=1.0, f1_score=1.0`, `needs_review_pairs=39`, `error_count=13`, `p50=0.052 ms`, `p95=0.198 ms`, `throughput=13009.27 req/s`.
- **Limitations:** `medium`/`stress`/`extended` Locust workloads and live Whisper/LLM calls were not run (deterministic/disabled providers used; full Docker Compose stack, PostgreSQL persistence, Redis, Celery worker, and dashboard were verified end-to-end).

## 7. Trade-Off Analysis & Scalability Limits

- **10x Bottlenecks:** Single-host `LocalAudioStorageBackend` filesystem I/O; single PostgreSQL primary handling ingestion writes and dashboard analytics; sequential per-policy evaluation inside one Celery task; single server-configured `VOICEGUARD_DASHBOARD_ROLE`.
- **Remediation Architecture:** Swap `AudioStorageBackend` for S3/GCS with KMS; add PostgreSQL read replicas and PgBouncer; fan out per-policy evaluations across horizontal Celery worker queues; front the Next.js BFF with OIDC/SSO, TLS, and CORS/TrustedHost allowlists.

## 8. AI Assistance Audit Log

Codex and Google Antigravity assisted with scaffolding, test generation, and documentation under human-approved phase plans. During Phase 3 review, a critical semantic flaw was diagnosed: an LLM could return `verdict="violation"` with zero findings (creating a flagged call with no persisted violation) or `compliant` with findings/mismatched severity. `validate_llm_output_and_evidence` was hardened to reject semantically inconsistent outputs as `INVALID_OUTPUT`, routing them safely to `needs_review`.
