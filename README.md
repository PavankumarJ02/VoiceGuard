# VoiceGuard

**AI Voice Agent Safety, Compliance & Invariant Verification Platform**  
*Built for the Yubi Engineering Campus Challenge (Problem 4 — 100,000+ Daily Calls Scale).*

VoiceGuard audits autonomous voice-agent conversations against versioned compliance policies with **fail-closed safety guarantees**, **deterministic rule enforcement**, **cryptographic audio verification**, **append-only audit trails**, and a **human-in-the-loop operations dashboard**.

---

## System Architecture

```mermaid
flowchart LR
    Callers["Voice Agents / Telephony Webhooks"] -->|"POST /api/v1/calls (Idempotency-Key)"| API["FastAPI Ingestion API"]
    API -->|"Atomic TX: Call + Outbox Job"| PG[("PostgreSQL 16")]
    API -->|"Raw Audio (.wav/.mp3)"| Store["AudioStorageBackend (Local / S3)"]
    API -->|"Dispatch Task"| Redis[("Redis 7 Broker")]
    Redis --> Worker["Celery Worker"]
    Worker -->|"SHA-256 Check + STT"| STT["TranscriptionProvider"]
    Worker -->|"Rule Match"| Det["DeterministicPolicyEngine"]
    Worker -->|"Structured JSON + Prompt Guard"| LLM["LLMEvaluatorProvider (Optional)"]
    Det & LLM --> Reconciler["Fail-Closed EvaluationReconciler"]
    Reconciler -->|"Violations + AuditLog"| PG
    UI["Next.js 15 Compliance Desk"] -->|"/api/bff/* (Server-Only RBAC)"| API
```

### Core Engineering Pillars
- **Idempotent Ingestion & Outbox Recovery:** `POST /api/v1/calls` requires `Idempotency-Key` and persists the call and a `pending_dispatch` job atomically before queuing. `dispatch_pending_jobs` recovers crash-gap jobs automatically.
- **Deterministic + Hybrid Fail-Closed Evaluation:** `DeterministicPolicyEngine` enforces `prohibited_phrases`, `mandatory_disclosures`, and `prohibited_pii_requests` with zero LLM dependency. Optional `LLMEvaluatorProvider` isolates transcripts in `<UNTRUSTED_TRANSCRIPT_DATA>` tags and rejects ungrounded or inconsistent JSON (`needs_review` / `evaluation_failed` — never defaults to `compliant`).
- **Cryptographic Audio Integrity:** Uploaded audio is stored outside PostgreSQL (`AudioStorageBackend`), verified via SHA-256 before transcription, and chained automatically into evaluation.
- **Least-Privilege RBAC & Sequenced Human Review:** Constant-time `X-API-Key` verification across `ingestion_client`, `compliance_reviewer`, `compliance_admin`, and `system_admin`, with compare-and-swap (CAS) concurrency guards on review revisions and job retries.
- **Enterprise Operations Dashboard (`frontend/`):** Next.js 15 + TypeScript + Tailwind CSS UI communicating strictly through a server-side BFF proxy (`/api/bff/*`) so API keys never reach browser code.

---

## Quick Start: One-Command Docker Demo

Starts PostgreSQL 16, Redis 7, runs Alembic migrations (`0001`–`0006`) via a one-shot `migrate` service, launches `api` (`:8000`), `worker`, `dashboard` (`:3000`), and executes `sample-workflow` end-to-end:

```bash
docker compose --profile demo up --build --exit-code-from sample-workflow
```

Run the persistent stack only (`API` on `http://localhost:8000/docs`, `Dashboard` on `http://localhost:3000`):

```bash
docker compose up -d --build
```

---

## Production Deployment Architecture

To run VoiceGuard in real-world industry production with live contact-center conversations:
1. **Telephony Integration:** Forward completed call recordings or transcripts from Twilio, Amazon Connect, Genesys, or LiveKit to `POST /api/v1/calls` using the provider's call SID as `Idempotency-Key`.
2. **Speech-to-Text (`TranscriptionProvider`):** Set `TRANSCRIPTION_PROVIDER=openai_compatible` and point `TRANSCRIPTION_API_URL` to a self-hosted Faster-Whisper / WhisperX cluster or managed diarized ASR endpoint.
3. **Policy Mode (`LLMEvaluatorProvider`):** Keep `LLM_PROVIDER=disabled` for 100% deterministic, auditable compliance rules, or set `LLM_PROVIDER=openai_compatible` for hybrid semantic checks.
4. **Storage, Secrets & Observability:** Swap `LocalAudioStorageBackend` ([storage.py](src/voiceguard/services/storage.py)) for encrypted S3/GCS storage, inject secrets from a vault/secrets manager behind HTTPS + OIDC/SSO, and set `OTEL_EXPORTER_OTLP_ENDPOINT` for OpenTelemetry traces and metrics.

---

## Local Setup & Verification

```bash
cp .env.example .env
uv venv --python 3.12
uv pip install -e ".[dev]"

# Backend & Invariant Verification
ruff check src tests alembic benchmarks scripts
pytest -v
alembic heads
alembic upgrade head --sql
python scripts/check_repo_hygiene.py
python scripts/run_sample_workflow.py --in-process

# Frontend Checks
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

---

## Key Environment Variables

| Scope | Variables |
| :--- | :--- |
| **Auth & RBAC** | `API_KEY`, `COMPLIANCE_ADMIN_API_KEY`, `COMPLIANCE_REVIEWER_API_KEY`, `SYSTEM_ADMIN_API_KEY` |
| **Data & Queue** | `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_QUEUE_NAME` |
| **Evaluators** | `LLM_PROVIDER` (`disabled` \| `openai_compatible`), `TRANSCRIPTION_PROVIDER` (`disabled` \| `openai_compatible`) |
| **Telemetry** | `OTEL_ENABLED`, `OTEL_EXPORTER_OTLP_ENDPOINT` |
| **Dashboard BFF** | `VOICEGUARD_API_URL`, `VOICEGUARD_DASHBOARD_ROLE`, `VOICEGUARD_REVIEWER_API_KEY`, `VOICEGUARD_COMPLIANCE_ADMIN_API_KEY`, `VOICEGUARD_SYSTEM_ADMIN_API_KEY` |

---

## Benchmarks & Known Limitations

- `dev_v1` (`--workload smoke`, 16 items, deterministic providers): `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `p50=0.054 ms`, `p95=0.353 ms`, `throughput=13698.63 req/s` (persisted to PostgreSQL via Docker Compose).
- `holdout_v1` (`--workload small`, 104 items, deterministic providers): `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `p50=0.052 ms`, `p95=0.198 ms`, `throughput=13009.27 req/s`.
- **Limitations:** Benchmarks used deterministic/disabled providers rather than live Whisper/LLM endpoints; `medium`/`stress`/`extended` Locust workloads were not executed locally; `VOICEGUARD_DASHBOARD_ROLE` is a server-configured demo role rather than full OIDC/SSO.

---

## Documentation Index

- [Submission Report](SUBMISSION.md) | [Architecture](docs/architecture.md) | [API Reference](docs/api_reference.md)
- [Database Schema](docs/database_schema.md) | [Testing Strategy](docs/testing_strategy.md) | [Threat Model](docs/threat_model.md)
- [Release Checklist](docs/release_checklist.md) | [Development Log](docs/development_log.md) | [AI Assistance Audit](docs/ai_assistance_audit.md)
