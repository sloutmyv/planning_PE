"""Add plans_roulement table.

Revision ID: 0003_plan_roulement
Revises: 0002_plan_roulement_journalier
Create Date: 2026-12-21 06:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_plan_roulement"
down_revision: str | None = "0002_plan_roulement_journalier"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "plans_roulement",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "journee",
                "quart",
                name="typeplanroulement",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("temps_pause", sa.Integer(), nullable=False),
        sa.Column("duree_semaines", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.JSON(), nullable=False),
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
        sa.CheckConstraint(
            "temps_pause >= 0",
            name="ck_plans_roulement_temps_pause_non_negative",
        ),
        sa.CheckConstraint(
            "duree_semaines >= 1 AND duree_semaines <= 52",
            name="ck_plans_roulement_duree_semaines_range",
        ),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["sites.id"],
            name="fk_plans_roulement_site_id_sites",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plans_roulement"),
        sa.UniqueConstraint("site_id", "nom", name="uq_plans_roulement_site_nom"),
    )
    op.create_index(
        "ix_plans_roulement_site_id",
        "plans_roulement",
        ["site_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_plans_roulement_site_id",
        table_name="plans_roulement",
    )
    op.drop_table("plans_roulement")
