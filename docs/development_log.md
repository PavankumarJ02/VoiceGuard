# VoiceGuard Development Log

## Phase 1 — Project Foundation
- Commit: `43154666f5b30d4816c0736a7018e0c2e6474613` (`chore: establish VoiceGuard project foundation`)
- Scope: FastAPI skeleton, `/health` & `/ready`, Pydantic settings, SQLAlchemy 2.x base & session, Redis probe, Alembic initial migration (`0001_initial_foundation`), Dockerfile & docker-compose, Pytest health tests.
- Verification: `ruff check`, `pytest` (4 passed), `app.main` import, `alembic upgrade head --sql` passed. Docker/live Postgres/Redis not run locally (Docker unavailable).

## Phase 2 — Core Ingestion Backend
- Commit: `6aa7ae0a2d24121540e413318d12523204889c86` (`feat: add idempotent conversation ingestion`)
- Scope: API-key auth (`X-API-Key`), `POST /api/v1/calls`, `POST /api/v1/calls/{call_id}/transcript`, `POST /api/v1/calls/{call_id}/audio`, `GET /api/v1/calls/{call_id}`, local audio storage abstraction, durable `processing_jobs` outbox (`pending_dispatch` + `dispatch_pending_jobs`), Celery worker skeleton, migration `0002_phase2_ingestion`.
- Verification: `ruff check`, `pytest` (26 passed), `app.main` & `celery_app` import, `alembic upgrade head --sql` passed. Docker/live Postgres/Redis/Celery not run locally (Docker unavailable).

## Phase 3 — Safety Evaluation
- Commit: `4ac4e2f453c8ef048d0fc427b708ad866ee9f185` (`feat: add hybrid safety evaluation`)
- Scope: Versioned policy management (`POST /api/v1/policies`, `GET /api/v1/policies`, `PATCH /api/v1/policies/{policy_id}/status`) with concurrency-safe versioning, deterministic policy engine (`prohibited_phrases`, `mandatory_disclosures`, `prohibited_pii_requests`), replaceable LLM safety evaluator with strict JSON/evidence/severity validation, explicit reconciliation (`compliant`, `flagged`, `needs_review`, `evaluation_failed`), deterministic call-level aggregation (`evaluation_failed > needs_review > flagged > compliant`), worker integration, and migration `0003_phase3_evaluation`.
- Verification: `ruff check` (passed), `pytest` (43 passed), `app.main` & `celery_app` import, `alembic upgrade head --sql` passed. Docker/live Postgres/Redis/LLM not run locally.

## Phase 4 — Audit Management, Human Review, and Failure Recovery
- Commit: `0e46a410a979285493ab84c88c22113e31334063` (`feat: add audit review and job recovery workflow`)
- Scope: Least-privilege multi-role RBAC (`ingestion_client`, `compliance_reviewer`, `compliance_admin`, `system_admin`), read-only chronological call audit logs (`GET /api/v1/calls/{call_id}/audit-logs`), filtered violation investigation (`GET /api/v1/violations`) and detail view (`GET /api/v1/violations/{violation_id}`) with bounded transcript context and direct violation/evaluation audit refs, append-only human review decisions (`POST /api/v1/violations/{violation_id}/review`) with CAS revision safety, failed/stale job listing & CAS retry recovery (`GET /api/v1/jobs`, `POST /api/v1/jobs/{job_id}/retry`), and migration `0004_phase4_audit_review_recovery`.
- Verification: `ruff check` (passed), `pytest` (52 passed), `app.main` & `celery_app` import, `alembic upgrade head --sql` passed. Docker/live Postgres/Redis not run locally.

## Phase 5 — Enterprise Monitoring Dashboard
- Commit: `0519effd5c3155f2c0f3484e3006c1214ff50eaa` (`feat: add compliance monitoring dashboard`)
- Scope: Read-only SQL-aggregated dashboard APIs (`/api/v1/dashboard/overview`, `calls`, `calls/{call_id}`, `system-health`, `benchmarks`), SQL `EXISTS` deduplicating filters, UTC half-open date ranges, configurable `celery_queue_name` with honest `"unavailable"` queue depth, migration `0005_phase5_dashboard_indexes`, Next.js 15 + TypeScript + Tailwind CSS dashboard (`frontend/`), and server-side BFF proxy (`/api/bff/*`) using `VOICEGUARD_DASHBOARD_ROLE`.
- Verification: `ruff check` (passed), `pytest` (55 passed), `alembic upgrade head --sql` (passed), frontend `tsc --noEmit`, `eslint .`, `vitest run` (7 passed), and `next build` (9 routes) all passed. Docker/live Postgres/Redis not run locally.

## Phase 6 — Transcription Completion, Testing, Benchmarking, and Observability
- Commit: `94ddce024f1affb17ecc5f78cb886a68b5ac277c` (`feat: add transcription benchmarks and observability`)
- Scope: Configurable `TranscriptionProvider` (`disabled` / `openai_compatible`) with SHA-256 stored-audio integrity check before transcription and automatic `EVALUATION_PREP` chaining, safe call restoration on retry, versioned `dev_v1`/`holdout_v1` datasets, `(conversation_id, policy_rule_id)` benchmark runner (`--output-json` and `--persist`), `BenchmarkRun` persistence + migration `0006_phase6_transcription_benchmarks`, dashboard `/benchmarks` display, Locust idempotent load scenarios (`locustfile.py`), and sanitized OpenTelemetry metrics (`app/core/metrics.py` + `opentelemetry-exporter-otlp-proto-http`).
- Verification: `ruff check` (passed), `pytest` (63 passed), `alembic upgrade head --sql` (passed), frontend `tsc --noEmit`, `eslint .`, `vitest run` (7 passed), `next build` (9 routes) passed. Local `output-json` benchmarks ran for `dev_v1` (`smoke`, 16 items, `f1=1.0`, `p50=0.058ms`) and `holdout_v1` (`small`, 104 items, `f1=1.0`, `p50=0.052ms`); `medium`/`stress`/`extended` Locust workloads and `--persist` skipped (no Docker/Postgres/Redis/live models locally).

## Phase 7 — Final Submission Hardening
- Commit: `420d8431b3b33a4d3293d03069e4e5155b0bc7c7` (`chore: harden VoiceGuard submission workflow`)
- Scope: Refactored backend source to `src/voiceguard/` while preserving historical migrations `0001`–`0006`; added Docker `migrate`, `dashboard`, and `--profile demo` `sample-workflow` services; added `.dockerignore` files, `.github/workflows/ci.yml`, `scripts/check_repo_hygiene.py`, `scripts/run_sample_workflow.py`, `docs/` suite, `README.md`, and `SUBMISSION.md` (DRAFT, 742 words).
- Verification: `check_repo_hygiene.py` (passed), `run_sample_workflow.py --in-process` (passed), `ruff check` (passed), `pytest` (63 passed), `alembic upgrade head --sql` (passed), frontend `tsc --noEmit`, `eslint .`, `vitest run` (7 passed), and `next build` (9 routes) all passed. Docker Compose demo not run locally (Docker unavailable).

## Final Challenge Hardening & UI Polish
- Code Freeze Commit: `215fc3af5d93535e97b81b43091375f41e6edda3` (preceded by `3f93039` Docker/UI update)
- Scope: Hardened Docker startup (`alembic_version` `VARCHAR(64)`, empty env validator, `httpx` runtime pin, `kombu==5.4.2` pin, `uv` digest pin in `Dockerfile`), defaulted dashboard BFF role to `compliance_admin`, redesigned frontend UI components/pages, persisted `dev_v1` `smoke` benchmark run (`precision=1.0`, `recall=1.0`, `f1_score=1.0`), and finalized `SUBMISSION.md` for `VIT-AP University | 23BCE9309`.
- Verification: `check_repo_hygiene.py` (passed), `run_sample_workflow.py --in-process` (passed), `ruff check` (passed), `alembic heads` & `alembic upgrade head --sql` (passed), `pytest` (63 passed), frontend `tsc --noEmit`, `eslint .`, `vitest run` (7 passed), `next build` (9 routes), and full Docker Compose demo stack all passed.

## Post-Freeze Engineering Audit & Hardening (Dec 6, 2026 — Local Uncommitted Pending Approval)
- Scope: Merged PR #1 (`adda63b`), polished `README.md` (`9a733a7`), finalized `SUBMISSION.md` header (`851c6c6`), added Celery Beat `recover-pending-jobs` schedule (`60s`) & `worker -B -s /tmp/celerybeat-schedule`, enforced `stale_pending_dispatch_seconds` filtering and `queue_task_id` CAS dispatch lock in `dispatch_pending_jobs` / `dispatch_single_job`, added atomic CAS worker claim (`PENDING_DISPATCH` / `ENQUEUED` -> `RUNNING`) and Celery retry reset (`RUNNING` -> `ENQUEUED`), and added 4 worker concurrency/recovery tests (`67` total backend tests, `8` frontend Vitest tests).
- Verification: `check_repo_hygiene.py` (`136` files), `ruff check`, `pytest -v` (`67 passed`), `alembic` offline validation, `--in-process` sample workflow, frontend `typecheck`/`lint`/`vitest` (`8 passed`)/`next build`, and all 10 deterministic policy-engine benchmarks (`smoke`..`extended` on `dev_v1` & `holdout_v1`) passed. Live Docker Compose `--profile demo` & Locust runs are **BLOCKED** on host `C:` drive space (`0.31 GB` free causing Docker WSL2 `read-only file system`); live AI providers **NOT TESTED** (no credentials).
