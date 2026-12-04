"""Read-only dashboard analytics and investigation endpoints."""

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from voiceguard.api.routes.health import get_postgres_checker, get_redis_checker
from voiceguard.core.config import Settings, get_settings
from voiceguard.core.security import AuthContext, require_roles
from voiceguard.db.redis import get_redis_client
from voiceguard.db.session import get_db
from voiceguard.models.enums import ActorRole, CallStatus, EvaluationOutcome, ReviewStatus, Severity
from voiceguard.schemas.dashboard import (
    BenchmarkReportsResponse,
    CallExplorerResponse,
    CallInvestigationResponse,
    DashboardOverviewResponse,
    SystemHealthResponse,
)
from voiceguard.services.dashboard import (
    get_benchmark_reports,
    get_call_investigation,
    get_overview,
    get_system_health,
    list_calls_explorer,
)

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])

_AllDashboardReaders = Annotated[
    AuthContext,
    Depends(
        require_roles(
            ActorRole.COMPLIANCE_REVIEWER,
            ActorRole.COMPLIANCE_ADMIN,
            ActorRole.SYSTEM_ADMIN,
        )
    ),
]


@router.get("/overview", response_model=DashboardOverviewResponse, status_code=status.HTTP_200_OK)
def dashboard_overview(
    _auth: _AllDashboardReaders,
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> DashboardOverviewResponse:
    """Return SQL-aggregated overview metrics and violation trends."""
    return get_overview(session=db, date_from=date_from, date_to=date_to)


@router.get("/calls", response_model=CallExplorerResponse, status_code=status.HTTP_200_OK)
def dashboard_calls(
    _auth: _AllDashboardReaders,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    agent_id: Annotated[str | None, Query()] = None,
    policy_key: Annotated[str | None, Query()] = None,
    severity: Annotated[Severity | None, Query()] = None,
    call_status: Annotated[CallStatus | None, Query(alias="status")] = None,
    aggregate_outcome: Annotated[EvaluationOutcome | None, Query()] = None,
    review_status: Annotated[ReviewStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CallExplorerResponse:
    """Return paginated Call Explorer rows without full transcript payloads."""
    return list_calls_explorer(
        session=db,
        search=search,
        date_from=date_from,
        date_to=date_to,
        agent_id=agent_id,
        policy_key=policy_key,
        severity=severity.value if severity else None,
        call_status=call_status.value if call_status else None,
        aggregate_outcome=aggregate_outcome.value if aggregate_outcome else None,
        review_status=review_status.value if review_status else None,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/calls/{call_id}",
    response_model=CallInvestigationResponse,
    status_code=status.HTTP_200_OK,
)
def dashboard_call_detail(
    call_id: uuid.UUID,
    _auth: Annotated[
        AuthContext,
        Depends(require_roles(ActorRole.COMPLIANCE_REVIEWER, ActorRole.COMPLIANCE_ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> CallInvestigationResponse:
    """Return safe Call Investigation view for reviewers and compliance admins."""
    return get_call_investigation(session=db, call_id=call_id)


@router.get(
    "/system-health",
    response_model=SystemHealthResponse,
    status_code=status.HTTP_200_OK,
)
def dashboard_system_health(
    _auth: Annotated[
        AuthContext,
        Depends(require_roles(ActorRole.SYSTEM_ADMIN, ActorRole.COMPLIANCE_ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    pg_checker: Annotated[Callable[[], bool], Depends(get_postgres_checker)],
    redis_checker: Annotated[Callable[[], bool], Depends(get_redis_checker)],
) -> SystemHealthResponse:
    """Return honest operational health, queue depth, and persisted job latency."""
    return get_system_health(
        session=db,
        settings=settings,
        postgres_check=pg_checker,
        redis_check=redis_checker,
        redis_client_factory=get_redis_client,
    )


@router.get(
    "/benchmarks",
    response_model=BenchmarkReportsResponse,
    status_code=status.HTTP_200_OK,
)
def dashboard_benchmarks(
    _auth: _AllDashboardReaders,
    db: Annotated[Session, Depends(get_db)],
) -> BenchmarkReportsResponse:
    """Return persisted benchmark reports or honest empty state."""
    return get_benchmark_reports(session=db)
