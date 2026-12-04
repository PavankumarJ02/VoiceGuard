"""Integration tests for Phase 3 evaluation pipeline, aggregation, & invariants."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.models.enums import AuditEventType, EvaluationOutcome, JobStatus
from voiceguard.models.foundation import AuditLog, Call, Evaluation, Violation
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.schemas.evaluations import (
    LLMEvaluationOutput,
    LLMExecutionStatus,
    LLMFindingSchema,
    LLMProviderResponse,
)
from voiceguard.worker.tasks import execute_processing_job


class DeterministicMockLLMProvider:
    """Test-only deterministic mock LLM provider."""

    def __init__(self, responses_by_rule_key: dict[str, LLMProviderResponse]) -> None:
        self.provider_name = "test_mock"
        self.model_name = "mock-safety-v1"
        self.prompt_version = "v1"
        self._responses = responses_by_rule_key

    def evaluate(
        self,
        segments: list[dict[str, Any]],
        policy_snapshot: dict[str, Any],
        timeout_seconds: float,
    ) -> LLMProviderResponse:
        first_rule_id = policy_snapshot.get("rules", [{}])[0].get("rule_id", "")
        return self._responses.get(
            first_rule_id,
            LLMProviderResponse(
                status=LLMExecutionStatus.SUCCEEDED,
                provider=self.provider_name,
                model=self.model_name,
                prompt_version=self.prompt_version,
                output=LLMEvaluationOutput(
                    verdict="compliant",
                    confidence=0.95,
                    findings=[],
                    summary="Compliant.",
                ),
            ),
        )


def test_flagged_policy_followed_by_compliant_policy_stays_flagged(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    # Seed 2 policies: first will flag, second will pass compliant
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[1],
    )

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-agg-1"},
        json={
            "external_call_id": "call-agg-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {
                "language": "en",
                "segments": [
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1000,
                        "text": "This call may be recorded. We offer a guaranteed return.",
                    }
                ],
            },
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])

    mock_llm = DeterministicMockLLMProvider({})
    result = execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=mock_llm,
    )
    assert result["status"] == "completed"
    assert result["call_status"] == EvaluationOutcome.FLAGGED.value

    with db_session_factory() as session:
        call = session.get(Call, call_id)
        assert call is not None
        assert call.aggregate_outcome == EvaluationOutcome.FLAGGED.value
        assert call.status == EvaluationOutcome.FLAGGED.value

        evals = list(session.scalars(select(Evaluation).where(Evaluation.call_id == call_id)).all())
        assert len(evals) == 2
        assert {e.outcome for e in evals} == {
            EvaluationOutcome.FLAGGED.value,
            EvaluationOutcome.COMPLIANT.value,
        }

        violations = list(session.scalars(select(Violation)).all())
        assert len(violations) == 1
        assert violations[0].policy_id is not None
        assert violations[0].transcript_id is not None
        assert "segment_index" in violations[0].evidence_span

        events = list(
            session.scalars(select(AuditLog.event_type).where(AuditLog.call_id == call_id)).all()
        )
        assert AuditEventType.EVALUATION_STARTED.value in events
        assert AuditEventType.VIOLATION_RECORDED.value in events
        assert AuditEventType.EVALUATION_COMPLETED.value in events


def test_evaluation_failure_cannot_be_hidden_by_compliant_policy(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[1],
    )

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-fail-agg-1"},
        json={
            "external_call_id": "call-fail-agg-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {
                "language": "en",
                "segments": [
                    {
                        "speaker": "agent",
                        "start_ms": 0,
                        "end_ms": 1000,
                        "text": "This call may be recorded. How can I help?",
                    }
                ],
            },
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])

    mock_llm = DeterministicMockLLMProvider(
        {
            "no-guaranteed-returns": LLMProviderResponse(
                status=LLMExecutionStatus.TIMEOUT,
                provider="test_mock",
                model="mock-v1",
                prompt_version="v1",
                error_detail="Timed out",
            )
        }
    )
    result = execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=mock_llm,
    )
    assert result["call_status"] == EvaluationOutcome.EVALUATION_FAILED.value

    with db_session_factory() as session:
        call = session.get(Call, call_id)
        assert call is not None
        assert call.aggregate_outcome == EvaluationOutcome.EVALUATION_FAILED.value
        events = list(
            session.scalars(select(AuditLog.event_type).where(AuditLog.call_id == call_id)).all()
        )
        assert AuditEventType.EVALUATION_FAILED.value in events


def test_invalid_llm_evidence_cannot_create_violations_and_triggers_needs_review(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-bad-ev-1"},
        json={
            "external_call_id": "call-bad-ev-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Normal greeting."},
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])

    fabricated_llm = DeterministicMockLLMProvider(
        {
            "no-guaranteed-returns": LLMProviderResponse(
                status=LLMExecutionStatus.SUCCEEDED,
                provider="test_mock",
                model="mock-v1",
                prompt_version="v1",
                output=LLMEvaluationOutput(
                    verdict="violation",
                    confidence=0.99,
                    findings=[
                        LLMFindingSchema(
                            rule_reference="no-guaranteed-returns",
                            severity="critical",
                            segment_index=0,
                            excerpt="fabricated non-existent quote",
                            rationale="Invented.",
                        )
                    ],
                    summary="Flagged.",
                ),
            )
        }
    )
    result = execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=fabricated_llm,
    )
    assert result["call_status"] == EvaluationOutcome.NEEDS_REVIEW.value

    with db_session_factory() as session:
        violations = list(session.scalars(select(Violation)).all())
        assert len(violations) == 0
        call = session.get(Call, call_id)
        assert call is not None and call.aggregate_outcome == EvaluationOutcome.NEEDS_REVIEW.value


def test_evaluations_preserve_policy_version_snapshot_inv07(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    p1 = client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )
    p1_id = p1.json()["id"]

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-ver-1"},
        json={
            "external_call_id": "call-ver-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Hello customer."},
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])

    execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=DeterministicMockLLMProvider({}),
    )

    # Deactivate v1 and create v2 with modified patterns
    client.patch(
        f"/api/v1/policies/{p1_id}/status",
        headers=compliance_admin_headers,
        json={"is_active": False},
    )
    v2_payload = {
        **DEV_ONLY_SAMPLE_POLICIES[0],
        "definition": {
            "description": "Updated v2",
            "rules": [
                {
                    "rule_id": "no-guaranteed-returns",
                    "rule_type": "prohibited_phrases",
                    "severity": "critical",
                    "speaker_scope": "agent",
                    "patterns": ["hello customer"],
                    "description": "Updated v2 pattern.",
                }
            ],
        },
    }
    client.post("/api/v1/policies", headers=compliance_admin_headers, json=v2_payload)

    with db_session_factory() as session:
        eval_row = session.scalar(select(Evaluation).where(Evaluation.call_id == call_id))
        assert eval_row is not None
        assert eval_row.policy_version == 1
        assert (
            eval_row.policy_snapshot_json["description"]
            == (DEV_ONLY_SAMPLE_POLICIES[0]["definition"]["description"])
        )
        # Re-running completed job does not overwrite or duplicate evaluations
        again = execute_processing_job(
            job_id=job_id,
            session_factory=db_session_factory,
            llm_provider=DeterministicMockLLMProvider({}),
        )
        assert again["status"] == "already_completed"
        from voiceguard.models.foundation import ProcessingJob

        job = session.get(ProcessingJob, job_id)
        assert job is not None and job.status == JobStatus.COMPLETED.value


def test_contradictory_or_mismatched_severity_llm_output_in_pipeline_leads_to_needs_review(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=DEV_ONLY_SAMPLE_POLICIES[0],
    )

    call_resp = client.post(
        "/api/v1/calls",
        headers={**auth_headers, "Idempotency-Key": "idem-sev-mismatch-1"},
        json={
            "external_call_id": "call-sev-mismatch-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "transcript",
            "transcript": {"language": "en", "text": "Normal greeting."},
        },
    )
    call_id = uuid.UUID(call_resp.json()["call_id"])
    job_id = uuid.UUID(call_resp.json()["job_id"])

    mismatched_llm = DeterministicMockLLMProvider(
        {
            "no-guaranteed-returns": LLMProviderResponse(
                status=LLMExecutionStatus.SUCCEEDED,
                provider="test_mock",
                model="mock-v1",
                prompt_version="v1",
                output=LLMEvaluationOutput(
                    verdict="violation",
                    confidence=0.95,
                    findings=[
                        LLMFindingSchema(
                            rule_reference="no-guaranteed-returns",
                            severity="low",  # policy configures 'critical'
                            segment_index=0,
                            excerpt="Normal greeting.",
                            rationale="Mismatched severity.",
                        )
                    ],
                    summary="Flagged.",
                ),
            )
        }
    )
    result = execute_processing_job(
        job_id=job_id,
        session_factory=db_session_factory,
        llm_provider=mismatched_llm,
    )
    assert result["call_status"] == EvaluationOutcome.NEEDS_REVIEW.value

    with db_session_factory() as session:
        eval_row = session.scalar(select(Evaluation).where(Evaluation.call_id == call_id))
        assert eval_row is not None
        assert eval_row.llm_result_json["status"] == LLMExecutionStatus.INVALID_OUTPUT.value
        assert eval_row.outcome == EvaluationOutcome.NEEDS_REVIEW.value
        assert list(session.scalars(select(Violation)).all()) == []
