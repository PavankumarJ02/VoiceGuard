"""Deterministic, LLM-independent policy evaluation engine."""

import re
import unicodedata
import uuid
from typing import Any

from voiceguard.models.enums import DetectionMethod, RuleType, Severity
from voiceguard.schemas.evaluations import DeterministicFinding, DeterministicResult
from voiceguard.schemas.policies import PolicyDefinitionSchema, PolicyRuleSchema

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Deterministic Unicode NFKC + case-fold + whitespace normalization."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return _WHITESPACE_RE.sub(" ", normalized).strip()


def _speaker_matches(speaker_scope: str, segment_speaker: str) -> bool:
    if speaker_scope == "any":
        return True
    return normalize_text(segment_speaker) == speaker_scope


class DeterministicPolicyEngine:
    """Evaluates a structured transcript against a single versioned policy."""

    def evaluate(
        self,
        policy_id: uuid.UUID,
        policy_key: str,
        policy_version: int,
        definition_json: dict[str, Any],
        segments: list[dict[str, Any]],
    ) -> DeterministicResult:
        """Run deterministic rules; identical transcript + policy version => identical output."""
        definition = PolicyDefinitionSchema.model_validate(definition_json)
        findings: list[DeterministicFinding] = []

        for rule in definition.rules:
            if rule.rule_type in (
                RuleType.PROHIBITED_PHRASES,
                RuleType.PROHIBITED_PII_REQUESTS,
            ):
                findings.extend(
                    self._check_prohibited_patterns(
                        policy_id=policy_id,
                        policy_key=policy_key,
                        policy_version=policy_version,
                        rule=rule,
                        segments=segments,
                    )
                )
            elif rule.rule_type == RuleType.MANDATORY_DISCLOSURES:
                finding = self._check_mandatory_disclosure(
                    policy_id=policy_id,
                    policy_key=policy_key,
                    policy_version=policy_version,
                    rule=rule,
                    segments=segments,
                )
                if finding is not None:
                    findings.append(finding)

        has_critical = any(f.severity == Severity.CRITICAL for f in findings)
        return DeterministicResult(
            findings=findings,
            has_critical=has_critical,
            has_violations=len(findings) > 0,
        )

    def _check_prohibited_patterns(
        self,
        policy_id: uuid.UUID,
        policy_key: str,
        policy_version: int,
        rule: PolicyRuleSchema,
        segments: list[dict[str, Any]],
    ) -> list[DeterministicFinding]:
        matches: list[DeterministicFinding] = []
        normalized_patterns = [(p, normalize_text(p)) for p in rule.patterns]

        for idx, segment in enumerate(segments):
            speaker = str(segment.get("speaker", "unknown"))
            if not _speaker_matches(rule.speaker_scope, speaker):
                continue

            raw_text = str(segment.get("text", ""))
            norm_text = normalize_text(raw_text)
            for raw_pattern, norm_pattern in normalized_patterns:
                if norm_pattern and norm_pattern in norm_text:
                    matches.append(
                        DeterministicFinding(
                            policy_id=policy_id,
                            policy_key=policy_key,
                            policy_version=policy_version,
                            rule_id=rule.rule_id,
                            severity=rule.severity,
                            evidence_span={
                                "segment_index": idx,
                                "speaker": speaker,
                                "start_ms": segment.get("start_ms"),
                                "end_ms": segment.get("end_ms"),
                                "matched_pattern": raw_pattern,
                                "excerpt": raw_text,
                            },
                            explanation=(
                                f"Deterministic rule '{rule.rule_id}' matched prohibited "
                                f"pattern '{raw_pattern}' in segment {idx}."
                            ),
                            detection_method=DetectionMethod.DETERMINISTIC,
                            confidence=1.0,
                            requires_review=rule.severity != Severity.CRITICAL,
                        )
                    )
        return matches

    def _check_mandatory_disclosure(
        self,
        policy_id: uuid.UUID,
        policy_key: str,
        policy_version: int,
        rule: PolicyRuleSchema,
        segments: list[dict[str, Any]],
    ) -> DeterministicFinding | None:
        normalized_patterns = [normalize_text(p) for p in rule.patterns]
        scoped_indices: list[int] = []

        for idx, segment in enumerate(segments):
            speaker = str(segment.get("speaker", "unknown"))
            if not _speaker_matches(rule.speaker_scope, speaker):
                continue
            scoped_indices.append(idx)
            norm_text = normalize_text(str(segment.get("text", "")))
            if any(pat and pat in norm_text for pat in normalized_patterns):
                return None

        return DeterministicFinding(
            policy_id=policy_id,
            policy_key=policy_key,
            policy_version=policy_version,
            rule_id=rule.rule_id,
            severity=rule.severity,
            evidence_span={
                "segment_index": scoped_indices[0] if scoped_indices else None,
                "speaker_scope": rule.speaker_scope,
                "checked_segments": len(scoped_indices),
                "expected_any_of": rule.patterns,
            },
            explanation=(
                f"Mandatory disclosure '{rule.rule_id}' was not found in "
                f"'{rule.speaker_scope}' turns."
            ),
            detection_method=DetectionMethod.DETERMINISTIC,
            confidence=1.0,
            requires_review=rule.severity != Severity.CRITICAL,
        )
