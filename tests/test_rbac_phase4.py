"""RBAC least-privilege tests across ingestion, reviewer, compliance_admin, & system_admin."""

import uuid

from fastapi import status
from fastapi.testclient import TestClient

from app.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES


def test_cross_role_access_denied_with_403(
    client: TestClient,
    auth_headers: dict[str, str],
    compliance_reviewer_headers: dict[str, str],
    compliance_admin_headers: dict[str, str],
    system_admin_headers: dict[str, str],
) -> None:
    fake_id = uuid.uuid4()

    # Ingestion client cannot manage policies, inspect/review violations, or retry jobs
    assert (
        client.post(
            "/api/v1/policies",
            headers=auth_headers,
            json=DEV_ONLY_SAMPLE_POLICIES[0],
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.get("/api/v1/violations", headers=auth_headers).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.post(
            f"/api/v1/violations/{fake_id}/review",
            headers=auth_headers,
            json={"decision": "confirmed"},
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.get("/api/v1/jobs", headers=auth_headers).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Compliance reviewer can list violations/policies, but cannot create policies or retry jobs
    assert (
        client.get("/api/v1/violations", headers=compliance_reviewer_headers).status_code
        == status.HTTP_200_OK
    )
    assert (
        client.get("/api/v1/policies", headers=compliance_reviewer_headers).status_code
        == status.HTTP_200_OK
    )
    assert (
        client.post(
            "/api/v1/policies",
            headers=compliance_reviewer_headers,
            json=DEV_ONLY_SAMPLE_POLICIES[0],
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.post(
            f"/api/v1/jobs/{fake_id}/retry",
            headers=compliance_reviewer_headers,
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Compliance admin cannot inspect/retry system jobs
    assert (
        client.get("/api/v1/jobs", headers=compliance_admin_headers).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.post(f"/api/v1/jobs/{fake_id}/retry", headers=compliance_admin_headers).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # System admin can list jobs, but cannot create policies or submit review decisions
    assert (
        client.get("/api/v1/jobs", headers=system_admin_headers).status_code
        == status.HTTP_200_OK
    )
    assert (
        client.post(
            "/api/v1/policies",
            headers=system_admin_headers,
            json=DEV_ONLY_SAMPLE_POLICIES[0],
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client.post(
            f"/api/v1/violations/{fake_id}/review",
            headers=system_admin_headers,
            json={"decision": "confirmed"},
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
