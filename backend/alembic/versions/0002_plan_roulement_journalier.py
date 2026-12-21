"""Add plans_roulement_journalier table.

Revision ID: 0002_plan_roulement_journalier
Revises: 0001_initial_base_models
Create Date: 2026-12-21 06:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_plan_roulement_journalier"
down_revision: str | None = "0001_initial_base_models"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "plans_roulement_journalier",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("type_horaire_id", sa.Integer(), nullable=False),
        sa.Column("heure_debut", sa.Time(), nullable=False),
        sa.Column("heure_fin", sa.Time(), nullable=False),
        sa.Column("site_id", sa.Integer(), nullable=False),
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
            ["type_horaire_id"],
            ["shift_types.id"],
            name="fk_plans_roulement_journalier_type_horaire_id_shift_types",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["sites.id"],
            name="fk_plans_roulement_journalier_site_id_sites",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plans_roulement_journalier"),
        sa.UniqueConstraint("site_id", "nom", name="uq_plans_journalier_site_nom"),
    )
    op.create_index(
        "ix_plans_roulement_journalier_type_horaire_id",
        "plans_roulement_journalier",
        ["type_horaire_id"],
        unique=False,
    )
    op.create_index(
        "ix_plans_roulement_journalier_site_id",
        "plans_roulement_journalier",
        ["site_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_plans_roulement_journalier_site_id",
        table_name="plans_roulement_journalier",
    )
    op.drop_index(
        "ix_plans_roulement_journalier_type_horaire_id",
        table_name="plans_roulement_journalier",
    )
    op.drop_table("plans_roulement_journalier")
