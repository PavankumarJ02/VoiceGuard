"""Phase 6 schema: transcript provider metadata and benchmark_runs persistence.

Revision ID: 0006_phase6_transcription_benchmarks
Revises: 0005_phase5_dashboard_indexes
Create Date: 2026-12-04 01:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_phase6_transcription_benchmarks"
down_revision: str | None = "0005_phase5_dashboard_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("transcripts", sa.Column("provider_name", sa.String(length=64), nullable=True))
    op.add_column("transcripts", sa.Column("model_name", sa.String(length=128), nullable=True))

    op.create_table(
        "benchmark_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_key", sa.String(length=255), nullable=False),
        sa.Column("dataset_name", sa.String(length=128), nullable=False),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("dataset_hash", sa.String(length=64), nullable=False),
        sa.Column("config_hash", sa.String(length=64), nullable=False),
        sa.Column("metric_methodology", sa.String(length=128), nullable=False),
        sa.Column("workload_size", sa.Integer(), nullable=False),
        sa.Column(
            "provider_config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("used_mock_providers", sa.Boolean(), nullable=False),
        sa.Column("p50_latency_ms", sa.Float(), nullable=True),
        sa.Column("p95_latency_ms", sa.Float(), nullable=True),
        sa.Column("p99_latency_ms", sa.Float(), nullable=True),
        sa.Column("avg_latency_ms", sa.Float(), nullable=True),
        sa.Column("throughput_rps", sa.Float(), nullable=True),
        sa.Column("queue_wait_ms", sa.Float(), nullable=True),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("error_rate", sa.Float(), nullable=False),
        sa.Column("tp", sa.Integer(), nullable=False),
        sa.Column("fp", sa.Integer(), nullable=False),
        sa.Column("tn", sa.Integer(), nullable=False),
        sa.Column("fn", sa.Integer(), nullable=False),
        sa.Column("precision", sa.Float(), nullable=True),
        sa.Column("recall", sa.Float(), nullable=True),
        sa.Column("f1_score", sa.Float(), nullable=True),
        sa.Column(
            "deterministic_metrics_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "llm_metrics_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "system_metrics_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_runs")),
    )
    op.create_index(
        op.f("ix_benchmark_runs_created_at"),
        "benchmark_runs",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_benchmark_runs_dataset_name"),
        "benchmark_runs",
        ["dataset_name"],
        unique=False,
    )
    op.create_index(
        op.f("ix_benchmark_runs_run_key"),
        "benchmark_runs",
        ["run_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_benchmark_runs_run_key"), table_name="benchmark_runs")
    op.drop_index(op.f("ix_benchmark_runs_dataset_name"), table_name="benchmark_runs")
    op.drop_index(op.f("ix_benchmark_runs_created_at"), table_name="benchmark_runs")
    op.drop_table("benchmark_runs")

    op.drop_column("transcripts", "model_name")
    op.drop_column("transcripts", "provider_name")
