# VoiceGuard

AI Voice Agent Safety and Compliance Monitoring Platform.

## Implemented Phases

- **Phase 1 — Project Foundation:** FastAPI service, `/health` & `/ready`, Pydantic settings, structured JSON + OpenTelemetry logging, SQLAlchemy 2.x + Alembic, Redis probe, Docker Compose.
- **Phase 2 — Core Ingestion Backend:**
  - `X-API-Key` authentication (`require_api_key`) with role/scope-ready `AuthContext`.
  - `POST /api/v1/calls`, `POST /api/v1/calls/{call_id}/transcript`, `POST /api/v1/calls/{call_id}/audio`, `GET /api/v1/calls/{call_id}`.
  - Durable transactional outbox (`ProcessingJob` initialized as `pending_dispatch` in the same DB transaction as `Call` and `AuditLog`), post-commit dispatch, `dispatch_pending_jobs` recovery, and idempotent Celery worker (`at-least-once` delivery).
- **Phase 3 — Hybrid Safety Evaluation:**
  - Versioned policy management (`POST /api/v1/policies`, `GET /api/v1/policies`, `PATCH /api/v1/policies/{policy_id}/status`) with concurrency-safe versioning and immutable policy snapshots.
  - Deterministic policy engine (`prohibited_phrases`, `mandatory_disclosures`, `prohibited_pii_requests`).
  - Replaceable LLM safety evaluator (`LLMEvaluatorProvider`) with untrusted-data framing, strict Pydantic JSON validation, and transcript/policy evidence verification.
  - Explicit result reconciliation (`compliant`, `flagged`, `needs_review`, `evaluation_failed`) and deterministic call-level aggregation (`evaluation_failed > needs_review > flagged > compliant`).
- **Phase 4 — Audit Management, Human Review & Failure Recovery:**
  - Environment-configured least-privilege RBAC (`ingestion_client`, `compliance_reviewer`, `compliance_admin`, `system_admin`).
  - Read-only chronological call audit trail (`GET /api/v1/calls/{call_id}/audit-logs`).
  - Filtered violation investigation (`GET /api/v1/violations`) and detailed violation view (`GET /api/v1/violations/{violation_id}`) with bounded transcript context and direct violation/evaluation audit events.
  - Append-only human review decisions (`POST /api/v1/violations/{violation_id}/review`) with explicit `pending_review`, `confirmed`, `dismissed`, `escalated` states and CAS revision safety.
  - Failed/stale job inspection (`GET /api/v1/jobs`) and CAS-guarded retry recovery (`POST /api/v1/jobs/{job_id}/retry`).
- **Phase 5 — Enterprise Monitoring Dashboard (`frontend/`):**
  - Read-only SQL-aggregated analytics endpoints under `/api/v1/dashboard/*` (`overview`, `calls`, `calls/{call_id}`, `system-health`, `benchmarks`).
  - Next.js 15 + TypeScript + Tailwind CSS dashboard (`Overview`, `Call Explorer`, `Call Investigation`, `Policy Management`, `System Health`, `Benchmark Reports`).
  - Server-side BFF proxy (`/api/bff/*`) using `VOICEGUARD_DASHBOARD_ROLE` and server-only role API keys; production deployments must use real OIDC/SSO identity and authorization.
- **Phase 6 — Transcription, Benchmarking & Observability:**
  - Configurable `TranscriptionProvider` (`disabled` or `openai_compatible`) with SHA-256 stored-audio integrity verification before transcription and automatic `EVALUATION_PREP` job chaining.
  - Versioned `dev_v1` and `holdout_v1` datasets, `(conversation_id, policy_rule_id)` benchmark runner (`--output-json` without DB or `--persist` with PostgreSQL), and Locust load scenarios (`benchmarks/locustfile.py`).
  - Sanitized OpenTelemetry metrics (`app/core/metrics.py`) with optional OTLP HTTP export (`OTEL_EXPORTER_OTLP_ENDPOINT`).

## Local Setup (Python 3.12 + `uv`)

1. Copy the environment template:

```bash
cp .env.example .env
```

2. Create a Python 3.12 virtual environment and install pinned dependencies:

```bash
uv venv --python 3.12
uv pip install -e ".[dev]"
```

3. Run database migrations (requires a running PostgreSQL instance matching `DATABASE_URL`):

```bash
uv run alembic upgrade head
```

4. Start the FastAPI server and Celery worker:

```bash
uv run uvicorn app.main:app --reload
uv run celery -A app.worker.celery_app:celery_app worker --loglevel=INFO
```

## Docker Compose Startup

Start PostgreSQL, Redis, the VoiceGuard API, and the Celery worker:

```bash
docker compose up -d --build
docker compose exec api alembic upgrade head
```

Check service health:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

## Development Checks

```bash
uv run ruff check app tests alembic
uv run pytest -v
```

## Phase 6 Local Benchmark Outcomes & Limitations

Executed locally in `output-json` mode (local JSON report only; not persisted to PostgreSQL):

- `dev_v1` (`--workload smoke`, `workload_size=16`, deterministic mock providers): `tp=10, fp=0, tn=32, fn=0`, `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `needs_review_pairs=6`, `error_count=2`, `p50=0.058 ms`, `p95=0.219 ms`, `throughput=14456.09 req/s`.
- `holdout_v1` (`--workload small`, `workload_size=104`, deterministic mock providers): `tp=52, fp=0, tn=221, fn=0`, `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `needs_review_pairs=39`, `error_count=13`, `p50=0.052 ms`, `p95=0.198 ms`, `throughput=13009.27 req/s`.

**Explicit limitations:**
- Mock/deterministic providers only (`used_mock_providers=true`).
- Local in-process measurement only (no PostgreSQL, Redis, Celery worker, or HTTP network hop).
- Not proof of live Whisper/LLM performance, accuracy, or 100,000-calls/day infrastructure capacity.
- `medium` (1,000), `stress` (5,000), and `extended` (10,000) Locust/load workloads were not run locally.
