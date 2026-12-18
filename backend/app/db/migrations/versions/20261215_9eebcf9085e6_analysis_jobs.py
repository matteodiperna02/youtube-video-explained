"""Analysis jobs (Phase 6): web analyses run in the background and polled by the browser.

Revision ID: 9eebcf9085e6
Revises: 386a8b08dd4e
Create Date: 2026-12-15 21:02:44.257320

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "9eebcf9085e6"
down_revision: str | Sequence[str] | None = "386a8b08dd4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
Timestamp = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "analysis_jobs",
        sa.Column("id", sa.CHAR(length=36), nullable=False),
        sa.Column("user_id", BigIntPK, nullable=False),
        sa.Column("youtube_id", sa.CHAR(length=11), nullable=False),
        sa.Column("language", sa.CHAR(length=2), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("report_id", BigIntPK, nullable=True),
        sa.Column("created_at", Timestamp, nullable=False),
        sa.Column("updated_at", Timestamp, nullable=False),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_analysis_jobs_report_id_reports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_analysis_jobs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_jobs")),
    )
    op.create_index(
        op.f("ix_analysis_jobs_report_id"), "analysis_jobs", ["report_id"], unique=False
    )
    # Daily limit (RNF-7): the user's jobs of the last 24 hours. Also serves the user_id FK.
    op.create_index(
        "ix_analysis_jobs_user_id_created_at",
        "analysis_jobs",
        ["user_id", "created_at"],
        unique=False,
    )
    # Deduplication: an active job for the same video and language.
    op.create_index(
        "ix_analysis_jobs_youtube_id_language_status",
        "analysis_jobs",
        ["youtube_id", "language", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema.

    Only DROP TABLE: the indexes go with it. Dropping an index that a foreign key
    needs first fails on MySQL (error 1553), as in the initial migration.
    """
    op.drop_table("analysis_jobs")
