"""Schemas for deterministic findings, LLM structured output, and reconciliation."""

import uuid
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from voiceguard.models.enums import DetectionMethod, EvaluationOutcome, Severity


class DeterministicFinding(BaseModel):
    """Evidence-based finding emitted by the deterministic policy engine."""

    policy_id: uuid.UUID
    policy_key: str
    policy_version: int
    rule_id: str
    severity: Severity
    evidence_span: dict[str, Any]
    explanation: str
    detection_method: DetectionMethod = DetectionMethod.DETERMINISTIC
    confidence: float = 1.0
    requires_review: bool = False


class DeterministicResult(BaseModel):
    """Complete deterministic evaluation output for one policy."""

    findings: list[DeterministicFinding] = Field(default_factory=list)
    has_critical: bool = False
    has_violations: bool = False


class LLMFindingSchema(BaseModel):
    """Single structured finding returned by an LLM safety evaluator."""

    rule_reference: str = Field(..., min_length=1, max_length=128)
    severity: Severity
    segment_index: int = Field(..., ge=0)
    excerpt: str = Field(..., min_length=1, max_length=1000)
    rationale: str = Field(..., min_length=1, max_length=1000)


class LLMEvaluationOutput(BaseModel):
    """Strictly validated JSON schema required from every LLM evaluator provider."""

    verdict: Literal["compliant", "violation", "uncertain"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    findings: list[LLMFindingSchema] = Field(default_factory=list)
    summary: str = Field(..., min_length=1, max_length=2000)


class LLMExecutionStatus(StrEnum):
    """Execution status of the LLM evaluator step."""

    SUCCEEDED = "succeeded"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    INVALID_OUTPUT = "invalid_output"
    ERROR = "error"


class LLMProviderResponse(BaseModel):
    """Normalized wrapper returned by LLMEvaluatorProvider implementations."""

    status: LLMExecutionStatus
    provider: str
    model: str
    prompt_version: str
    output: LLMEvaluationOutput | None = None
    error_detail: str | None = None


class ReconciledViolation(BaseModel):
    """Violation ready to be persisted with policy and transcript evidence."""

    rule_id: str
    detection_method: DetectionMethod
    severity: Severity
    confidence: float | None
    requires_review: bool
    evidence_span: dict[str, Any]
    rationale: str


class ReconciliationResult(BaseModel):
    """Final reconciled policy-level evaluation outcome and violations."""

    outcome: EvaluationOutcome
    confidence: float | None
    reason: str
    violations: list[ReconciledViolation] = Field(default_factory=list)
