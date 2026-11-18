"""Persist user-specific dashboard KPI selections.

Revision ID: 20261117_03
Revises: 20261117_02
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261117_03"
down_revision: str | None = "20261117_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_dashboard_preferences",
        sa.Column(
            "user_id",
            sa.String(length=16),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("kpi_ids", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("user_dashboard_preferences")
