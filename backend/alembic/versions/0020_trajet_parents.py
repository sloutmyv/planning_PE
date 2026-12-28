"""Ajoute la table de liaison trajet_parents pour le multi-parent des trajets navette.

Revision ID: 0020_trajet_parents
Revises: 0019_shift_type_categorie
Create Date: 2026-12-28 22:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020_trajet_parents"
down_revision: str | None = "0019_shift_type_categorie"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trajet_parents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enfant_trajet_id", sa.Integer(), nullable=False),
        sa.Column("parent_trajet_id", sa.Integer(), nullable=False),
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
            "enfant_trajet_id <> parent_trajet_id",
            name="ck_trajet_parents_no_self",
        ),
        sa.ForeignKeyConstraint(
            ["enfant_trajet_id"],
            ["trajets.id"],
            name="fk_trajet_parents_enfant_trajet_id_trajets",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_trajet_id"],
            ["trajets.id"],
            name="fk_trajet_parents_parent_trajet_id_trajets",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trajet_parents"),
        sa.UniqueConstraint(
            "enfant_trajet_id",
            "parent_trajet_id",
            name="uq_trajet_parents_enfant_parent",
        ),
    )
    op.create_index(
        "ix_trajet_parents_enfant_trajet_id",
        "trajet_parents",
        ["enfant_trajet_id"],
        unique=False,
    )
    op.create_index(
        "ix_trajet_parents_parent_trajet_id",
        "trajet_parents",
        ["parent_trajet_id"],
        unique=False,
    )

    op.execute(
        """
        INSERT INTO trajet_parents (enfant_trajet_id, parent_trajet_id, created_at, updated_at)
        SELECT id, parent_trajet_id, now(), now()
        FROM trajets
        WHERE parent_trajet_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_trajet_parents_parent_trajet_id", table_name="trajet_parents")
    op.drop_index("ix_trajet_parents_enfant_trajet_id", table_name="trajet_parents")
    op.drop_table("trajet_parents")
