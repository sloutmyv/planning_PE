"""Contraintes d'exclusion GiST sur les périodes d'affectations agent-poste et plan-poste.

Revision ID: 0008_affectations_exclusions
Revises: 0007_simplify_teams_postes
Create Date: 2026-12-22 20:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_affectations_exclusions"
down_revision: str | None = "0007_simplify_teams_postes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_user_period "
        "EXCLUDE USING gist (user_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_slot_period "
        "EXCLUDE USING gist (equipe_id WITH =, poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "ADD CONSTRAINT ex_aff_plan_poste_slot_period "
        "EXCLUDE USING gist (equipe_id WITH =, poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_plan_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_user_period"
    )
