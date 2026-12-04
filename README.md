# VoiceGuard

AI Voice Agent Safety and Compliance Monitoring Platform.

## Implemented Phases

- **Phase 1 — Project Foundation:** FastAPI service, `/health` & `/ready`, Pydantic settings, structured JSON + OpenTelemetry logging, SQLAlchemy 2.x + Alembic, Redis probe, Docker Compose.
- **Phase 2 — Core Ingestion Backend:**
  - `X-API-Key` authentication (`require_api_key`) with role/scope-ready `AuthContext`.
  - `POST /api/v1/calls` (requires `Idempotency-Key` header; supports inline transcript or `audio_pending`).
  - `POST /api/v1/calls/{call_id}/transcript` (one immutable transcript per call; content-hash idempotency and `409 Conflict` protection).
  - `POST /api/v1/calls/{call_id}/audio` (multipart upload validated for size, extension, MIME type, and path traversal; stored via `LocalAudioStorageBackend` outside PostgreSQL).
  - `GET /api/v1/calls/{call_id}` (safe status projection without raw transcript or audio).
  - Durable transactional outbox (`ProcessingJob` initialized as `pending_dispatch` in the same DB transaction as `Call` and `AuditLog`), post-commit dispatch, `dispatch_pending_jobs` recovery, and idempotent Celery worker (`at-least-once` delivery).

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
