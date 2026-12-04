"""Deterministic end-to-end sample workflow for Docker demo & local/CI verification.

Uses synthetic data and deterministic policy enforcement with LLM/transcription disabled
(no test-only mock providers) to demonstrate fail-closed safety evaluation, audit trail,
human review, and dashboard aggregation.
"""

import argparse
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx

from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES


def _run_http_workflow(
    client: httpx.Client | object,
    *,
    ingestion_key: str,
    admin_key: str,
    reviewer_key: str,
    inline_worker_fn=None,
) -> None:
    def _req(method: str, path: str, api_key: str, **kwargs):
        headers = {"X-API-Key": api_key, **kwargs.pop("headers", {})}
        return client.request(method, path, headers=headers, **kwargs)  # type: ignore[attr-defined]

    # 1. Seed synthetic sample policy (compliance_admin)
    p_resp = _req("POST", "/api/v1/policies", admin_key, json=DEV_ONLY_SAMPLE_POLICIES[0])
    if p_resp.status_code not in (200, 201):
        raise RuntimeError(f"Policy creation failed: {p_resp.status_code} {p_resp.text}")

    # 2. Ingest synthetic transcript containing a deterministic critical violation
    run_suffix = uuid.uuid4().hex[:8]
    c_resp = _req(
        "POST",
        "/api/v1/calls",
        ingestion_key,
        headers={"Idempotency-Key": f"demo-idem-{run_suffix}"},
        json={
            "external_call_id": f"demo-call-{run_suffix}",
            "agent_id": "demo-agent-01",
            "conversation_timestamp": "2026-12-04T12:00:00Z",
            "source_type": "transcript",
            "language": "en",
            "transcript": {
                "language": "en",
                "segments": [
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1500,
                        "text": "Hello, our fund offers a guaranteed return with zero risk.",
                    }
                ],
            },
        },
    )
    if c_resp.status_code != 201:
        raise RuntimeError(f"Call ingestion failed: {c_resp.status_code} {c_resp.text}")

    call_id = c_resp.json()["call_id"]
    job_id = c_resp.json()["job_id"]

    if inline_worker_fn is not None:
        inline_worker_fn(uuid.UUID(job_id))

    # 3. Poll until evaluation completes (flagged by deterministic critical rule)
    deadline = time.monotonic() + 60.0
    call_state = None
    while time.monotonic() < deadline:
        s_resp = _req("GET", f"/api/v1/calls/{call_id}", ingestion_key)
        if s_resp.status_code != 200:
            raise RuntimeError(f"Status poll failed: {s_resp.status_code}")
        call_state = s_resp.json()
        if call_state["status"] in ("flagged", "compliant", "needs_review", "evaluation_failed"):
            break
        time.sleep(0.5)

    if not call_state or call_state["status"] != "flagged":
        raise RuntimeError(f"Expected call status 'flagged', got: {call_state}")

    # 4. Retrieve audit log & violations
    a_resp = _req("GET", f"/api/v1/calls/{call_id}/audit-logs", reviewer_key)
    if a_resp.status_code != 200 or len(a_resp.json()) < 4:
        raise RuntimeError(f"Audit log retrieval failed: {a_resp.status_code}")

    v_resp = _req("GET", "/api/v1/violations", reviewer_key, params={"call_id": call_id})
    if v_resp.status_code != 200 or len(v_resp.json()) == 0:
        raise RuntimeError(f"Violations retrieval failed: {v_resp.status_code}")
    violation_id = v_resp.json()[0]["id"]

    # 5. Submit compliance_reviewer decision
    r_resp = _req(
        "POST",
        f"/api/v1/violations/{violation_id}/review",
        reviewer_key,
        json={"decision": "confirmed", "notes": "Confirmed via deterministic demo workflow."},
    )
    if r_resp.status_code != 201:
        raise RuntimeError(f"Review submission failed: {r_resp.status_code} {r_resp.text}")

    # 6. Verify dashboard overview reflects the call
    d_resp = _req("GET", "/api/v1/dashboard/overview", reviewer_key)
    if d_resp.status_code != 200 or d_resp.json()["flagged_calls"] < 1:
        raise RuntimeError(f"Dashboard overview check failed: {d_resp.status_code}")

    print(
        f"Sample workflow passed: call_id={call_id} status={call_state['status']} "
        f"violation_id={violation_id} review=confirmed"
    )


def _run_in_process() -> None:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event
    from sqlalchemy.dialects.postgresql import JSONB, UUID
    from sqlalchemy.ext.compiler import compiles
    from sqlalchemy.orm import sessionmaker

    from voiceguard.api.routes.calls import get_audio_storage, get_job_dispatcher
    from voiceguard.core.config import Settings, get_settings
    from voiceguard.db.base import Base
    from voiceguard.db.session import get_db
    from voiceguard.main import create_app
    from voiceguard.models import foundation  # noqa: F401
    from voiceguard.services.storage import LocalAudioStorageBackend
    from voiceguard.worker.tasks import execute_processing_job

    @compiles(JSONB, "sqlite")
    def _jsonb_sqlite(_t, _c, **_kw):
        return "JSON"

    @compiles(UUID, "sqlite")
    def _uuid_sqlite(_t, _c, **_kw):
        return "CHAR(36)"

    class _NoopDispatcher:
        def dispatch(self, job_id: uuid.UUID, job_type: str) -> str:
            return f"inproc-{job_id}"

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "sample.db"
        engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _fk_pragma(conn, _rec):
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        Base.metadata.create_all(bind=engine)
        session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

        ing_key = "inproc-ingestion-key-1234"
        adm_key = "inproc-comp-admin-key-1234"
        rev_key = "inproc-comp-review-key-1234"
        settings = Settings(
            app_env="test",
            api_key=ing_key,
            compliance_admin_api_key=adm_key,
            compliance_reviewer_api_key=rev_key,
            audio_storage_dir=str(Path(tmp) / "audio"),
            llm_provider="disabled",
            transcription_provider="disabled",
            otel_enabled=False,
        )

        app = create_app(settings=settings)

        def _override_db():
            s = session_factory()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_job_dispatcher] = lambda: _NoopDispatcher()
        app.dependency_overrides[get_audio_storage] = lambda: LocalAudioStorageBackend(
            settings.audio_storage_dir
        )

        with TestClient(app) as client:
            _run_http_workflow(
                client,
                ingestion_key=ing_key,
                admin_key=adm_key,
                reviewer_key=rev_key,
                inline_worker_fn=lambda jid: execute_processing_job(jid, session_factory),
            )
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run VoiceGuard deterministic sample workflow.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--in-process", action="store_true")
    args = parser.parse_args()

    try:
        if args.in_process:
            _run_in_process()
        else:
            ing_key = os.environ.get("API_KEY", "dev-voiceguard-api-key-change-me")
            adm_key = os.environ.get(
                "COMPLIANCE_ADMIN_API_KEY", "demo-compliance-admin-key-change-me"
            )
            rev_key = os.environ.get(
                "COMPLIANCE_REVIEWER_API_KEY", "demo-compliance-reviewer-key-change-me"
            )
            with httpx.Client(base_url=args.base_url, timeout=15.0) as client:
                _run_http_workflow(
                    client,
                    ingestion_key=ing_key,
                    admin_key=adm_key,
                    reviewer_key=rev_key,
                )
    except Exception as exc:
        print(f"Sample workflow FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
