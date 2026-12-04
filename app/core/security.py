"""API-key authentication and role/scope-ready authorization dependencies."""

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings
from app.models.enums import ActorRole

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated caller context prepared for future RBAC/scope checks."""

    subject: str
    role: ActorRole
    scopes: frozenset[str]


def require_api_key(
    api_key: Annotated[str | None, Security(_api_key_header)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    """Validate X-API-Key using constant-time comparison without logging the key."""
    if not api_key or not hmac.compare_digest(api_key, settings.api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
    return AuthContext(
        subject="api-key-client",
        role=ActorRole.INGESTION_CLIENT,
        scopes=frozenset({"calls:write", "calls:read"}),
    )


def require_roles(*allowed_roles: ActorRole):
    """Dependency factory for future role-based access control."""

    def _check_role(auth: Annotated[AuthContext, Depends(require_api_key)]) -> AuthContext:
        if allowed_roles and auth.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions.",
            )
        return auth

    return _check_role
