"""Phase 2 ingestion schema: call metadata, transcript hash, audio_assets, processing_jobs.

Revision ID: 0002_phase2_ingestion
Revises: 0001_initial_foundation
Create Date: 2026-12-04 00:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_phase2_ingestion"
down_revision: str | None = "0001_initial_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("agent_id", sa.String(length=128), nullable=False))
    op.add_column(
        "calls",
        sa.Column("conversation_timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column(
        "calls",
        sa.Column("customer_reference", sa.String(length=128), nullable=True),
    )
    op.add_column("calls", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.add_column("calls", sa.Column("language", sa.String(length=32), nullable=True))
    op.add_column(
        "calls",
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column("calls", sa.Column("idempotency_key", sa.String(length=255), nullable=True))
    op.add_column(
        "calls",
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False, server_default=""),
    )
    op.create_index(op.f("ix_calls_agent_id"), "calls", ["agent_id"], unique=False)
    op.create_index(
        op.f("ix_calls_customer_reference"),
        "calls",
        ["customer_reference"],
        unique=False,
    )
    op.create_index(op.f("ix_calls_idempotency_key"), "calls", ["idempotency_key"], unique=True)

    op.add_column("transcripts", sa.Column("content_hash", sa.String(length=64), nullable=False))
    op.create_index(
        op.f("ix_transcripts_content_hash"),
        "transcripts",
        ["content_hash"],
        unique=False,
    )

    op.create_table(
        "audio_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_backend", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("media_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["calls.id"],
            name=op.f("fk_audio_assets_call_id_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_assets")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_audio_assets_storage_key")),
    )
    op.create_index(op.f("ix_audio_assets_call_id"), "audio_assets", ["call_id"], unique=True)
    op.create_index(
        op.f("ix_audio_assets_checksum_sha256"),
        "audio_assets",
        ["checksum_sha256"],
        unique=False,
    )

    op.create_table(
        "processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("queue_task_id", sa.String(length=255), nullable=True),
        sa.Column("error_code", sa.String(length=128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["calls.id"],
            name=op.f("fk_processing_jobs_call_id_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processing_jobs")),
    )
    op.create_index(
        op.f("ix_processing_jobs_call_id"),
        "processing_jobs",
        ["call_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_idempotency_key"),
        "processing_jobs",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index(
        op.f("ix_processing_jobs_job_type"),
        "processing_jobs",
        ["job_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_status"),
        "processing_jobs",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_processing_jobs_status"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_job_type"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_idempotency_key"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_call_id"), table_name="processing_jobs")
    op.drop_table("processing_jobs")

    op.drop_index(op.f("ix_audio_assets_checksum_sha256"), table_name="audio_assets")
    op.drop_index(op.f("ix_audio_assets_call_id"), table_name="audio_assets")
    op.drop_table("audio_assets")

    op.drop_index(op.f("ix_transcripts_content_hash"), table_name="transcripts")
    op.drop_column("transcripts", "content_hash")

    op.drop_index(op.f("ix_calls_idempotency_key"), table_name="calls")
    op.drop_index(op.f("ix_calls_customer_reference"), table_name="calls")
    op.drop_index(op.f("ix_calls_agent_id"), table_name="calls")
    op.drop_column("calls", "request_fingerprint")
    op.drop_column("calls", "idempotency_key")
    op.drop_column("calls", "metadata_json")
    op.drop_column("calls", "language")
    op.drop_column("calls", "duration_seconds")
    op.drop_column("calls", "customer_reference")
    op.drop_column("calls", "conversation_timestamp")
    op.drop_column("calls", "agent_id")
