# VoiceGuard API Reference

## Authentication & RBAC

All `/api/v1/*` endpoints require the `X-API-Key` header (constant-time verified via `hmac.compare_digest`, never logged).

| Role | Env Variable | Permitted Operations |
|---|---|---|
| `ingestion_client` | `API_KEY` | Ingest calls/transcripts/audio, read safe call status |
| `compliance_reviewer` | `COMPLIANCE_REVIEWER_API_KEY` | Read policies, audit logs, violations, dashboard overview/calls; submit reviews |
| `compliance_admin` | `COMPLIANCE_ADMIN_API_KEY` | All reviewer permissions + create/toggle policies + read system health |
| `system_admin` | `SYSTEM_ADMIN_API_KEY` | Ingest/read calls, read audit logs, inspect & retry failed/stale jobs |

## Core Endpoints

- `GET /health` — Liveness probe (`200 OK`).
- `GET /ready` — Readiness probe checking PostgreSQL (`SELECT 1`) and Redis (`PING`) (`200` or `503`).
- `POST /api/v1/calls` — Requires `Idempotency-Key`. Returns `201` (created), `200` (exact replay), `409` (conflict), or `503` (accepted, enqueue failed).
- `POST /api/v1/calls/{call_id}/transcript` — Attach immutable transcript (`201` / `200` replay / `409` conflict).
- `POST /api/v1/calls/{call_id}/audio` — Multipart audio upload validated for extension, MIME type, path traversal, and max bytes (`201` / `200` / `409` / `413` / `415`).
- `GET /api/v1/calls/{call_id}` — Safe call status summary (no raw transcript/audio).
- `POST /api/v1/policies`, `GET /api/v1/policies`, `PATCH /api/v1/policies/{policy_id}/status` — Concurrency-safe versioned policy management.
- `GET /api/v1/calls/{call_id}/audit-logs` — Read-only chronological audit trail.
- `GET /api/v1/violations`, `GET /api/v1/violations/{violation_id}`, `POST /api/v1/violations/{violation_id}/review` — Filtered investigation, bounded transcript context, and CAS-guarded append-only review decisions.
- `GET /api/v1/jobs`, `POST /api/v1/jobs/{job_id}/retry` — Failed/stale job inspection and CAS-guarded retry recovery.
- `GET /api/v1/dashboard/{overview,calls,calls/{call_id},system-health,benchmarks}` — Read-only SQL-aggregated dashboard APIs.

### Example: `POST /api/v1/calls`

Request:
```json
{
  "external_call_id": "call-2026-001",
  "agent_id": "agent-alpha",
  "conversation_timestamp": "2026-12-04T10:00:00Z",
  "source_type": "transcript",
  "language": "en",
  "transcript": {
    "language": "en",
    "segments": [
      {"speaker": "agent", "start_ms": 0, "end_ms": 1200, "text": "This call may be recorded."}
    ]
  }
}
```

Response (`201 Created`):
```json
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "external_call_id": "call-2026-001",
  "status": "queued",
  "source_type": "transcript",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "job_status": "enqueued",
  "idempotent_replay": false
}
```
