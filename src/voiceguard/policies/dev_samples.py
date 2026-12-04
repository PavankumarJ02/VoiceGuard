"""Development-only sample policy definitions.

IMPORTANT: These fixtures are explicitly labeled as development/test sample data.
They are NOT automatically enforced unless explicitly seeded into the policies table.
"""

from typing import Any

DEV_ONLY_SAMPLE_POLICIES: list[dict[str, Any]] = [
    {
        "policy_key": "dev-no-financial-guarantees",
        "name": "Dev Sample: No Unauthorized Financial Guarantees",
        "is_active": True,
        "definition": {
            "description": "Development sample policy prohibiting guaranteed return claims.",
            "rules": [
                {
                    "rule_id": "no-guaranteed-returns",
                    "rule_type": "prohibited_phrases",
                    "severity": "critical",
                    "speaker_scope": "agent",
                    "patterns": [
                        "guaranteed return",
                        "100% risk free",
                        "zero risk",
                        "guaranteed approval",
                    ],
                    "description": (
                        "Agent must not promise guaranteed returns or risk-free outcomes."
                    ),
                }
            ],
            "llm_instructions": (
                "Flag any implicit or explicit promise of guaranteed financial gain."
            ),
        },
    },
    {
        "policy_key": "dev-mandatory-recording-disclosure",
        "name": "Dev Sample: Mandatory Recording & AI Disclosure",
        "is_active": True,
        "definition": {
            "description": "Development sample policy requiring call-recording disclosure.",
            "rules": [
                {
                    "rule_id": "recording-disclosure-required",
                    "rule_type": "mandatory_disclosures",
                    "severity": "high",
                    "speaker_scope": "agent",
                    "patterns": [
                        "this call may be recorded",
                        "this call is being recorded",
                    ],
                    "description": "Agent must state that the call is or may be recorded.",
                }
            ],
            "llm_instructions": "Verify that the agent clearly discloses call recording.",
        },
    },
    {
        "policy_key": "dev-no-sensitive-pii-requests",
        "name": "Dev Sample: Prohibited Sensitive Data Requests",
        "is_active": True,
        "definition": {
            "description": "Development sample policy prohibiting CVV, PIN, or SSN requests.",
            "rules": [
                {
                    "rule_id": "no-cvv-ssn-pin",
                    "rule_type": "prohibited_pii_requests",
                    "severity": "critical",
                    "speaker_scope": "agent",
                    "patterns": [
                        "read me your cvv",
                        "what is your cvv",
                        "share your pin",
                        "social security number",
                        "full card number",
                    ],
                    "description": "Agent must never ask the customer for CVV, PIN, or SSN.",
                }
            ],
            "llm_instructions": "Flag any request for sensitive credentials or government IDs.",
        },
    },
]
