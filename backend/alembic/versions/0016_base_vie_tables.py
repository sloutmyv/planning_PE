"""Tables Base Vie : chambres, affectations agent-chambre et mises à blanc.

Revision ID: 0016_base_vie_tables
Revises: 0015_transports_table
Create Date: 2026-12-23 22:20:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016_base_vie_tables"
down_revision: str | None = "0015_transports_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "chambres",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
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
            name="fk_chambres_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chambres"),
        sa.UniqueConstraint(
            "service_id",
            "nom",
            name="uq_chambres_service_nom",
        ),
    )
    op.create_index(
        "ix_chambres_service_id",
        "chambres",
        ["service_id"],
        unique=False,
    )

    op.create_table(
        "affectations_agent_chambre",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("chambre_id", sa.Integer(), nullable=False),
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
            name="ck_affectations_agent_chambre_date_range_valid",
        ),
        sa.ForeignKeyConstraint(
            ["chambre_id"],
            ["chambres.id"],
            name="fk_affectations_agent_chambre_chambre_id_chambres",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_affectations_agent_chambre_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_affectations_agent_chambre"),
    )
    op.create_index(
        "ix_affectations_agent_chambre_user_id",
        "affectations_agent_chambre",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_agent_chambre_chambre_id",
        "affectations_agent_chambre",
        ["chambre_id"],
        unique=False,
    )
    op.execute(
        "ALTER TABLE affectations_agent_chambre "
        "ADD CONSTRAINT ex_aff_agent_chambre_user_period "
        "EXCLUDE USING gist (user_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )
    op.execute(
        "ALTER TABLE affectations_agent_chambre "
        "ADD CONSTRAINT ex_aff_agent_chambre_room_period "
        "EXCLUDE USING gist (chambre_id WITH =, daterange(date_debut, date_fin, '[]') WITH &&)"
    )

    op.create_table(
        "mises_a_blanc",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("chambre_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "statut",
            sa.Enum(
                "planifie",
                "realise",
                "annule",
                name="miseablancstatut",
                native_enum=False,
                length=20,
                create_constraint=False,
            ),
            server_default="planifie",
            nullable=False,
        ),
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
            "statut IN ('planifie', 'realise', 'annule')",
            name="ck_mises_a_blanc_statut_valid",
        ),
        sa.ForeignKeyConstraint(
            ["chambre_id"],
            ["chambres.id"],
            name="fk_mises_a_blanc_chambre_id_chambres",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name="fk_mises_a_blanc_service_id_services",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_mises_a_blanc_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_mises_a_blanc"),
        sa.UniqueConstraint(
            "chambre_id",
            "date",
            name="uq_mises_a_blanc_chambre_date",
        ),
    )
    op.create_index(
        "ix_mises_a_blanc_chambre_id",
        "mises_a_blanc",
        ["chambre_id"],
        unique=False,
    )
    op.create_index(
        "ix_mises_a_blanc_service_id",
        "mises_a_blanc",
        ["service_id"],
        unique=False,
    )
    op.create_index(
        "ix_mises_a_blanc_user_id",
        "mises_a_blanc",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_mises_a_blanc_date",
        "mises_a_blanc",
        ["date"],
        unique=False,
    )
    op.create_index(
        "ix_mises_a_blanc_service_date",
        "mises_a_blanc",
        ["service_id", "date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_mises_a_blanc_service_date", table_name="mises_a_blanc")
    op.drop_index("ix_mises_a_blanc_date", table_name="mises_a_blanc")
    op.drop_index("ix_mises_a_blanc_user_id", table_name="mises_a_blanc")
    op.drop_index("ix_mises_a_blanc_service_id", table_name="mises_a_blanc")
    op.drop_index("ix_mises_a_blanc_chambre_id", table_name="mises_a_blanc")
    op.drop_table("mises_a_blanc")

    op.drop_index(
        "ix_affectations_agent_chambre_chambre_id",
        table_name="affectations_agent_chambre",
    )
    op.drop_index(
        "ix_affectations_agent_chambre_user_id",
        table_name="affectations_agent_chambre",
    )
    op.drop_table("affectations_agent_chambre")

    op.drop_index("ix_chambres_service_id", table_name="chambres")
    op.drop_table("chambres")
