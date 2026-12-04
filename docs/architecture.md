# VoiceGuard Architecture

## Component Overview

```mermaid
flowchart LR
  Client[Voice Agent / Ingestion Client] -->|X-API-Key + Idempotency-Key| API[FastAPI API]
  API -->|Transactional Outbox| PG[(PostgreSQL)]
  API -->|Audio Bytes| Storage[AudioStorageBackend]
  API -->|Post-Commit Dispatch| Redis[(Redis / Celery Broker)]
  Redis --> Worker[Celery Worker]
  Worker -->|Read + SHA-256 Verify| Storage
  Worker -->|Optional Whisper| Trans[TranscriptionProvider]
  Worker -->|Rules + Optional LLM| Eval[Hybrid Safety Pipeline]
  Eval --> PG
  Browser[Compliance User] -->|Same-Origin| BFF[Next.js BFF Proxy]
  BFF -->|Server-Only X-API-Key| API
```

## End-to-End Data Flow

1. **Idempotent Ingestion:** `POST /api/v1/calls` validates payloads, computes a canonical SHA-256 `request_fingerprint`, and persists `Call`, optional `Transcript`, `ProcessingJob` (`pending_dispatch`), and `AuditLog` (`call_accepted`, `job_created`) inside one database transaction.
2. **Durable Outbox & Recovery:** After `commit()`, `JobDispatcher` enqueues the job and records `job_enqueued` (or `job_enqueue_failed` on broker failure). `dispatch_pending_jobs` recovers `pending_dispatch` / `enqueue_failed` jobs, providing at-least-once delivery with idempotent worker execution.
3. **Audio Transcription & Integrity:** `JobType.TRANSCRIPTION` reads audio from `AudioStorageBackend`, verifies SHA-256 against `AudioAsset.checksum_sha256` before calling `TranscriptionProvider`, persists `Transcript`, and chains `JobType.EVALUATION_PREP`.
4. **Hybrid Evaluation & Reconciliation:** Each active `Policy` is evaluated independently by `DeterministicPolicyEngine` and optional `LLMEvaluatorProvider`. `EvaluationReconciler` enforces `INV-04` (critical deterministic violations cannot be overridden) and `INV-05` (evaluator failures/timeouts/invalid outputs never become `compliant`). Call-level aggregation applies deterministic precedence: `evaluation_failed > needs_review > flagged > compliant`.
5. **Audit & Human Review:** Append-only `AuditLog` and sequenced `ReviewDecision` (`pending_review`, `confirmed`, `dismissed`, `escalated`) preserve complete evidence and history.
6. **Dashboard BFF Security Model:** The Next.js dashboard communicates only with `/api/bff/*`, which resolves `VOICEGUARD_DASHBOARD_ROLE` and server-only API keys from `process.env`. Browser code never receives backend keys or role-escalation controls.
