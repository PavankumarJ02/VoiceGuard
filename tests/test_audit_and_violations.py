"""Tests for chronological call audit history and filtered violation investigation."""

import uuid

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.test_evaluation_pipeline import DeterministicMockLLMProvider
from voiceguard.models.foundation import AuditLog, Violation
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.worker.tasks import execute_processing_job


def _seed_evaluated_call(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> tuple[uuid.UUID, list[uuid.UUID]]:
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

    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-audit-1"},
        json={
            "external_call_id": "call-audit-1",
            "agent_id": "agent-audit-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {
                "language": "en",
                "segments": [
                    {"speaker": "agent", "start_ms": 0, "end_ms": 500, "text": "Hello!"},
                    {
                        "speaker": "agent",
                        "start_ms": 600,
                        "end_ms": 1400,
                        "text": "We offer a guaranteed return.",
                    },
                    {
                        "speaker": "agent",
                        "start_ms": 1500,
                        "end_ms": 2000,
                        "text": "Please read me your CVV.",
                    },
                ],
            },
        },
    )
    call_id = uuid.UUID(resp.json()["call_id"])
    job_id = uuid.UUID(resp.json()["job_id"])
    execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=DeterministicMockLLMProvider({}),
    )

    with db_session_factory() as session:
        v_ids = list(
            session.scalars(select(Violation.id).order_by(Violation.created_at.asc())).all()
        )
    return call_id, v_ids


def test_call_audit_logs_chronological_and_read_only(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    call_id, _ = _seed_evaluated_call(
        client, auth_headers, compliance_admin_headers, db_session_factory
    )

    resp = client.get(
        f"/api/v1/calls/{call_id}/audit-logs",
        headers=compliance_reviewer_headers,
    )
    assert resp.status_code == status.HTTP_200_OK
    events = resp.json()
    assert len(events) >= 5
    timestamps = [e["created_at"] for e in events]
    assert timestamps == sorted(timestamps)
    event_types = {e["event_type"] for e in events}
    assert {"call_accepted", "transcript_attached", "job_created"}.issubset(event_types)

    # Append-only: no update/delete endpoints exist
    assert (
        client.delete(
            f"/api/v1/calls/{call_id}/audit-logs",
            headers=compliance_admin_headers,
        ).status_code
        == status.HTTP_405_METHOD_NOT_ALLOWED
    )
    assert (
        client.get(
            f"/api/v1/calls/{uuid.uuid4()}/audit-logs",
            headers=compliance_reviewer_headers,
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )


def test_violation_filtering_and_direct_audit_lookup(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    call_id, v_ids = _seed_evaluated_call(
        client, auth_headers, compliance_admin_headers, db_session_factory
    )
    assert len(v_ids) == 2

    # Filter by policy_key, severity, detection_method, review_status, agent_id, call_outcome
    filtered = client.get(
        "/api/v1/violations",
        headers=compliance_reviewer_headers,
        params={
            "call_id": str(call_id),
            "agent_id": "agent-audit-1",
            "policy_key": "dev-no-financial-guarantees",
            "severity": "critical",
            "detection_method": "deterministic",
            "review_status": "pending_review",
            "call_outcome": "flagged",
        },
    )
    assert filtered.status_code == status.HTTP_200_OK
    items = filtered.json()
    assert len(items) == 1
    target_violation_id = uuid.UUID(items[0]["id"])
    other_violation_id = [vid for vid in v_ids if vid != target_violation_id][0]

    # Submit a review decision on target_violation_id so review audit event is recorded
    rev = client.post(
        f"/api/v1/violations/{target_violation_id}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "confirmed", "notes": "Verified financial guarantee."},
    )
    assert rev.status_code == status.HTTP_201_CREATED

    # Direct DB lookup by AuditLog.violation_id
    with db_session_factory() as session:
        direct_events = list(
            session.scalars(
                select(AuditLog.event_type).where(AuditLog.violation_id == target_violation_id)
            ).all()
        )
        assert "violation_recorded" in direct_events
        assert "review_decision_created" in direct_events

    # Detail endpoint retrieves only audit events related to target_violation_id, not the other
    detail = client.get(
        f"/api/v1/violations/{target_violation_id}",
        headers=compliance_reviewer_headers,
    )
    assert detail.status_code == status.HTTP_200_OK
    body = detail.json()
    assert body["policy_key"] == "dev-no-financial-guarantees"
    assert body["review_status"] == "confirmed"
    assert len(body["transcript_context"]) == 3  # segment 1 +/- 1
    assert len(body["review_decisions"]) == 1
    returned_v_ids = {e["violation_id"] for e in body["audit_events"] if e["violation_id"]}
    assert str(target_violation_id) in returned_v_ids
    assert str(other_violation_id) not in returned_v_ids
