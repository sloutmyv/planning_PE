"""Ajoute les champs de planification automatique sur transport_configs.

Revision ID: 0022_transport_auto_schedule
Revises: 0021_plan_quart_transport_slot
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_transport_auto_schedule"
down_revision: str | None = "0021_plan_quart_transport_slot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "transport_configs",
        sa.Column(
            "auto_generate_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "auto_generate_frequency",
            sa.String(length=20),
            nullable=False,
            server_default="daily",
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "auto_generate_time",
            sa.Time(),
            nullable=False,
            server_default="00:00:00",
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "auto_generate_weekday",
            sa.SmallInteger(),
            nullable=True,
            server_default="0",
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "horizon_mois",
            sa.SmallInteger(),
            nullable=False,
            server_default="2",
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "purge_previous_months",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "last_auto_generated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "transport_configs",
        sa.Column(
            "last_auto_generate_summary",
            sa.Text(),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_transport_configs_auto_freq_valid",
        "transport_configs",
        "auto_generate_frequency IN ('daily', 'every_12h', 'every_6h', 'weekly')",
    )
    op.create_check_constraint(
        "ck_transport_configs_auto_weekday_valid",
        "transport_configs",
        "auto_generate_weekday IS NULL OR (auto_generate_weekday >= 0 AND auto_generate_weekday <= 6)",
    )
    op.create_check_constraint(
        "ck_transport_configs_horizon_mois_valid",
        "transport_configs",
        "horizon_mois >= 1 AND horizon_mois <= 6",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_transport_configs_horizon_mois_valid",
        "transport_configs",
        type_="check",
    )
    op.drop_constraint(
        "ck_transport_configs_auto_weekday_valid",
        "transport_configs",
        type_="check",
    )
    op.drop_constraint(
        "ck_transport_configs_auto_freq_valid",
        "transport_configs",
        type_="check",
    )
    op.drop_column("transport_configs", "last_auto_generate_summary")
    op.drop_column("transport_configs", "last_auto_generated_at")
    op.drop_column("transport_configs", "purge_previous_months")
    op.drop_column("transport_configs", "horizon_mois")
    op.drop_column("transport_configs", "auto_generate_weekday")
    op.drop_column("transport_configs", "auto_generate_time")
    op.drop_column("transport_configs", "auto_generate_frequency")
    op.drop_column("transport_configs", "auto_generate_enabled")
