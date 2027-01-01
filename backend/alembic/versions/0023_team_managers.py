"""Crée la table de liaison team_managers et backfill depuis teams.manager_id.

Revision ID: 0023_team_managers
Revises: 0022_transport_auto_schedule
Create Date: 2027-01-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_team_managers"
down_revision: str | None = "0022_transport_auto_schedule"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "team_managers",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "team_id",
            sa.Integer(),
            sa.ForeignKey("teams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "team_id", "user_id", name="uq_team_managers_team_user"
        ),
    )
    op.create_index("ix_team_managers_team_id", "team_managers", ["team_id"])
    op.create_index("ix_team_managers_user_id", "team_managers", ["user_id"])

    op.execute(
        sa.text(
            """
            INSERT INTO team_managers (team_id, user_id)
            SELECT id, manager_id FROM teams WHERE manager_id IS NOT NULL
            ON CONFLICT (team_id, user_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_team_managers_user_id", table_name="team_managers")
    op.drop_index("ix_team_managers_team_id", table_name="team_managers")
    op.drop_table("team_managers")
