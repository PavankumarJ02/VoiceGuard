# VoiceGuard Threat Model

## Protected Assets

1. **Compliance & Audit Integrity:** `evaluations`, `violations`, `review_decisions`, and `audit_logs` (tampering or silent overwrites invalidate regulatory evidence).
2. **Service Credentials:** Role-scoped API keys (`API_KEY`, `COMPLIANCE_ADMIN_API_KEY`, `COMPLIANCE_REVIEWER_API_KEY`, `SYSTEM_ADMIN_API_KEY`) and optional external provider keys.
3. **Stored Audio & Transcripts:** Off-DB audio files and conversation transcripts.

## Trust Boundaries & Mitigations

| Threat | Mitigation |
|---|---|
| **Prompt injection in transcript text** | Transcripts wrapped in `<UNTRUSTED_TRANSCRIPT_DATA>` tags; strict Pydantic JSON schema + transcript excerpt/segment/rule/severity validation; deterministic critical rules (`INV-04`) cannot be overridden by LLM output. |
| **Audio path traversal / spoofing** | Filenames containing `..`, `/`, `\`, or null bytes rejected; server-generated UUID storage keys; `.is_relative_to()` path check; MIME/extension cross-check and byte-cap streaming; SHA-256 verification before transcription. |
| **Browser credential / role escalation** | All API keys live server-side in Next.js BFF (`process.env`); BFF ignores client-supplied `X-API-Key` / role headers and uses `VOICEGUARD_DASHBOARD_ROLE` only. |
| **Queue crash gap / duplicate work** | Transactional outbox (`pending_dispatch`) in same DB transaction as `Call` + `AuditLog`; `dispatch_pending_jobs` recovery; CAS transitions for reviews and retries (`INV-06`, `INV-09`). |
| **Audit & telemetry leakage** | `AuditLog` API is read-only; metric attributes strictly allowlisted; transcript text, API keys, and raw audio paths are never logged or emitted in telemetry. |

## Residual Risks & Production Prerequisites

- **Dashboard Authentication:** `VOICEGUARD_DASHBOARD_ROLE` is a single server-configured challenge/demo role; production deployments must integrate OIDC/SSO identity and per-user RBAC.
- **Transport & Host Hardening:** Production deployments must terminate TLS, enable `Secure` `HttpOnly` cookies, and configure explicit `CORS` and `TrustedHostMiddleware` allowlists.
- **Storage Backend:** `LocalAudioStorageBackend` is for local/single-host development; multi-node production should implement an S3/GCS `AudioStorageBackend` with KMS encryption.
