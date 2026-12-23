"""Ajoute pause_debut et pause_fin sur plans_roulement_journalier.

Revision ID: 0011_plan_journalier_pause
Revises: 0010_assignments_multi_slot
Create Date: 2026-12-23 04:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_plan_journalier_pause"
down_revision: str | None = "0010_assignments_multi_slot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plans_roulement_journalier",
        sa.Column("pause_debut", sa.Time(), nullable=True),
    )
    op.add_column(
        "plans_roulement_journalier",
        sa.Column("pause_fin", sa.Time(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("plans_roulement_journalier", "pause_fin")
    op.drop_column("plans_roulement_journalier", "pause_debut")
