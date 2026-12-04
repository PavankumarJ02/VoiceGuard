# VoiceGuard Testing Strategy

## Invariant Coverage Matrix

| Invariant | Verification |
|---|---|
| `INV-01` No duplicate calls | `tests/test_calls_api.py`, `tests/test_concurrency_adversarial.py` |
| `INV-02` Traceable accepted calls | `tests/test_calls_api.py`, `tests/test_audit_and_violations.py` |
| `INV-03` Violations reference policy & evidence | `tests/test_evaluation_pipeline.py`, `tests/test_audit_and_violations.py` |
| `INV-04` Critical deterministic findings cannot pass | `tests/test_llm_and_reconciler.py`, `tests/test_evaluation_pipeline.py` |
| `INV-05` Evaluator/transcription failure never `compliant` | `tests/test_llm_and_reconciler.py`, `tests/test_transcription.py` |
| `INV-06` Concurrent calls/policies/reviews/retries safe | `tests/test_concurrency_adversarial.py`, `tests/test_policies.py`, `tests/test_review_workflow.py`, `tests/test_job_recovery.py` |
| `INV-07` Evaluations preserve policy version snapshots | `tests/test_evaluation_pipeline.py` |
| `INV-08` Invalid input never enters queue | `tests/test_calls_api.py`, `tests/test_storage.py` |
| `INV-09` Retries do not duplicate jobs/transcripts/evals | `tests/test_worker.py`, `tests/test_job_recovery.py`, `tests/test_transcription.py` |
| `INV-10` Identical transcript + policy = deterministic result | `tests/test_deterministic_engine.py`, `tests/test_benchmarking.py` |

## Deterministic Mocks & Dataset Separation

- Production code defaults to `DisabledLLMProvider` and `DisabledTranscriptionProvider` when no live credentials are configured, failing closed rather than fabricating AI outputs.
- `DeterministicMockLLMProvider` and `DeterministicMockTranscriptionProvider` reside **strictly in `tests/`** for reproducible CI execution without external API calls.
- Synthetic datasets are split into `benchmarks/datasets/dev_v1.json` (development) and `benchmarks/datasets/holdout_v1.json` (holdout—never used to tune policies or prompts).

## Frontend & Security Tests

- `frontend/src/__tests__/bff-security.test.ts` proves BFF routes ignore client-supplied role/key headers and never expose API keys.
- `frontend/src/__tests__/dashboard-pages.test.tsx` tests loading/empty/error states, XSS-safe inert transcript rendering, honest `"unavailable"` queue depth, role-gated review/policy/retry controls, and benchmark empty/populated views.
