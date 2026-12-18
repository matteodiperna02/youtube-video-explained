"""Log of every analysis and every LLM call (TODO item 1).

Revision ID: 7d4e2b9c1a6f
Revises: 5c1f0e2a7b3d
Create Date: 2026-12-18 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "7d4e2b9c1a6f"
down_revision: str | Sequence[str] | None = "5c1f0e2a7b3d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
Timestamp = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
LongText = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mysql")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.CHAR(length=36), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("user_id", BigIntPK, nullable=True),
        sa.Column("job_id", sa.CHAR(length=36), nullable=True),
        sa.Column("youtube_id", sa.CHAR(length=11), nullable=True),
        sa.Column("video_title", sa.String(length=500), nullable=True),
        sa.Column("video_duration_seconds", sa.Integer(), nullable=True),
        sa.Column("language", sa.CHAR(length=2), nullable=False),
        sa.Column("prompt_version", sa.String(length=16), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("reasoning_effort", sa.String(length=16), nullable=True),
        sa.Column("app_version", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("path", sa.String(length=16), nullable=True),
        sa.Column("chunks", sa.Integer(), nullable=True),
        sa.Column("report_id", BigIntPK, nullable=True),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("started_at", Timestamp, nullable=False),
        sa.Column("finished_at", Timestamp, nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_jobs.id"],
            name=op.f("fk_analysis_runs_job_id_analysis_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_analysis_runs_report_id_reports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_analysis_runs_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_runs")),
    )
    op.create_index(op.f("ix_analysis_runs_job_id"), "analysis_runs", ["job_id"], unique=False)
    op.create_index(
        op.f("ix_analysis_runs_report_id"), "analysis_runs", ["report_id"], unique=False
    )
    # Analytics (TODO item 5): a user's runs by date. Also serves the user_id FK.
    op.create_index(
        "ix_analysis_runs_user_id_started_at",
        "analysis_runs",
        ["user_id", "started_at"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_runs_youtube_id_language",
        "analysis_runs",
        ["youtube_id", "language"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_runs_status_started_at",
        "analysis_runs",
        ["status", "started_at"],
        unique=False,
    )

    op.create_table(
        "llm_calls",
        sa.Column("id", BigIntPK, autoincrement=True, nullable=False),
        sa.Column("run_id", sa.CHAR(length=36), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("step", sa.String(length=32), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("response_model", sa.String(length=64), nullable=True),
        sa.Column("reasoning_effort", sa.String(length=16), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("output_schema", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("response_id", sa.String(length=128), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("cached_input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("reasoning_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("started_at", Timestamp, nullable=False),
        sa.Column("finished_at", Timestamp, nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_llm_calls_run_id_analysis_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_calls")),
    )
    # The calls of a run in order. Also serves the run_id FK.
    op.create_index("ix_llm_calls_run_id_seq", "llm_calls", ["run_id", "seq"], unique=False)
    op.create_index(op.f("ix_llm_calls_started_at"), "llm_calls", ["started_at"], unique=False)

    op.create_table(
        "llm_call_payloads",
        sa.Column("call_id", BigIntPK, autoincrement=False, nullable=False),
        sa.Column("system_prompt", LongText, nullable=True),
        sa.Column("user_prompt", LongText, nullable=False),
        sa.Column("response_text", LongText, nullable=True),
        sa.Column("created_at", Timestamp, nullable=False),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["llm_calls.id"],
            name=op.f("fk_llm_call_payloads_call_id_llm_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("call_id", name=op.f("pk_llm_call_payloads")),
    )
    # Retention: payloads older than LLM_LOG_PAYLOAD_DAYS.
    op.create_index(
        op.f("ix_llm_call_payloads_created_at"),
        "llm_call_payloads",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema.

    Only DROP TABLE, children first: the indexes go with the tables (see the
    analysis_jobs migration about MySQL error 1553).
    """
    op.drop_table("llm_call_payloads")
    op.drop_table("llm_calls")
    op.drop_table("analysis_runs")
