"""Phase 3 safety evaluation schema: call aggregate outcome, evaluator & violation fields.

Revision ID: 0003_phase3_evaluation
Revises: 0002_phase2_ingestion
Create Date: 2026-12-04 00:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_phase3_evaluation"
down_revision: str | None = "0002_phase2_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("aggregate_outcome", sa.String(length=64), nullable=True))
    op.create_index(
        op.f("ix_calls_aggregate_outcome"),
        "calls",
        ["aggregate_outcome"],
        unique=False,
    )

    op.add_column(
        "evaluations",
        sa.Column("transcript_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("evaluations", sa.Column("llm_provider", sa.String(length=64), nullable=True))
    op.add_column("evaluations", sa.Column("llm_model", sa.String(length=128), nullable=True))
    op.add_column("evaluations", sa.Column("prompt_version", sa.String(length=64), nullable=True))
    op.add_column(
        "evaluations",
        sa.Column(
            "deterministic_result_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "evaluations",
        sa.Column(
            "llm_result_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column("evaluations", sa.Column("reconciliation_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_evaluations_transcript_id_transcripts"),
        "evaluations",
        "transcripts",
        ["transcript_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_evaluations_outcome"), "evaluations", ["outcome"], unique=False)
    op.create_index(
        op.f("ix_evaluations_transcript_id"),
        "evaluations",
        ["transcript_id"],
        unique=False,
    )

    op.add_column(
        "violations",
        sa.Column("rule_id", sa.String(length=128), nullable=False, server_default=""),
    )
    op.add_column(
        "violations",
        sa.Column(
            "detection_method",
            sa.String(length=32),
            nullable=False,
            server_default="deterministic",
        ),
    )
    op.add_column("violations", sa.Column("confidence", sa.Float(), nullable=True))
    op.add_column(
        "violations",
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        op.f("ix_violations_detection_method"),
        "violations",
        ["detection_method"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_violations_detection_method"), table_name="violations")
    op.drop_column("violations", "requires_review")
    op.drop_column("violations", "confidence")
    op.drop_column("violations", "detection_method")
    op.drop_column("violations", "rule_id")

    op.drop_index(op.f("ix_evaluations_transcript_id"), table_name="evaluations")
    op.drop_index(op.f("ix_evaluations_outcome"), table_name="evaluations")
    op.drop_constraint(
        op.f("fk_evaluations_transcript_id_transcripts"),
        "evaluations",
        type_="foreignkey",
    )
    op.drop_column("evaluations", "reconciliation_reason")
    op.drop_column("evaluations", "llm_result_json")
    op.drop_column("evaluations", "deterministic_result_json")
    op.drop_column("evaluations", "prompt_version")
    op.drop_column("evaluations", "llm_model")
    op.drop_column("evaluations", "llm_provider")
    op.drop_column("evaluations", "transcript_id")

    op.drop_index(op.f("ix_calls_aggregate_outcome"), table_name="calls")
    op.drop_column("calls", "aggregate_outcome")
