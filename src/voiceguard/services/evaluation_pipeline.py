"""Hybrid safety evaluation pipeline with per-policy persistence and call aggregation."""

import hashlib
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from voiceguard.core.config import Settings
from voiceguard.core.metrics import increment_policy_finding, record_evaluation_latency
from voiceguard.models.enums import (
    AuditEventType,
    EvaluationOutcome,
    EvaluationStatus,
)
from voiceguard.models.foundation import AuditLog, Call, Evaluation, Policy, Transcript, Violation
from voiceguard.schemas.evaluations import LLMExecutionStatus, LLMProviderResponse
from voiceguard.services.deterministic_engine import DeterministicPolicyEngine
from voiceguard.services.llm_evaluator import (
    LLMEvaluatorProvider,
    get_llm_provider,
    validate_llm_output_and_evidence,
)
from voiceguard.services.reconciler import EvaluationReconciler, aggregate_call_outcome


def _utcnow() -> datetime:
    return datetime.now(UTC)


def compute_evaluation_idempotency_key(
    call_id: uuid.UUID,
    policy_id: uuid.UUID,
    policy_version: int,
    transcript_hash: str,
) -> str:
    """Deterministic key tying an evaluation to call, policy version, and transcript."""
    raw = f"{call_id}:{policy_id}:{policy_version}:{transcript_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class EvaluationPipelineService:
    """Coordinates deterministic rules, LLM evaluation, reconciliation, and audit logging."""

    def __init__(
        self,
        deterministic_engine: DeterministicPolicyEngine | None = None,
        reconciler: EvaluationReconciler | None = None,
    ) -> None:
        self._deterministic = deterministic_engine or DeterministicPolicyEngine()
        self._reconciler = reconciler or EvaluationReconciler()

    def evaluate_call(
        self,
        session: Session,
        call: Call,
        transcript: Transcript,
        settings: Settings,
        llm_provider: LLMEvaluatorProvider | None = None,
    ) -> EvaluationOutcome:
        """Evaluate all active policies for a call and set deterministic aggregate outcome."""
        provider = llm_provider or get_llm_provider(settings)
        active_policies = list(
            session.scalars(
                select(Policy)
                .where(Policy.is_active.is_(True))
                .order_by(Policy.policy_key.asc(), Policy.version.asc())
            ).all()
        )

        if not active_policies:
            call.aggregate_outcome = EvaluationOutcome.NEEDS_REVIEW.value
            call.status = EvaluationOutcome.NEEDS_REVIEW.value
            session.commit()
            return EvaluationOutcome.NEEDS_REVIEW

        outcomes: list[EvaluationOutcome] = []
        segments = transcript.segments_json

        for policy in active_policies:
            eval_t0 = time.perf_counter()
            eval_key = compute_evaluation_idempotency_key(
                call_id=call.id,
                policy_id=policy.id,
                policy_version=policy.version,
                transcript_hash=transcript.content_hash,
            )
            existing_eval = session.scalar(
                select(Evaluation).where(Evaluation.idempotency_key == eval_key)
            )
            if existing_eval is not None and existing_eval.outcome is not None:
                outcomes.append(EvaluationOutcome(existing_eval.outcome))
                continue

            evaluation = Evaluation(
                id=uuid.uuid4(),
                call_id=call.id,
                policy_id=policy.id,
                transcript_id=transcript.id,
                policy_key=policy.policy_key,
                policy_version=policy.version,
                policy_snapshot_json=policy.definition_json,
                idempotency_key=eval_key,
                status=EvaluationStatus.RUNNING.value,
                llm_provider=provider.provider_name,
                llm_model=provider.model_name,
                prompt_version=provider.prompt_version,
            )
            session.add(evaluation)
            session.flush()
            session.add(
                AuditLog(
                    call_id=call.id,
                    entity_type="evaluation",
                    entity_id=evaluation.id,
                    trace_id=call.trace_id,
                    event_type=AuditEventType.EVALUATION_STARTED.value,
                    actor="worker.evaluator",
                    payload_json={
                        "evaluation_id": str(evaluation.id),
                        "policy_id": str(policy.id),
                        "policy_key": policy.policy_key,
                        "policy_version": policy.version,
                    },
                )
            )
            session.flush()

            det_result = self._deterministic.evaluate(
                policy_id=policy.id,
                policy_key=policy.policy_key,
                policy_version=policy.version,
                definition_json=policy.definition_json,
                segments=segments,
            )

            llm_response = provider.evaluate(
                segments=segments,
                policy_snapshot=policy.definition_json,
                timeout_seconds=settings.llm_timeout_seconds,
            )

            # Enforce strict evidence validation even for injected/mock providers.
            if (
                llm_response.status == LLMExecutionStatus.SUCCEEDED
                and llm_response.output is not None
            ):
                validated, err = validate_llm_output_and_evidence(
                    llm_response.output.model_dump(),
                    segments,
                    policy.definition_json,
                )
                if validated is None:
                    llm_response = LLMProviderResponse(
                        status=LLMExecutionStatus.INVALID_OUTPUT,
                        provider=llm_response.provider,
                        model=llm_response.model,
                        prompt_version=llm_response.prompt_version,
                        output=None,
                        error_detail=err,
                    )

            reconciled = self._reconciler.reconcile(
                deterministic=det_result,
                llm_response=llm_response,
                segments=segments,
                confidence_threshold=settings.llm_confidence_threshold,
            )

            evaluation.deterministic_result_json = det_result.model_dump(mode="json")
            evaluation.llm_result_json = llm_response.model_dump(mode="json")
            evaluation.outcome = reconciled.outcome.value
            evaluation.confidence = reconciled.confidence
            evaluation.reconciliation_reason = reconciled.reason
            evaluation.status = (
                EvaluationStatus.FAILED.value
                if reconciled.outcome == EvaluationOutcome.EVALUATION_FAILED
                else EvaluationStatus.COMPLETED.value
            )
            evaluation.completed_at = _utcnow()

            for item in reconciled.violations:
                increment_policy_finding({"severity": item.severity.value})
                violation = Violation(
                    id=uuid.uuid4(),
                    evaluation_id=evaluation.id,
                    policy_id=policy.id,
                    transcript_id=transcript.id,
                    rule_id=item.rule_id,
                    detection_method=item.detection_method.value,
                    severity=item.severity.value,
                    confidence=item.confidence,
                    requires_review=item.requires_review,
                    evidence_span=item.evidence_span,
                    rationale=item.rationale,
                )
                session.add(violation)
                session.flush()
                session.add(
                    AuditLog(
                        call_id=call.id,
                        violation_id=violation.id,
                        entity_type="violation",
                        entity_id=violation.id,
                        trace_id=call.trace_id,
                        event_type=AuditEventType.VIOLATION_RECORDED.value,
                        actor="worker.evaluator",
                        payload_json={
                            "evaluation_id": str(evaluation.id),
                            "violation_id": str(violation.id),
                            "policy_id": str(policy.id),
                            "policy_version": policy.version,
                            "rule_id": violation.rule_id,
                            "detection_method": violation.detection_method,
                            "severity": violation.severity,
                        },
                    )
                )

            final_event = (
                AuditEventType.EVALUATION_FAILED.value
                if reconciled.outcome == EvaluationOutcome.EVALUATION_FAILED
                else AuditEventType.EVALUATION_COMPLETED.value
            )
            session.add(
                AuditLog(
                    call_id=call.id,
                    entity_type="evaluation",
                    entity_id=evaluation.id,
                    trace_id=call.trace_id,
                    event_type=final_event,
                    actor="worker.evaluator",
                    payload_json={
                        "evaluation_id": str(evaluation.id),
                        "policy_key": policy.policy_key,
                        "policy_version": policy.version,
                        "outcome": reconciled.outcome.value,
                        "violation_count": len(reconciled.violations),
                    },
                )
            )
            record_evaluation_latency(
                (time.perf_counter() - eval_t0) * 1000.0,
                {"outcome": reconciled.outcome.value},
            )
            outcomes.append(reconciled.outcome)

        aggregate = aggregate_call_outcome(outcomes)
        call.aggregate_outcome = aggregate.value
        call.status = aggregate.value
        session.commit()
        return aggregate
