"""Bloc 4.7 : est_heure_repos, suppression temps_pause, custom_group_id, Poste Vacant et GiST partiel.

Revision ID: 0012_bloc47_repos_vacant_groups
Revises: 0011_plan_journalier_pause
Create Date: 2026-12-23 05:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012_bloc47_repos_vacant_groups"
down_revision: str | None = "0011_plan_journalier_pause"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. shift_types.est_heure_repos
    op.add_column(
        "shift_types",
        sa.Column(
            "est_heure_repos",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        """
        UPDATE shift_types
        SET est_heure_repos = true
        WHERE code IN (
            'CP', 'JF', 'RC', 'AI', 'M', 'AS', 'AD', 'NS', 'CPP', 'CS', 'G', 'PV',
            'REPOS', 'FERIE', 'CP_PREV', 'MALADIE', 'ABS_INJ', 'GREVE', 'VACANT',
            'AS_SITE', 'AS_DOM', 'NUIT_SUP'
        )
        """
    )

    # 2. plans_roulement.temps_pause
    op.execute(
        "ALTER TABLE plans_roulement DROP CONSTRAINT IF EXISTS ck_plans_roulement_temps_pause_non_negative"
    )
    op.execute(
        "ALTER TABLE plans_roulement DROP CONSTRAINT IF EXISTS temps_pause_non_negative"
    )
    op.drop_column("plans_roulement", "temps_pause")

    # 3. assignments.custom_group_id
    op.add_column(
        "assignments",
        sa.Column("custom_group_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_assignments_custom_group_id",
        "assignments",
        ["custom_group_id"],
        unique=False,
    )

    # 4. users.is_vacant_placeholder + seed idempotent Poste Vacant
    op.add_column(
        "users",
        sa.Column(
            "is_vacant_placeholder",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        """
        INSERT INTO users (
            matricule, nom, prenom, email, role, statut, type_agent,
            is_local_account, is_active, is_vacant_placeholder,
            created_at, updated_at
        )
        VALUES (
            'POSTE_VACANT', 'Vacant', 'Poste', NULL, 'agent', 'executant', 'enercal',
            false, true, true, NOW(), NOW()
        )
        ON CONFLICT (matricule) DO UPDATE SET is_vacant_placeholder = true
        """
    )

    # 5. affectations_agent_poste.allow_multi_poste + contrainte GiST partielle
    op.add_column(
        "affectations_agent_poste",
        sa.Column(
            "allow_multi_poste",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_user_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_user_period "
        "EXCLUDE USING gist (user_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&) "
        "WHERE (NOT allow_multi_poste)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE affectations_agent_poste DROP CONSTRAINT IF EXISTS ex_aff_agent_poste_user_period"
    )
    op.execute(
        "ALTER TABLE affectations_agent_poste "
        "ADD CONSTRAINT ex_aff_agent_poste_user_period "
        "EXCLUDE USING gist (user_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.drop_column("affectations_agent_poste", "allow_multi_poste")

    op.execute(
        """
        DELETE FROM users
        WHERE matricule = 'POSTE_VACANT'
          AND is_vacant_placeholder = true
          AND NOT EXISTS (
              SELECT 1 FROM affectations_agent_poste a WHERE a.user_id = users.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM assignments g WHERE g.user_id = users.id
          )
        """
    )
    op.drop_column("users", "is_vacant_placeholder")

    op.drop_index("ix_assignments_custom_group_id", table_name="assignments")
    op.drop_column("assignments", "custom_group_id")

    op.add_column(
        "plans_roulement",
        sa.Column("temps_pause", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "temps_pause_non_negative",
        "plans_roulement",
        "temps_pause >= 0",
    )

    op.drop_column("shift_types", "est_heure_repos")
