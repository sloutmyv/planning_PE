"""Multi-instances d'un même poste par équipe et indicateur appliquer_jours_feries.

Revision ID: 0018_ep_multi_and_jf_flag
Revises: 0017_trajet_hierarchy_horaires
Create Date: 2026-12-27 21:40:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018_ep_multi_and_jf_flag"
down_revision: str | None = "0017_trajet_hierarchy_horaires"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Indicateur appliquer_jours_feries sur equipe_postes
    op.add_column(
        "equipe_postes",
        sa.Column(
            "appliquer_jours_feries",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # Backfill : activer la case pour les postes qui avaient au moins un jour férié lié
    op.execute(
        "UPDATE equipe_postes "
        "SET appliquer_jours_feries = true "
        "WHERE id IN (SELECT DISTINCT equipe_poste_id FROM equipe_poste_jours_feries)"
    )

    # 2. Autoriser plusieurs instances du même poste dans une même équipe
    op.drop_constraint(
        "uq_equipe_postes_equipe_poste",
        "equipe_postes",
        type_="unique",
    )

    # 3. Ajouter equipe_poste_id sur affectations_agent_poste
    op.add_column(
        "affectations_agent_poste",
        sa.Column("equipe_poste_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_affectations_agent_poste_equipe_poste_id_equipe_postes",
        "affectations_agent_poste",
        "equipe_postes",
        ["equipe_poste_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # Backfill défensif : créer les couples manquants éventuels puis associer
    op.execute(
        "INSERT INTO equipe_postes (equipe_id, poste_id, ordre, appliquer_jours_feries, created_at, updated_at) "
        "SELECT DISTINCT a.equipe_id, a.poste_id, 10, false, NOW(), NOW() "
        "FROM affectations_agent_poste a "
        "WHERE NOT EXISTS ("
        "    SELECT 1 FROM equipe_postes ep "
        "    WHERE ep.equipe_id = a.equipe_id AND ep.poste_id = a.poste_id"
        ")"
    )
    op.execute(
        "UPDATE affectations_agent_poste a "
        "SET equipe_poste_id = ep.id "
        "FROM equipe_postes ep "
        "WHERE ep.equipe_id = a.equipe_id AND ep.poste_id = a.poste_id"
    )
    op.alter_column(
        "affectations_agent_poste",
        "equipe_poste_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_index(
        "ix_affectations_agent_poste_equipe_poste_id",
        "affectations_agent_poste",
        ["equipe_poste_id"],
        unique=False,
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_slot_period "
        "EXCLUDE USING gist (equipe_poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )

    # 4. Ajouter equipe_poste_id sur affectations_plan_poste
    op.add_column(
        "affectations_plan_poste",
        sa.Column("equipe_poste_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_affectations_plan_poste_equipe_poste_id_equipe_postes",
        "affectations_plan_poste",
        "equipe_postes",
        ["equipe_poste_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute(
        "INSERT INTO equipe_postes (equipe_id, poste_id, ordre, appliquer_jours_feries, created_at, updated_at) "
        "SELECT DISTINCT a.equipe_id, a.poste_id, 10, false, NOW(), NOW() "
        "FROM affectations_plan_poste a "
        "WHERE NOT EXISTS ("
        "    SELECT 1 FROM equipe_postes ep "
        "    WHERE ep.equipe_id = a.equipe_id AND ep.poste_id = a.poste_id"
        ")"
    )
    op.execute(
        "UPDATE affectations_plan_poste a "
        "SET equipe_poste_id = ep.id "
        "FROM equipe_postes ep "
        "WHERE ep.equipe_id = a.equipe_id AND ep.poste_id = a.poste_id"
    )
    op.alter_column(
        "affectations_plan_poste",
        "equipe_poste_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_index(
        "ix_affectations_plan_poste_equipe_poste_id",
        "affectations_plan_poste",
        ["equipe_poste_id"],
        unique=False,
    )
    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_plan_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "ADD CONSTRAINT ex_aff_plan_poste_slot_period "
        "EXCLUDE USING gist (equipe_poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )

    # 5. Ajouter equipe_poste_id (nullable) sur assignments
    op.add_column(
        "assignments",
        sa.Column("equipe_poste_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_assignments_equipe_poste_id_equipe_postes",
        "assignments",
        "equipe_postes",
        ["equipe_poste_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_assignments_equipe_poste_id",
        "assignments",
        ["equipe_poste_id"],
        unique=False,
    )
    op.execute(
        "UPDATE assignments a "
        "SET equipe_poste_id = ep.id "
        "FROM equipe_postes ep "
        "WHERE a.equipe_id = ep.equipe_id AND a.poste_id = ep.poste_id"
    )

    # 6. Créer de façon idempotente le type d'horaire FERIE s'il n'existe pas encore
    op.execute(
        "INSERT INTO shift_types "
        "(code, nom, couleur, utilisable_dans_roulement, est_heure_repos, created_at, updated_at) "
        "SELECT 'FERIE', 'Jour férié', '#9CA3AF', false, true, NOW(), NOW() "
        "WHERE NOT EXISTS (SELECT 1 FROM shift_types WHERE code = 'FERIE')"
    )


def downgrade() -> None:
    op.drop_index("ix_assignments_equipe_poste_id", table_name="assignments")
    op.drop_constraint(
        "fk_assignments_equipe_poste_id_equipe_postes",
        "assignments",
        type_="foreignkey",
    )
    op.drop_column("assignments", "equipe_poste_id")

    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_plan_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_plan_poste "
        "ADD CONSTRAINT ex_aff_plan_poste_slot_period "
        "EXCLUDE USING gist (equipe_id WITH =, poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.drop_index(
        "ix_affectations_plan_poste_equipe_poste_id",
        table_name="affectations_plan_poste",
    )
    op.drop_constraint(
        "fk_affectations_plan_poste_equipe_poste_id_equipe_postes",
        "affectations_plan_poste",
        type_="foreignkey",
    )
    op.drop_column("affectations_plan_poste", "equipe_poste_id")

    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_slot_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_slot_period "
        "EXCLUDE USING gist (equipe_id WITH =, poste_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.drop_index(
        "ix_affectations_agent_poste_equipe_poste_id",
        table_name="affectations_agent_poste",
    )
    op.drop_constraint(
        "fk_affectations_agent_poste_equipe_poste_id_equipe_postes",
        "affectations_agent_poste",
        type_="foreignkey",
    )
    op.drop_column("affectations_agent_poste", "equipe_poste_id")

    op.create_unique_constraint(
        "uq_equipe_postes_equipe_poste",
        "equipe_postes",
        ["equipe_id", "poste_id"],
    )
    op.drop_column("equipe_postes", "appliquer_jours_feries")
