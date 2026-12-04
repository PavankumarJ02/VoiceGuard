# AI Assistance Audit

## Overview

VoiceGuard was implemented iteratively across Phases 1–7 with AI coding assistance (Codex and Google Antigravity) under strict human-approved phase plans and verification gates.

## How AI Assisted

- Scaffolding modular FastAPI, SQLAlchemy 2.x, Alembic, Celery, and Next.js/TypeScript/Tailwind structures.
- Implementing deterministic policy matching, transactional outbox dispatch, CAS-guarded review/retry endpoints, and unit/integration/concurrency test suites.
- Drafting architecture, database schema, threat model, and API reference documentation.

## Human Verification Responsibilities

- Reviewing and approving every phase plan before code modifications.
- Verifying that no test-only mocks leak into production runtime paths and that no metrics, accuracy scores, or infrastructure capacities are fabricated.
- Confirming environment-specific limitations (e.g., Docker/PostgreSQL/Redis unavailability on the local Windows host) are honestly reported.

## Documented Flaw & Correction

During Phase 3 review, an important semantic safety flaw was identified and corrected:

- **Flaw:** An LLM evaluator could return `verdict: "violation"` with zero evidence-backed findings (or `verdict: "compliant"` with findings / mismatched severity).
- **Risk:** A call could be marked `flagged` with no traceable persisted `Violation` record (or with an arbitrary severity overriding the configured policy rule).
- **Correction:** `validate_llm_output_and_evidence` in `src/voiceguard/services/llm_evaluator.py` now rejects any `violation` verdict with empty `findings`, rejects any `compliant` verdict with non-empty `findings`, and enforces that every finding's `severity`, `segment_index`, `excerpt`, and `rule_reference` match the transcript and evaluated policy snapshot. Any failure becomes `INVALID_OUTPUT` and routes the evaluation to `needs_review`.
