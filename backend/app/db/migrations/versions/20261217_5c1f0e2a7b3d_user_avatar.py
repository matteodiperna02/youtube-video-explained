"""Profile picture of the users (UI review after Phase 7).

Revision ID: 5c1f0e2a7b3d
Revises: 9eebcf9085e6
Create Date: 2026-12-17 21:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c1f0e2a7b3d"
down_revision: str | Sequence[str] | None = "9eebcf9085e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("avatar_file", sa.String(length=64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "avatar_file")
