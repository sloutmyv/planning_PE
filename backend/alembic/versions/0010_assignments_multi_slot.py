"""Autorise plusieurs créneaux par demi-journée sur la table assignments.

Revision ID: 0010_assignments_multi_slot
Revises: 0009_assignments_table
Create Date: 2026-12-23 01:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_assignments_multi_slot"
down_revision: str | None = "0009_assignments_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_assignments_user_date_demi", "assignments", type_="unique"
    )
    op.create_index(
        "ix_assignments_user_date_demi",
        "assignments",
        ["user_id", "date", "demi_journee"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_assignments_user_date_demi", table_name="assignments")
    op.create_unique_constraint(
        "uq_assignments_user_date_demi",
        "assignments",
        ["user_id", "date", "demi_journee"],
    )
