# VoiceGuard Release & Verification Checklist

## Verified Passing Checks (December 6, 2026 Audit)

- [x] Repository layout places production backend under `src/voiceguard/` and frontend under `frontend/`
- [x] `python scripts/check_repo_hygiene.py` passed (`136` tracked files scanned; zero secrets or build artifacts tracked)
- [x] `ruff check src tests alembic benchmarks scripts` passed
- [x] `pytest -v` passed (`67 passed`, including Phase 5 concurrency/CAS worker & recovery regression tests)
- [x] `alembic heads` (`0006_phase6_transcription_benchmarks`) and offline `alembic upgrade head --sql` passed
- [x] `python scripts/run_sample_workflow.py --in-process` passed (`status=flagged`, `review=confirmed`)
- [x] Frontend `npm run typecheck`, `npm run lint`, `npm test` (`2` files, `8 passed`), and `npm run build` (`9` routes) passed
- [x] Reproducible deterministic policy-engine benchmarks executed across all 5 workloads (`smoke`, `small`, `medium` `1,000`, `stress` `5,000`, `extended` `10,000`) for both `dev_v1` and `holdout_v1` (`precision=1.0`, `recall=1.0`, `f1_score=1.0`; `p50=0.041–0.047 ms`, `p95=0.055–0.209 ms`, `18,578–25,118 req/s`)
- [x] `docker compose config --quiet` passed (`exit 0`)

## Blocked / Not Tested in Current Environment

- [ ] `docker compose --profile demo up --build --exit-code-from sample-workflow` — **BLOCKED** during Dec 6 container export (`C:` drive had `0.31 GB` free, causing Docker Desktop's WSL2 ext4 filesystem to report `input/output error` / `read-only file system` during image layer extraction).
- [ ] Live PostgreSQL `alembic upgrade head`, live Celery/Redis worker execution, and localhost Locust (`benchmarks/locustfile.py`) load tests — **BLOCKED** pending host `C:` disk cleanup and healthy Docker Desktop daemon restart.
- [ ] Live OpenAI-Whisper / LLM provider HTTP verification (`LLM_PROVIDER=disabled`, `TRANSCRIPTION_PROVIDER=disabled` in `.env`) — **NOT TESTED** (no external AI provider credentials configured).

## Re-Run Commands After Freeing `C:` Drive Space

```bash
docker compose --profile demo up --build --exit-code-from sample-workflow
docker compose up -d --build
```
