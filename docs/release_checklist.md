# VoiceGuard Release & Verification Checklist

## Local Passed Checks (Verified)

- [x] Repository layout places production backend under `src/voiceguard/`
- [x] `python scripts/check_repo_hygiene.py` passed (zero secrets or generated artifacts tracked)
- [x] `ruff check src tests alembic benchmarks scripts` passed
- [x] `pytest -v` passed (`63 passed`)
- [x] `alembic heads` (`0006_phase6_transcription_benchmarks`) and `alembic upgrade head --sql` passed
- [x] `python scripts/run_sample_workflow.py --in-process` passed
- [x] Frontend `npm run typecheck`, `npm run lint`, `npm test` (`7 passed`), and `npm run build` passed
- [x] Local `output-json` benchmarks ran for `dev_v1` (`smoke`, 16 items) and `holdout_v1` (`small`, 104 items)

## Blocked / Skipped Checks (Docker, PostgreSQL, Redis, Live Models Unavailable Locally)

- [ ] `docker compose --profile demo up --build --exit-code-from sample-workflow` (Docker not installed on this host)
- [ ] Live PostgreSQL `alembic upgrade head` and `--persist` benchmark mode
- [ ] Live Celery + Redis worker execution
- [ ] Live OpenAI-Whisper / LLM provider HTTP calls
- [ ] `medium` (1,000), `stress` (5,000), and `extended` (10,000) Locust load tests

## Follow-Up Commands for a Docker-Enabled Machine

```bash
docker compose --profile demo up --build --exit-code-from sample-workflow
docker compose up -d --build
```
