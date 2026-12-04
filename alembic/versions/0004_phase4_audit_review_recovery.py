"""Phase 4 schema: review workflow, direct audit target refs, job recovery, & indexes.

Revision ID: 0004_phase4_audit_review_recovery
Revises: 0003_phase3_evaluation
Create Date: 2026-12-04 00:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0004_phase4_audit_review_recovery"
down_revision: str | None = "0003_phase3_evaluation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _drop_legacy_review_violation_uniqueness() -> None:
    """Safely drop any legacy unique constraint/index on review_decisions(violation_id)."""
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    inspector = sa.inspect(bind)
    for uq in inspector.get_unique_constraints("review_decisions"):
        if uq.get("column_names") == ["violation_id"] and uq.get("name"):
            op.drop_constraint(uq["name"], "review_decisions", type_="unique")
    for idx in inspector.get_indexes("review_decisions"):
        if idx.get("unique") and idx.get("column_names") == ["violation_id"] and idx.get("name"):
            op.drop_index(idx["name"], table_name="review_decisions")
            op.create_index(
                op.f("ix_review_decisions_violation_id"),
                "review_decisions",
                ["violation_id"],
                unique=False,
            )


def upgrade() -> None:
    # 1. Violations: explicit review_status + investigation queue indexes
    op.add_column(
        "violations",
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
    )
    op.create_index(
        op.f("ix_violations_review_status"),
        "violations",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        "ix_violations_review_status_created_at",
        "violations",
        ["review_status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_violations_severity_created_at",
        "violations",
        ["severity", "created_at"],
        unique=False,
    )

    # 2. Review decisions: remove any legacy violation_id uniqueness & add append-only chain
    _drop_legacy_review_violation_uniqueness()
    op.add_column(
        "review_decisions",
        sa.Column(
            "reviewer_role",
            sa.String(length=64),
            nullable=False,
            server_default="compliance_reviewer",
        ),
    )
    op.add_column(
        "review_decisions",
        sa.Column("sequence_number", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "review_decisions",
        sa.Column("previous_decision_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    with op.batch_alter_table("review_decisions") as batch_op:
        batch_op.create_foreign_key(
            op.f("fk_review_decisions_previous_decision_id_review_decisions"),
            "review_decisions",
            ["previous_decision_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_unique_constraint(
            "uq_review_decisions_violation_seq",
            ["violation_id", "sequence_number"],
        )
    op.create_index(
        "ix_review_decisions_violation_created",
        "review_decisions",
        ["violation_id", "created_at"],
        unique=False,
    )

    # 3. Processing jobs: retry metadata + recovery queue index
    op.add_column(
        "processing_jobs",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "processing_jobs",
        sa.Column("last_retried_by", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "processing_jobs",
        sa.Column("last_retried_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_processing_jobs_status_created_at",
        "processing_jobs",
        ["status", "created_at"],
        unique=False,
    )

    # 4. Audit logs: direct entity/violation/job traceability + chronological call index
    op.add_column(
        "audit_logs",
        sa.Column("violation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "audit_logs",
        sa.Column("processing_job_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "audit_logs",
        sa.Column("entity_type", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "audit_logs",
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.create_foreign_key(
            op.f("fk_audit_logs_violation_id_violations"),
            "violations",
            ["violation_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            op.f("fk_audit_logs_processing_job_id_processing_jobs"),
            "processing_jobs",
            ["processing_job_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index(
        op.f("ix_audit_logs_violation_id"),
        "audit_logs",
        ["violation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_audit_logs_processing_job_id"),
        "audit_logs",
        ["processing_job_id"],
        unique=False,
    )
    op.create_index(op.f("ix_audit_logs_entity_type"), "audit_logs", ["entity_type"], unique=False)
    op.create_index(op.f("ix_audit_logs_entity_id"), "audit_logs", ["entity_id"], unique=False)
    op.create_index(
        "ix_audit_logs_call_id_created_at",
        "audit_logs",
        ["call_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_call_id_created_at", table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_entity_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_entity_type"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_processing_job_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_violation_id"), table_name="audit_logs")
    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_audit_logs_processing_job_id_processing_jobs"),
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            op.f("fk_audit_logs_violation_id_violations"),
            type_="foreignkey",
        )
    op.drop_column("audit_logs", "entity_id")
    op.drop_column("audit_logs", "entity_type")
    op.drop_column("audit_logs", "processing_job_id")
    op.drop_column("audit_logs", "violation_id")

    op.drop_index("ix_processing_jobs_status_created_at", table_name="processing_jobs")
    op.drop_column("processing_jobs", "last_retried_at")
    op.drop_column("processing_jobs", "last_retried_by")
    op.drop_column("processing_jobs", "retry_count")

    op.drop_index("ix_review_decisions_violation_created", table_name="review_decisions")
    with op.batch_alter_table("review_decisions") as batch_op:
        batch_op.drop_constraint("uq_review_decisions_violation_seq", type_="unique")
        batch_op.drop_constraint(
            op.f("fk_review_decisions_previous_decision_id_review_decisions"),
            type_="foreignkey",
        )
    op.drop_column("review_decisions", "previous_decision_id")
    op.drop_column("review_decisions", "sequence_number")
    op.drop_column("review_decisions", "reviewer_role")

    op.drop_index("ix_violations_severity_created_at", table_name="violations")
    op.drop_index("ix_violations_review_status_created_at", table_name="violations")
    op.drop_index(op.f("ix_violations_review_status"), table_name="violations")
    op.drop_column("violations", "review_status")
