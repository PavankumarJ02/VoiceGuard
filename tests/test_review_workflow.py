"""Tests for append-only review workflow, CAS revisions, and concurrency safety."""

import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.test_evaluation_pipeline import DeterministicMockLLMProvider
from voiceguard.models.enums import ReviewStatus
from voiceguard.models.foundation import Call, ReviewDecision, Violation
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.worker.tasks import execute_processing_job


def _create_violation(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
    ext_id: str = "call-rev-1",
) -> tuple[uuid.UUID, uuid.UUID]:
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": f"idem-{ext_id}"},
        json={
            "external_call_id": ext_id,
            "agent_id": "agent-rev-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {
                "language": "en",
                "segments": [
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1000,
                        "text": "We offer a guaranteed return.",
                    }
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
        violation = session.scalar(select(Violation))
        assert violation is not None
        return call_id, violation.id


def test_multiple_sequential_review_decisions_and_pending_never_compliant(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    call_id, violation_id = _create_violation(
        client, auth_headers, compliance_admin_headers, db_session_factory
    )

    # Initial state is pending_review; call outcome is flagged (never compliant)
    with db_session_factory() as session:
        v = session.get(Violation, violation_id)
        c = session.get(Call, call_id)
        assert v is not None and v.review_status == ReviewStatus.PENDING_REVIEW.value
        assert c is not None and c.aggregate_outcome == "flagged"

    # First decision: confirmed (sequence_number = 1)
    r1 = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "confirmed", "notes": "Initial confirmation."},
    )
    assert r1.status_code == status.HTTP_201_CREATED
    assert r1.json()["sequence_number"] == 1
    d1_id = r1.json()["id"]

    # Silent overwrite without allow_revision=true is rejected
    silent = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "dismissed", "notes": "Silent overwrite attempt."},
    )
    assert silent.status_code == status.HTTP_409_CONFLICT

    # Revision missing expected_sequence_number is rejected
    missing_seq = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_reviewer_headers,
        json={
            "decision": "escalated",
            "allow_revision": True,
            "expected_current_status": "confirmed",
        },
    )
    assert missing_seq.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # Explicit revision with both expected_current_status and expected_sequence_number succeeds
    r2 = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_admin_headers,
        json={
            "decision": "escalated",
            "notes": "Escalating to legal.",
            "allow_revision": True,
            "expected_current_status": "confirmed",
            "expected_sequence_number": 1,
        },
    )
    assert r2.status_code == status.HTTP_201_CREATED
    assert r2.json()["sequence_number"] == 2
    assert r2.json()["previous_decision_id"] == d1_id

    # Verify both immutable decisions exist in order
    with db_session_factory() as session:
        decisions = list(
            session.scalars(
                select(ReviewDecision)
                .where(ReviewDecision.violation_id == violation_id)
                .order_by(ReviewDecision.sequence_number.asc())
            ).all()
        )
        assert [d.sequence_number for d in decisions] == [1, 2]
        assert [d.decision for d in decisions] == ["confirmed", "escalated"]


def test_concurrent_review_revisions_allow_exactly_one_winner(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    _, violation_id = _create_violation(
        client, auth_headers, compliance_admin_headers, db_session_factory, ext_id="call-rev-race"
    )

    # First decision -> confirmed, seq=1
    first = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "confirmed"},
    )
    assert first.status_code == status.HTTP_201_CREATED

    def _revise(_idx: int) -> int:
        return client.post(
            f"/api/v1/violations/{violation_id}/review",
            headers=compliance_reviewer_headers,
            json={
                "decision": "escalated",
                "allow_revision": True,
                "expected_current_status": "confirmed",
                "expected_sequence_number": 1,
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(_revise, range(5)))

    assert codes.count(status.HTTP_201_CREATED) == 1
    assert codes.count(status.HTTP_409_CONFLICT) == 4


def test_adversarial_oversized_comment_and_missing_violation(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    _, violation_id = _create_violation(
        client, auth_headers, compliance_admin_headers, db_session_factory, ext_id="call-rev-adv"
    )

    oversized = client.post(
        f"/api/v1/violations/{violation_id}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "confirmed", "notes": "X" * 2500},
    )
    assert oversized.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    missing = client.post(
        f"/api/v1/violations/{uuid.uuid4()}/review",
        headers=compliance_reviewer_headers,
        json={"decision": "confirmed"},
    )
    assert missing.status_code == status.HTTP_404_NOT_FOUND
