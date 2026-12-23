"""Référentiels Transport (arrêts navette, trajets, affectations agent-arrêt, config).

Revision ID: 0014_transport_referentiels
Revises: 0013_assignment_description
Create Date: 2026-12-23 22:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014_transport_referentiels"
down_revision: str | None = "0013_assignment_description"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "arrets_navette",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("adresse", sa.Text(), nullable=True),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column(
            "actif",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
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
            ["service_id"],
            ["services.id"],
            name="fk_arrets_navette_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_arrets_navette"),
        sa.UniqueConstraint(
            "service_id",
            "nom",
            name="uq_arrets_navette_service_nom",
        ),
    )
    op.create_index(
        "ix_arrets_navette_service_id",
        "arrets_navette",
        ["service_id"],
        unique=False,
    )

    op.create_table(
        "trajets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column(
            "direction",
            sa.Enum(
                "vers_centrale",
                "vers_domicile",
                name="directiontrajet",
                native_enum=False,
                length=20,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("arrets_ordonnes", sa.JSON(), nullable=False),
        sa.Column("heure_depart", sa.Time(), nullable=True),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column(
            "actif",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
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
            "direction IN ('vers_centrale', 'vers_domicile')",
            name="ck_trajets_direction_valid",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name="fk_trajets_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trajets"),
        sa.UniqueConstraint(
            "service_id",
            "nom",
            name="uq_trajets_service_nom",
        ),
    )
    op.create_index(
        "ix_trajets_service_id",
        "trajets",
        ["service_id"],
        unique=False,
    )

    op.create_table(
        "affectations_agent_arret",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("arret_navette_id", sa.Integer(), nullable=False),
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
            name="ck_affectations_agent_arret_date_range_valid",
        ),
        sa.ForeignKeyConstraint(
            ["arret_navette_id"],
            ["arrets_navette.id"],
            name="fk_affectations_agent_arret_arret_navette_id_arrets_navette",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_affectations_agent_arret_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_affectations_agent_arret"),
    )
    op.create_index(
        "ix_affectations_agent_arret_user_id",
        "affectations_agent_arret",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_agent_arret_arret_navette_id",
        "affectations_agent_arret",
        ["arret_navette_id"],
        unique=False,
    )
    op.execute(
        "ALTER TABLE affectations_agent_arret "
        "ADD CONSTRAINT ex_aff_agent_arret_user_period "
        "EXCLUDE USING gist (user_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )

    op.create_table(
        "transport_configs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("email_transporteur", sa.String(length=255), nullable=True),
        sa.Column("email_interne", sa.String(length=255), nullable=True),
        sa.Column(
            "actif",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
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
            ["service_id"],
            ["services.id"],
            name="fk_transport_configs_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_transport_configs"),
        sa.UniqueConstraint(
            "service_id",
            name="uq_transport_configs_service_id",
        ),
    )


def downgrade() -> None:
    op.drop_table("transport_configs")
    op.drop_index(
        "ix_affectations_agent_arret_arret_navette_id",
        table_name="affectations_agent_arret",
    )
    op.drop_index(
        "ix_affectations_agent_arret_user_id",
        table_name="affectations_agent_arret",
    )
    op.drop_table("affectations_agent_arret")
    op.drop_index("ix_trajets_service_id", table_name="trajets")
    op.drop_table("trajets")
    op.drop_index("ix_arrets_navette_service_id", table_name="arrets_navette")
    op.drop_table("arrets_navette")
