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
