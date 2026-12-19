"""Projects and per-user video names (TODO item 7).

Revision ID: 3b8f6d2e9a41
Revises: 7d4e2b9c1a6f
Create Date: 2026-12-19 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "3b8f6d2e9a41"
down_revision: str | Sequence[str] | None = "7d4e2b9c1a6f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TIMESTAMP = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "projects",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("user_id", BIGINT, nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("created_at", TIMESTAMP, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_projects_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("user_id", "name", name=op.f("uq_projects_user_id_name")),
    )
    with op.batch_alter_table("user_reports") as batch:
        batch.add_column(sa.Column("custom_title", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("project_id", BIGINT, nullable=True))
        batch.create_index(batch.f("ix_user_reports_project_id"), ["project_id"])
        batch.create_foreign_key(
            batch.f("fk_user_reports_project_id_projects"),
            "projects",
            ["project_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("user_reports") as batch:
        batch.drop_constraint(batch.f("fk_user_reports_project_id_projects"), type_="foreignkey")
        batch.drop_index(batch.f("ix_user_reports_project_id"))
        batch.drop_column("project_id")
        batch.drop_column("custom_title")
    op.drop_table("projects")
