"""Pydantic schemas for versioned safety/compliance policies."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from voiceguard.models.enums import RuleType, Severity


class PolicyRuleSchema(BaseModel):
    """Single deterministic rule inside a policy definition."""

    rule_id: str = Field(..., min_length=1, max_length=128)
    rule_type: RuleType
    severity: Severity
    patterns: list[str] = Field(..., min_length=1)
    speaker_scope: Literal["agent", "customer", "any"] = "agent"
    description: str = Field(..., min_length=1, max_length=500)

    @field_validator("rule_id", "description")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be blank.")
        return stripped

    @field_validator("patterns")
    @classmethod
    def _validate_patterns(cls, patterns: list[str]) -> list[str]:
        cleaned = [p.strip() for p in patterns if p and p.strip()]
        if not cleaned:
            raise ValueError("patterns must contain at least one non-empty pattern.")
        return cleaned


class PolicyDefinitionSchema(BaseModel):
    """Validated policy definition stored as an immutable JSON snapshot."""

    description: str = Field(..., min_length=1, max_length=1000)
    rules: list[PolicyRuleSchema] = Field(..., min_length=1)
    llm_instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("rules")
    @classmethod
    def _unique_rule_ids(cls, rules: list[PolicyRuleSchema]) -> list[PolicyRuleSchema]:
        seen: set[str] = set()
        for rule in rules:
            if rule.rule_id in seen:
                raise ValueError(f"Duplicate rule_id '{rule.rule_id}' in policy definition.")
            seen.add(rule.rule_id)
        return rules


class PolicyCreateRequest(BaseModel):
    """Request body for creating a policy or a new immutable version of an existing policy_key."""

    policy_key: str = Field(..., min_length=1, max_length=128, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(..., min_length=1, max_length=255)
    definition: PolicyDefinitionSchema
    is_active: bool = True


class PolicyStatusUpdateRequest(BaseModel):
    """Request body for activating/deactivating an existing policy version."""

    is_active: bool


class PolicyResponse(BaseModel):
    """API representation of a versioned policy."""

    id: uuid.UUID
    policy_key: str
    version: int
    name: str
    definition: PolicyDefinitionSchema
    is_active: bool
    created_at: datetime
