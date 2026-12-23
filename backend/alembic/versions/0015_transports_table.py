"""Table transports pour la génération et la gestion des trajets agents.

Revision ID: 0015_transports_table
Revises: 0014_transport_referentiels
Create Date: 2026-12-23 22:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_transports_table"
down_revision: str | None = "0014_transport_referentiels"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "aller",
                "retour",
                name="typetransport",
                native_enum=False,
                length=20,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("arret_navette_id", sa.Integer(), nullable=False),
        sa.Column("trajet_id", sa.Integer(), nullable=True),
        sa.Column(
            "statut",
            sa.Enum(
                "planifie",
                "confirme",
                "annule",
                name="transportstatut",
                native_enum=False,
                length=20,
                create_constraint=False,
            ),
            server_default="planifie",
            nullable=False,
        ),
        sa.Column("heure_estimee", sa.Time(), nullable=True),
        sa.Column(
            "is_manual",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column("commentaire", sa.Text(), nullable=True),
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
            "type IN ('aller', 'retour')",
            name="ck_transports_type_valid",
        ),
        sa.CheckConstraint(
            "statut IN ('planifie', 'confirme', 'annule')",
            name="ck_transports_statut_valid",
        ),
        sa.ForeignKeyConstraint(
            ["arret_navette_id"],
            ["arrets_navette.id"],
            name="fk_transports_arret_navette_id_arrets_navette",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name="fk_transports_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["trajet_id"],
            ["trajets.id"],
            name="fk_transports_trajet_id_trajets",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_transports_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_transports"),
        sa.UniqueConstraint(
            "user_id",
            "date",
            "type",
            name="uq_transports_user_date_type",
        ),
    )
    op.create_index(
        "ix_transports_user_id",
        "transports",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_transports_service_id",
        "transports",
        ["service_id"],
        unique=False,
    )
    op.create_index(
        "ix_transports_date",
        "transports",
        ["date"],
        unique=False,
    )
    op.create_index(
        "ix_transports_arret_navette_id",
        "transports",
        ["arret_navette_id"],
        unique=False,
    )
    op.create_index(
        "ix_transports_trajet_id",
        "transports",
        ["trajet_id"],
        unique=False,
    )
    op.create_index(
        "ix_transports_service_date",
        "transports",
        ["service_id", "date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_transports_service_date", table_name="transports")
    op.drop_index("ix_transports_trajet_id", table_name="transports")
    op.drop_index("ix_transports_arret_navette_id", table_name="transports")
    op.drop_index("ix_transports_date", table_name="transports")
    op.drop_index("ix_transports_service_id", table_name="transports")
    op.drop_index("ix_transports_user_id", table_name="transports")
    op.drop_table("transports")
