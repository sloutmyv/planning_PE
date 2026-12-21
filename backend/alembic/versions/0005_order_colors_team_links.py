"""Ordre d'affichage, suppression couleur Dept/Poste, AffectationPlanPoste, JourFerie, EquipePosteJourFerie.

Revision ID: 0005_order_colors_team_links
Revises: 0004_service_roles_links
Create Date: 2026-12-21 23:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_order_colors_team_links"
down_revision: str | None = "0004_service_roles_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. departements : -couleur, +ordre
    op.drop_column("departements", "couleur")
    op.add_column(
        "departements",
        sa.Column("ordre", sa.Integer(), nullable=False, server_default="10"),
    )
    op.execute(
        "ALTER TABLE departements "
        "ADD CONSTRAINT ck_departements_ordre_non_negative CHECK (ordre >= 0)"
    )

    # 2. teams : +ordre (garde couleur)
    op.add_column(
        "teams",
        sa.Column("ordre", sa.Integer(), nullable=False, server_default="10"),
    )
    op.execute(
        "ALTER TABLE teams "
        "ADD CONSTRAINT ck_teams_ordre_non_negative CHECK (ordre >= 0)"
    )

    # 3. postes : -couleur
    op.drop_column("postes", "couleur")

    # 4. equipe_postes : +ordre
    op.add_column(
        "equipe_postes",
        sa.Column("ordre", sa.Integer(), nullable=False, server_default="10"),
    )
    op.execute(
        "ALTER TABLE equipe_postes "
        "ADD CONSTRAINT ck_equipe_postes_ordre_non_negative CHECK (ordre >= 0)"
    )

    # 5. affectations_plan_poste
    op.create_table(
        "affectations_plan_poste",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("plan_roulement_id", sa.Integer(), nullable=False),
        sa.Column("poste_id", sa.Integer(), nullable=False),
        sa.Column("equipe_id", sa.Integer(), nullable=False),
        sa.Column("date_debut", sa.Date(), nullable=False),
        sa.Column("date_fin", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "date_fin IS NULL OR date_fin >= date_debut",
            name="ck_affectations_plan_poste_date_range_valid",
        ),
        sa.ForeignKeyConstraint(
            ["plan_roulement_id"],
            ["plans_roulement.id"],
            name="fk_affectations_plan_poste_plan_roulement_id_plans_roulement",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["poste_id"],
            ["postes.id"],
            name="fk_affectations_plan_poste_poste_id_postes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["equipe_id"],
            ["teams.id"],
            name="fk_affectations_plan_poste_equipe_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_affectations_plan_poste"),
    )
    op.create_index(
        "ix_affectations_plan_poste_plan_roulement_id",
        "affectations_plan_poste",
        ["plan_roulement_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_plan_poste_poste_id",
        "affectations_plan_poste",
        ["poste_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_plan_poste_equipe_id",
        "affectations_plan_poste",
        ["equipe_id"],
        unique=False,
    )

    # 6. jours_feries
    op.create_table(
        "jours_feries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "date_annuel",
                "chome_specifique",
                name="typejourferie",
                native_enum=False,
                length=32,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type IN ('date_annuel', 'chome_specifique')",
            name="ck_jours_feries_typejourferie",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name="fk_jours_feries_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_jours_feries"),
    )
    op.create_index("ix_jours_feries_date", "jours_feries", ["date"], unique=False)
    op.create_index(
        "ix_jours_feries_service_id", "jours_feries", ["service_id"], unique=False
    )

    # 7. equipe_poste_jours_feries
    op.create_table(
        "equipe_poste_jours_feries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("equipe_poste_id", sa.Integer(), nullable=False),
        sa.Column("jour_ferie_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["equipe_poste_id"],
            ["equipe_postes.id"],
            name="fk_equipe_poste_jours_feries_equipe_poste_id_equipe_postes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["jour_ferie_id"],
            ["jours_feries.id"],
            name="fk_equipe_poste_jours_feries_jour_ferie_id_jours_feries",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipe_poste_jours_feries"),
        sa.UniqueConstraint(
            "equipe_poste_id", "jour_ferie_id", name="uq_equipe_poste_jf"
        ),
    )
    op.create_index(
        "ix_equipe_poste_jours_feries_equipe_poste_id",
        "equipe_poste_jours_feries",
        ["equipe_poste_id"],
        unique=False,
    )
    op.create_index(
        "ix_equipe_poste_jours_feries_jour_ferie_id",
        "equipe_poste_jours_feries",
        ["jour_ferie_id"],
        unique=False,
    )


def downgrade() -> None:
    # 7. equipe_poste_jours_feries
    op.drop_index(
        "ix_equipe_poste_jours_feries_jour_ferie_id",
        table_name="equipe_poste_jours_feries",
    )
    op.drop_index(
        "ix_equipe_poste_jours_feries_equipe_poste_id",
        table_name="equipe_poste_jours_feries",
    )
    op.drop_table("equipe_poste_jours_feries")

    # 6. jours_feries
    op.drop_index("ix_jours_feries_service_id", table_name="jours_feries")
    op.drop_index("ix_jours_feries_date", table_name="jours_feries")
    op.drop_table("jours_feries")

    # 5. affectations_plan_poste
    op.drop_index(
        "ix_affectations_plan_poste_equipe_id",
        table_name="affectations_plan_poste",
    )
    op.drop_index(
        "ix_affectations_plan_poste_poste_id",
        table_name="affectations_plan_poste",
    )
    op.drop_index(
        "ix_affectations_plan_poste_plan_roulement_id",
        table_name="affectations_plan_poste",
    )
    op.drop_table("affectations_plan_poste")

    # 4. equipe_postes
    op.execute(
        "ALTER TABLE equipe_postes "
        "DROP CONSTRAINT IF EXISTS ck_equipe_postes_ordre_non_negative"
    )
    op.drop_column("equipe_postes", "ordre")

    # 3. postes
    op.add_column(
        "postes", sa.Column("couleur", sa.String(length=7), nullable=True)
    )

    # 2. teams
    op.execute(
        "ALTER TABLE teams DROP CONSTRAINT IF EXISTS ck_teams_ordre_non_negative"
    )
    op.drop_column("teams", "ordre")

    # 1. departements
    op.execute(
        "ALTER TABLE departements "
        "DROP CONSTRAINT IF EXISTS ck_departements_ordre_non_negative"
    )
    op.drop_column("departements", "ordre")
    op.add_column(
        "departements", sa.Column("couleur", sa.String(length=7), nullable=True)
    )
