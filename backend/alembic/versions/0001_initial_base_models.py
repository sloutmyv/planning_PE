"""Initial base models: sites, departements, teams, postes, users, shift_types.

Revision ID: 0001_initial_base_models
Revises:
Create Date: 2026-12-21 05:20:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial_base_models"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("fuseau_horaire", sa.String(length=64), nullable=False),
        sa.Column("adresse", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_sites"),
    )
    op.create_index("ix_sites_code", "sites", ["code"], unique=True)

    op.create_table(
        "departements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("site_id", sa.Integer(), nullable=False),
        sa.Column("couleur", sa.String(length=7), nullable=True),
        sa.Column("date_cloture", sa.Date(), nullable=True),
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
            ["site_id"],
            ["sites.id"],
            name="fk_departements_site_id_sites",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_departements"),
        sa.UniqueConstraint("site_id", "code", name="uq_departements_site_code"),
    )
    op.create_index("ix_departements_code", "departements", ["code"], unique=False)
    op.create_index(
        "ix_departements_site_id", "departements", ["site_id"], unique=False
    )

    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("departement_id", sa.Integer(), nullable=False),
        sa.Column("couleur", sa.String(length=7), nullable=True),
        sa.Column("date_cloture", sa.Date(), nullable=True),
        sa.Column("manager_id", sa.Integer(), nullable=True),
        sa.Column("effectif_cible", sa.Integer(), nullable=True),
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
            ["departement_id"],
            ["departements.id"],
            name="fk_teams_departement_id_departements",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_teams"),
        sa.UniqueConstraint(
            "departement_id", "code", name="uq_teams_departement_code"
        ),
    )
    op.create_index("ix_teams_code", "teams", ["code"], unique=False)
    op.create_index(
        "ix_teams_departement_id", "teams", ["departement_id"], unique=False
    )
    op.create_index("ix_teams_manager_id", "teams", ["manager_id"], unique=False)

    op.create_table(
        "postes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("couleur", sa.String(length=7), nullable=True),
        sa.Column("date_cloture", sa.Date(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_postes"),
    )
    op.create_index("ix_postes_code", "postes", ["code"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("matricule", sa.String(length=50), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("prenom", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "admin",
                "manager",
                "cadre",
                "user",
                name="userrole",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "statut",
            sa.Enum(
                "encadrant",
                "maitrise",
                "executant",
                name="userstatut",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "type_agent",
            sa.Enum(
                "enercal",
                "externe",
                name="typeagent",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("manager", sa.Boolean(), nullable=False),
        sa.Column("cadre", sa.Boolean(), nullable=False),
        sa.Column(
            "acces_planning",
            sa.Enum(
                "lecture_seul",
                "ecriture_equipe",
                "ecriture_tout",
                name="accesplanning",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("eligible_derogation_60h", sa.Boolean(), nullable=False),
        sa.Column("quotite", sa.Integer(), nullable=False),
        sa.Column("contrat_heures", sa.Integer(), nullable=False),
        sa.Column("is_cadre_astreinte", sa.Boolean(), nullable=False),
        sa.Column("is_chef_centrale", sa.Boolean(), nullable=False),
        sa.Column("is_delegataire_chef", sa.Boolean(), nullable=False),
        sa.Column("is_top5", sa.Boolean(), nullable=False),
        sa.Column("date_depart", sa.Date(), nullable=True),
        sa.Column("photo_url", sa.String(length=500), nullable=True),
        sa.Column("telephone", sa.String(length=30), nullable=True),
        sa.Column("site_id", sa.Integer(), nullable=True),
        sa.Column("departement_id", sa.Integer(), nullable=True),
        sa.Column("equipe_id", sa.Integer(), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("is_local_account", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
            "quotite >= 1 AND quotite <= 100", name="ck_users_quotite_range"
        ),
        sa.CheckConstraint(
            "contrat_heures > 0", name="ck_users_contrat_heures_positive"
        ),
        sa.ForeignKeyConstraint(
            ["departement_id"],
            ["departements.id"],
            name="fk_users_departement_id_departements",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["equipe_id"],
            ["teams.id"],
            name="fk_users_equipe_id_teams",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["sites.id"],
            name="fk_users_site_id_sites",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index(
        "ix_users_departement_id", "users", ["departement_id"], unique=False
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_equipe_id", "users", ["equipe_id"], unique=False)
    op.create_index("ix_users_matricule", "users", ["matricule"], unique=True)
    op.create_index("ix_users_site_id", "users", ["site_id"], unique=False)

    op.create_table(
        "shift_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("couleur", sa.String(length=7), nullable=False),
        sa.Column("utilisable_dans_roulement", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_shift_types"),
    )
    op.create_index("ix_shift_types_code", "shift_types", ["code"], unique=True)

    op.create_foreign_key(
        "fk_teams_manager_id",
        "teams",
        "users",
        ["manager_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_teams_manager_id", "teams", type_="foreignkey")
    op.drop_index("ix_shift_types_code", table_name="shift_types")
    op.drop_table("shift_types")
    op.drop_index("ix_users_site_id", table_name="users")
    op.drop_index("ix_users_matricule", table_name="users")
    op.drop_index("ix_users_equipe_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_departement_id", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_postes_code", table_name="postes")
    op.drop_table("postes")
    op.drop_index("ix_teams_manager_id", table_name="teams")
    op.drop_index("ix_teams_departement_id", table_name="teams")
    op.drop_index("ix_teams_code", table_name="teams")
    op.drop_table("teams")
    op.drop_index("ix_departements_site_id", table_name="departements")
    op.drop_index("ix_departements_code", table_name="departements")
    op.drop_table("departements")
    op.drop_index("ix_sites_code", table_name="sites")
    op.drop_table("sites")
