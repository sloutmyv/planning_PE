"""Simplification des tables teams et postes (suppression code et date_cloture, unicité par nom).

Revision ID: 0007_simplify_teams_postes
Revises: 0006_plans_multi_jf_categories
Create Date: 2026-12-22 06:18:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_simplify_teams_postes"
down_revision: str | None = "0006_plans_multi_jf_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. teams
    op.drop_constraint("uq_teams_departement_code", "teams", type_="unique")
    op.drop_index("ix_teams_code", table_name="teams")
    op.drop_column("teams", "code")
    op.drop_column("teams", "date_cloture")
    op.create_unique_constraint(
        "uq_teams_departement_nom", "teams", ["departement_id", "nom"]
    )

    # 2. postes
    op.drop_index("ix_postes_code", table_name="postes")
    op.drop_column("postes", "code")
    op.drop_column("postes", "date_cloture")
    op.create_index("ix_postes_nom", "postes", ["nom"], unique=True)


def downgrade() -> None:
    # 1. postes
    op.drop_index("ix_postes_nom", table_name="postes")
    op.add_column("postes", sa.Column("date_cloture", sa.Date(), nullable=True))
    op.add_column(
        "postes", sa.Column("code", sa.String(length=20), nullable=True)
    )
    op.execute(
        "UPDATE postes SET code = LEFT('P_' || id::text, 20) WHERE code IS NULL"
    )
    op.alter_column(
        "postes",
        "code",
        existing_type=sa.String(length=20),
        nullable=False,
    )
    op.create_index("ix_postes_code", "postes", ["code"], unique=True)

    # 2. teams
    op.drop_constraint("uq_teams_departement_nom", "teams", type_="unique")
    op.add_column("teams", sa.Column("date_cloture", sa.Date(), nullable=True))
    op.add_column(
        "teams", sa.Column("code", sa.String(length=20), nullable=True)
    )
    op.execute(
        "UPDATE teams SET code = LEFT('EQ_' || id::text, 20) WHERE code IS NULL"
    )
    op.alter_column(
        "teams",
        "code",
        existing_type=sa.String(length=20),
        nullable=False,
    )
    op.create_index("ix_teams_code", "teams", ["code"], unique=False)
    op.create_unique_constraint(
        "uq_teams_departement_code", "teams", ["departement_id", "code"]
    )
