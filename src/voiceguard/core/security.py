"""Environment-backed multi-role API-key authentication and RBAC dependencies."""

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from voiceguard.core.config import Settings, get_settings
from voiceguard.models.enums import ActorRole

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated caller context with explicit role and scopes."""

    subject: str
    role: ActorRole
    scopes: frozenset[str]


def _role_key_table(settings: Settings) -> list[tuple[str, ActorRole, str, frozenset[str]]]:
    entries: list[tuple[str, ActorRole, str, frozenset[str]]] = [
        (
            settings.api_key,
            ActorRole.INGESTION_CLIENT,
            "ingestion-client",
            frozenset({"calls:write", "calls:read"}),
        ),
    ]
    if settings.compliance_reviewer_api_key:
        entries.append(
            (
                settings.compliance_reviewer_api_key,
                ActorRole.COMPLIANCE_REVIEWER,
                "compliance-reviewer",
                frozenset({"violations:read", "reviews:write", "audit:read", "policies:read"}),
            )
        )
    if settings.compliance_admin_api_key:
        entries.append(
            (
                settings.compliance_admin_api_key,
                ActorRole.COMPLIANCE_ADMIN,
                "compliance-admin",
                frozenset(
                    {
                        "calls:write",
                        "calls:read",
                        "policies:write",
                        "policies:read",
                        "violations:read",
                        "reviews:write",
                        "audit:read",
                    }
                ),
            )
        )
    if settings.system_admin_api_key:
        entries.append(
            (
                settings.system_admin_api_key,
                ActorRole.SYSTEM_ADMIN,
                "system-admin",
                frozenset({"calls:write", "calls:read", "audit:read", "jobs:read", "jobs:retry"}),
            )
        )
    return entries


def require_api_key(
    api_key: Annotated[str | None, Security(_api_key_header)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    """Validate X-API-Key against configured role keys using constant-time comparison."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )

    for configured_key, role, subject, scopes in _role_key_table(settings):
        if hmac.compare_digest(api_key, configured_key):
            return AuthContext(subject=subject, role=role, scopes=scopes)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key.",
    )


def require_roles(*allowed_roles: ActorRole):
    """Dependency factory enforcing least-privilege role-based access control."""

    def _check_role(auth: Annotated[AuthContext, Depends(require_api_key)]) -> AuthContext:
        if allowed_roles and auth.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions.",
            )
        return auth

    return _check_role
