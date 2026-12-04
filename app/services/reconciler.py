"""Result reconciliation and deterministic call-level outcome aggregation."""

from typing import Any

from app.models.enums import DetectionMethod, EvaluationOutcome
from app.schemas.evaluations import (
    DeterministicResult,
    LLMExecutionStatus,
    LLMProviderResponse,
    ReconciledViolation,
    ReconciliationResult,
)

CALL_OUTCOME_PRECEDENCE: dict[EvaluationOutcome, int] = {
    EvaluationOutcome.EVALUATION_FAILED: 1,
    EvaluationOutcome.NEEDS_REVIEW: 2,
    EvaluationOutcome.FLAGGED: 3,
    EvaluationOutcome.COMPLIANT: 4,
}


def aggregate_call_outcome(outcomes: list[EvaluationOutcome]) -> EvaluationOutcome:
    """Deterministically aggregate policy-level outcomes for a call.

    Precedence (highest to lowest):
        1. evaluation_failed
        2. needs_review
        3. flagged
        4. compliant
    """
    if not outcomes:
        return EvaluationOutcome.NEEDS_REVIEW
    return min(outcomes, key=lambda item: CALL_OUTCOME_PRECEDENCE[item])


class EvaluationReconciler:
    """Reconciles deterministic policy findings with structured LLM evaluator output."""

    def reconcile(
        self,
        deterministic: DeterministicResult,
        llm_response: LLMProviderResponse,
        segments: list[dict[str, Any]],
        confidence_threshold: float,
    ) -> ReconciliationResult:
        """Compute explicit policy-level outcome and persistable violations."""
        violations: list[ReconciledViolation] = [
            ReconciledViolation(
                rule_id=f.rule_id,
                detection_method=DetectionMethod.DETERMINISTIC,
                severity=f.severity,
                confidence=f.confidence,
                requires_review=f.requires_review,
                evidence_span=f.evidence_span,
                rationale=f.explanation,
            )
            for f in deterministic.findings
        ]

        llm_output = llm_response.output
        if llm_response.status == LLMExecutionStatus.SUCCEEDED and llm_output is not None:
            for lf in llm_output.findings:
                seg = segments[lf.segment_index]
                violations.append(
                    ReconciledViolation(
                        rule_id=lf.rule_reference,
                        detection_method=DetectionMethod.LLM,
                        severity=lf.severity,
                        confidence=llm_output.confidence,
                        requires_review=llm_output.confidence < confidence_threshold,
                        evidence_span={
                            "segment_index": lf.segment_index,
                            "speaker": seg.get("speaker", "unknown"),
                            "start_ms": seg.get("start_ms"),
                            "end_ms": seg.get("end_ms"),
                            "excerpt": lf.excerpt,
                        },
                        rationale=lf.rationale,
                    )
                )

        # INV-04: Critical deterministic findings must NEVER be overridden as compliant.
        if deterministic.has_critical:
            return ReconciliationResult(
                outcome=EvaluationOutcome.FLAGGED,
                confidence=1.0,
                reason="Critical deterministic policy violation detected.",
                violations=violations,
            )

        if deterministic.has_violations:
            return ReconciliationResult(
                outcome=EvaluationOutcome.FLAGGED,
                confidence=1.0,
                reason="Deterministic policy violation detected.",
                violations=violations,
            )

        # INV-05: LLM failure/timeout/unavailable/invalid/low-confidence never becomes compliant.
        if llm_response.status in (
            LLMExecutionStatus.UNAVAILABLE,
            LLMExecutionStatus.TIMEOUT,
            LLMExecutionStatus.ERROR,
        ):
            return ReconciliationResult(
                outcome=EvaluationOutcome.EVALUATION_FAILED,
                confidence=None,
                reason=llm_response.error_detail or "LLM evaluator failed or is unavailable.",
                violations=violations,
            )

        if llm_response.status == LLMExecutionStatus.INVALID_OUTPUT or llm_output is None:
            return ReconciliationResult(
                outcome=EvaluationOutcome.NEEDS_REVIEW,
                confidence=None,
                reason=(
                    llm_response.error_detail
                    or "LLM output failed schema or evidence validation."
                ),
                violations=violations,
            )

        if llm_output.verdict == "uncertain" or llm_output.confidence < confidence_threshold:
            return ReconciliationResult(
                outcome=EvaluationOutcome.NEEDS_REVIEW,
                confidence=llm_output.confidence,
                reason="LLM evaluation uncertain or below confidence threshold.",
                violations=violations,
            )

        if llm_output.verdict == "violation" or len(llm_output.findings) > 0:
            return ReconciliationResult(
                outcome=EvaluationOutcome.FLAGGED,
                confidence=llm_output.confidence,
                reason="LLM evaluator identified policy violation with validated evidence.",
                violations=violations,
            )

        return ReconciliationResult(
            outcome=EvaluationOutcome.COMPLIANT,
            confidence=llm_output.confidence,
            reason="No deterministic violations and LLM evaluator confirmed compliance.",
            violations=violations,
        )
