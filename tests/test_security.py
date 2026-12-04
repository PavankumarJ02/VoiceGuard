"""Tests for API-key authentication and role-ready authorization."""

from fastapi import status
from fastapi.testclient import TestClient


def test_missing_api_key_returns_401(client: TestClient) -> None:
    response = client.post(
        "/api/v1/calls",
        headers={"Idempotency-Key": "idem-unauth-1"},
        json={
            "external_call_id": "ext-unauth-1",
            "agent_id": "agent-1",
            "conversation_timestamp": "2026-12-04T10:00:00Z",
            "source_type": "audio_pending",
        },
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_invalid_api_key_returns_401(client: TestClient) -> None:
    response = client.get(
        "/api/v1/calls/00000000-0000-0000-0000-000000000001",
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
