# VoiceGuard

Production-style AI Voice Agent Safety and Compliance Monitoring Platform for the **Yubi Engineering Campus Challenge**.

> **Status:** Challenge submission ready (verified locally with pytest, Vitest, Next.js build, and end-to-end Docker Compose with PostgreSQL, Redis, Alembic migrations, Celery worker, Next.js dashboard, and `sample-workflow`).

## Architecture Overview

VoiceGuard separates HTTP ingestion from asynchronous processing:
- **Backend (`src/voiceguard/`):** Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic (`0001`–`0006`), Pydantic v2, Redis, Celery, structlog, and OpenTelemetry.
- **Evaluation Pipeline:** Hybrid deterministic rule engine (`prohibited_phrases`, `mandatory_disclosures`, `prohibited_pii_requests`) + replaceable structured-JSON LLM evaluator (`disabled` by default; fail-closed).
- **Audit & Review:** Append-only `audit_logs`, sequenced `review_decisions` (`pending_review`, `confirmed`, `dismissed`, `escalated`), least-privilege API-key RBAC, and CAS-guarded job retries.
- **Dashboard (`frontend/`):** Next.js 15 + TypeScript + Tailwind CSS communicating exclusively through a server-side BFF proxy (`/api/bff/*`).

See [architecture.md](docs/architecture.md), [api_reference.md](docs/api_reference.md), [database_schema.md](docs/database_schema.md), [testing_strategy.md](docs/testing_strategy.md), [threat_model.md](docs/threat_model.md), and [ai_assistance_audit.md](docs/ai_assistance_audit.md).

## Prerequisites

- **Local:** Python 3.12 (`uv`), Node.js 24 (`npm`).
- **Containerized:** Docker & Docker Compose v2.

## One-Command Docker Demo (Clean Volume)

Starts `postgres`, `redis`, runs `migrate` (`alembic upgrade head`), starts `api`, `worker`, `dashboard`, and executes `sample-workflow` (synthetic deterministic violation with LLM/transcription disabled):

```bash
docker compose --profile demo up --build --exit-code-from sample-workflow
```

Full stack only (`API` on `:8000`, `Dashboard` on `:3000`):

```bash
docker compose up -d --build
```

## Local Setup & Verification

```bash
cp .env.example .env
uv venv --python 3.12
uv pip install -e ".[dev]"

# Backend checks
ruff check src tests alembic benchmarks scripts
pytest -v
alembic heads
alembic upgrade head --sql
python scripts/check_repo_hygiene.py
python scripts/run_sample_workflow.py --in-process

# Frontend checks
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

## Key Environment Variables

- `API_KEY`, `COMPLIANCE_ADMIN_API_KEY`, `COMPLIANCE_REVIEWER_API_KEY`, `SYSTEM_ADMIN_API_KEY`
- `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_QUEUE_NAME`
- `LLM_PROVIDER` (`disabled` | `openai_compatible`), `TRANSCRIPTION_PROVIDER` (`disabled` | `openai_compatible`)
- `OTEL_ENABLED`, `OTEL_EXPORTER_OTLP_ENDPOINT`
- Dashboard server-only (`frontend/.env.example`): `VOICEGUARD_API_URL`, `VOICEGUARD_DASHBOARD_ROLE`, `VOICEGUARD_REVIEWER_API_KEY`, `VOICEGUARD_COMPLIANCE_ADMIN_API_KEY`, `VOICEGUARD_SYSTEM_ADMIN_API_KEY`

## Phase 6 Local Benchmark Outcomes & Limitations

Executed locally in `output-json` mode (local JSON report only; not persisted to PostgreSQL):

- `dev_v1` (`--workload smoke`, `workload_size=16`, deterministic mock providers): `tp=10, fp=0, tn=32, fn=0`, `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `needs_review_pairs=6`, `error_count=2`, `p50=0.058 ms`, `p95=0.219 ms`, `throughput=14456.09 req/s`.
- `holdout_v1` (`--workload small`, `workload_size=104`, deterministic mock providers): `tp=52, fp=0, tn=221, fn=0`, `precision=1.0`, `recall=1.0`, `f1_score=1.0`, `needs_review_pairs=39`, `error_count=13`, `p50=0.052 ms`, `p95=0.198 ms`, `throughput=13009.27 req/s`.

**Known Limitations:**
- Mock/deterministic providers only; not proof of live Whisper/LLM performance or 100,000-calls/day capacity.
- `medium` (1,000), `stress` (5,000), and `extended` (10,000) Locust workloads were not run on this host (`smoke` benchmark persisted to PostgreSQL via Docker Compose).
- `VOICEGUARD_DASHBOARD_ROLE` is a single server-configured demo role; production requires OIDC/SSO, TLS, and CORS/TrustedHost allowlists.
