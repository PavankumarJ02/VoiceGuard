# VoiceGuard

AI Voice Agent Safety and Compliance Monitoring Platform (Phase 1: Project Foundation).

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

4. Start the FastAPI server:

```bash
uv run uvicorn app.main:app --reload
```

5. Verify endpoints:

- `GET http://localhost:8000/health`
- `GET http://localhost:8000/ready`

## Docker Compose Startup

Start PostgreSQL, Redis, and the VoiceGuard API:

```bash
docker compose up -d --build
```

Run Alembic migrations inside the API container:

```bash
docker compose exec api alembic upgrade head
```

Check service health:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

Stop services:

```bash
docker compose down
```

## Development Checks

```bash
uv run ruff check app tests alembic
uv run pytest -v
```
