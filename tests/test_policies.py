"""Tests for versioned policy management, audit events, and concurrency safety."""

from concurrent.futures import ThreadPoolExecutor

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.models.enums import AuditEventType
from voiceguard.models.foundation import AuditLog, Policy


def _sample_policy_payload(policy_key: str = "no-guarantees") -> dict:
    return {
        "policy_key": policy_key,
        "name": "No Financial Guarantees",
        "is_active": True,
        "definition": {
            "description": "Prohibit guaranteed return claims.",
            "rules": [
                {
                    "rule_id": "no-guaranteed-returns",
                    "rule_type": "prohibited_phrases",
                    "severity": "critical",
                    "speaker_scope": "agent",
                    "patterns": ["guaranteed return"],
                    "description": "Do not guarantee returns.",
                }
            ],
        },
    }


def test_policy_lifecycle_and_audit_events(
    client: TestClient,
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    r1 = client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=_sample_policy_payload(),
    )
    assert r1.status_code == status.HTTP_201_CREATED
    assert r1.json()["version"] == 1
    p1_id = r1.json()["id"]

    r2 = client.post(
        "/api/v1/policies",
        headers=compliance_admin_headers,
        json=_sample_policy_payload(),
    )
    assert r2.status_code == status.HTTP_201_CREATED
    assert r2.json()["version"] == 2

    patch = client.patch(
        f"/api/v1/policies/{p1_id}/status",
        headers=compliance_admin_headers,
        json={"is_active": False},
    )
    assert patch.status_code == status.HTTP_200_OK
    assert patch.json()["is_active"] is False

    active_list = client.get(
        "/api/v1/policies?active_only=true",
        headers=compliance_admin_headers,
    )
    assert active_list.status_code == status.HTTP_200_OK
    assert len(active_list.json()) == 1
    assert active_list.json()[0]["version"] == 2

    with db_session_factory() as session:
        events = list(session.scalars(select(AuditLog.event_type)).all())
        assert AuditEventType.POLICY_CREATED.value in events
        assert AuditEventType.POLICY_VERSION_CREATED.value in events
        assert AuditEventType.POLICY_STATUS_CHANGED.value in events


def test_concurrent_policy_version_creation_produces_distinct_versions(
    client: TestClient,
    compliance_admin_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    payload = _sample_policy_payload("concurrent-policy")

    def _create(_idx: int) -> int:
        return client.post(
            "/api/v1/policies",
            headers=compliance_admin_headers,
            json=payload,
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(_create, range(5)))

    assert all(code in (status.HTTP_201_CREATED, status.HTTP_409_CONFLICT) for code in codes)
    assert status.HTTP_201_CREATED in codes

    with db_session_factory() as session:
        versions = list(
            session.scalars(
                select(Policy.version)
                .where(Policy.policy_key == "concurrent-policy")
                .order_by(Policy.version.asc())
            ).all()
        )
        assert len(versions) == len(set(versions))
        assert versions == list(range(1, len(versions) + 1))
