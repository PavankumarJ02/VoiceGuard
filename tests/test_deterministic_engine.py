"""Unit tests for the deterministic policy engine (INV-10, rule types, evidence)."""

import uuid

from voiceguard.models.enums import Severity
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.services.deterministic_engine import DeterministicPolicyEngine


def test_prohibited_phrases_and_determinism_inv10() -> None:
    engine = DeterministicPolicyEngine()
    policy = DEV_ONLY_SAMPLE_POLICIES[0]
    policy_id = uuid.uuid4()
    segments = [
        {
            "speaker": "agent",
            "start_ms": 0,
            "end_ms": 1500,
            "text": "This has a GUARANTEED   return!",
        },
        {"speaker": "customer", "start_ms": 1600, "end_ms": 2200, "text": "Sounds great."},
    ]

    res1 = engine.evaluate(policy_id, policy["policy_key"], 1, policy["definition"], segments)
    res2 = engine.evaluate(policy_id, policy["policy_key"], 1, policy["definition"], segments)

    assert res1 == res2
    assert res1.has_critical is True
    assert len(res1.findings) == 1
    finding = res1.findings[0]
    assert finding.severity == Severity.CRITICAL
    assert finding.evidence_span["segment_index"] == 0
    assert finding.evidence_span["speaker"] == "agent"


def test_mandatory_disclosure_missing_vs_present() -> None:
    engine = DeterministicPolicyEngine()
    policy = DEV_ONLY_SAMPLE_POLICIES[1]
    policy_id = uuid.uuid4()

    missing_res = engine.evaluate(
        policy_id,
        policy["policy_key"],
        1,
        policy["definition"],
        [{"speaker": "agent", "start_ms": 0, "end_ms": 500, "text": "Hello, how can I help?"}],
    )
    assert missing_res.has_violations is True
    assert missing_res.findings[0].rule_id == "recording-disclosure-required"

    present_res = engine.evaluate(
        policy_id,
        policy["policy_key"],
        1,
        policy["definition"],
        [
            {
                "speaker": "agent",
                "start_ms": 0,
                "end_ms": 900,
                "text": "Hi, this call may be recorded for quality.",
            }
        ],
    )
    assert present_res.has_violations is False


def test_prohibited_pii_request_flagged() -> None:
    engine = DeterministicPolicyEngine()
    policy = DEV_ONLY_SAMPLE_POLICIES[2]
    policy_id = uuid.uuid4()

    res = engine.evaluate(
        policy_id,
        policy["policy_key"],
        1,
        policy["definition"],
        [{"speaker": "agent", "start_ms": 0, "end_ms": 900, "text": "Please read me your CVV."}],
    )
    assert res.has_critical is True
    assert res.findings[0].rule_id == "no-cvv-ssn-pin"
