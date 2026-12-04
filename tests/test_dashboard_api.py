"""Tests for Phase 5 read-only dashboard analytics, Call Explorer, and System Health."""

import uuid

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.test_evaluation_pipeline import DeterministicMockLLMProvider
from voiceguard.api.routes.health import get_postgres_checker, get_redis_checker
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.worker.tasks import execute_processing_job


def test_overview_empty_and_invalid_date_range(
    client: TestClient,
    compliance_reviewer_headers: dict[str, str],
) -> None:
    empty_resp = client.get("/api/v1/dashboard/overview", headers=compliance_reviewer_headers)
    assert empty_resp.status_code == status.HTTP_200_OK
    assert empty_resp.json() == {
        "total_calls": 0,
        "evaluated_calls": 0,
        "flagged_calls": 0,
        "critical_findings": 0,
        "processing_failures": 0,
        "violation_trend": [],
        "agent_summary": [],
    }

    bad_range = client.get(
        "/api/v1/dashboard/overview",
        headers=compliance_reviewer_headers,
        params={
            "date_from": "2026-12-05T00:00:00Z",
            "date_to": "2026-12-04T00:00:00Z",
        },
    )
    assert bad_range.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_call_explorer_with_multiple_violations_does_not_duplicate_call_or_inflate_total(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    # Seed 2 policies that will both trigger on 1 call -> 2 violations on 1 call
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[2],
    )

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-dash-multi-1"},
        json={
            "external_call_id": "call-dash-multi-1",
            "agent_id": "agent-dash-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {
                "language": "en",
                "segments": [
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1000,
                        "text": "Guaranteed return! Please read me your CVV.",
                    }
                ],
            },
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])
    execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=DeterministicMockLLMProvider({}),
    )

    # Overview counts 1 call, 1 flagged call, 2 critical findings
    ov = client.get("/api/v1/dashboard/overview", headers=compliance_reviewer_headers).json()
    assert ov["total_calls"] == 1
    assert ov["flagged_calls"] == 1
    assert ov["critical_findings"] == 2

    # Call Explorer filtered by severity=critical must return 1 row and total=1 (no duplicates)
    ex = client.get(
        "/api/v1/dashboard/calls",
        headers=compliance_reviewer_headers,
        params={"severity": "critical", "review_status": "pending_review"},
    )
    assert ex.status_code == status.HTTP_200_OK
    body = ex.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == str(call_id)
    assert body["items"][0]["violation_count"] == 2
    assert "transcript_segments" not in body["items"][0]

    # Call Investigation returns formatted transcript + 2 violations
    inv = client.get(
        f"/api/v1/dashboard/calls/{call_id}",
        headers=compliance_reviewer_headers,
    )
    assert inv.status_code == status.HTTP_200_OK
    assert len(inv.json()["transcript_segments"]) == 1
    assert len(inv.json()["violations"]) == 2


def test_dashboard_rbac_system_health_honest_unavailable_and_benchmarks_empty(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    system_admin_headers: dict[str, str],
) -> None:
    # Ingestion client is forbidden from dashboard
    assert (
        client.get("/api/v1/dashboard/overview", headers=auth_headers).status_code
        == status.HTTP_403_FORBIDDEN
    )
    # Reviewer is forbidden from system-health
    assert (
        client.get(
            "/api/v1/dashboard/system-health",
            headers=compliance_reviewer_headers,
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    client.app.dependency_overrides[get_postgres_checker] = lambda: (lambda: True)
    client.app.dependency_overrides[get_redis_checker] = lambda: (lambda: False)

    health = client.get("/api/v1/dashboard/system-health", headers=system_admin_headers)
    assert health.status_code == status.HTTP_200_OK
    h = health.json()
    assert h["api_status"] == "ok"
    assert h["api_status_note"] == "dashboard API responding"
    assert h["postgres_status"] == "ok"
    assert h["redis_status"] == "unavailable"
    assert h["queue_depth"] == "unavailable"

    bench = client.get("/api/v1/dashboard/benchmarks", headers=compliance_reviewer_headers)
    assert bench.status_code == status.HTTP_200_OK
    assert bench.json() == {"status": "no_runs_recorded", "runs": []}
