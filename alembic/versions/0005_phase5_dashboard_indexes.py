"""Phase 5 dashboard indexes for date-range filtering and trend aggregation.

Revision ID: 0005_phase5_dashboard_indexes
Revises: 0004_phase4_audit_review_recovery
Create Date: 2026-12-04 01:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_phase5_dashboard_indexes"
down_revision: str | None = "0004_phase4_audit_review_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_calls_created_at", "calls", ["created_at"], unique=False)
    op.create_index("ix_violations_created_at", "violations", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_violations_created_at", table_name="violations")
    op.drop_index("ix_calls_created_at", table_name="calls")
