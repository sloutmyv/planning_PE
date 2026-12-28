"""Ajoute plans_roulement.est_quart et les colonnes d'ancrage/horaire sur transports.

Revision ID: 0021_plan_quart_transport_slot
Revises: 0020_trajet_parents
Create Date: 2026-12-28 23:15:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021_plan_quart_transport_slot"
down_revision: str | None = "0020_trajet_parents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plans_roulement",
        sa.Column(
            "est_quart",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )
    op.execute(
        """
        UPDATE plans_roulement
        SET est_quart = true
        WHERE UPPER(nom) LIKE '%QUART%'
        """
    )

    op.add_column(
        "transports",
        sa.Column("heure_sur_site", sa.Time(), nullable=True),
    )
    op.add_column(
        "transports",
        sa.Column("display_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "transports",
        sa.Column("display_demi_journee", sa.String(length=10), nullable=True),
    )
    op.create_check_constraint(
        "ck_transports_display_demi_journee_valid",
        "transports",
        "display_demi_journee IS NULL OR display_demi_journee IN ('07-19', '19-07')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_transports_display_demi_journee_valid",
        "transports",
        type_="check",
    )
    op.drop_column("transports", "display_demi_journee")
    op.drop_column("transports", "display_date")
    op.drop_column("transports", "heure_sur_site")
    op.drop_column("plans_roulement", "est_quart")
