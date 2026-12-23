"""Ajout du champ description libre sur les créneaux (assignments).

Revision ID: 0013_assignment_description
Revises: 0012_bloc47_repos_vacant_groups
Create Date: 2026-12-23 19:50:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_assignment_description"
down_revision: str | None = "0012_bloc47_repos_vacant_groups"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("assignments", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("assignments", "description")
