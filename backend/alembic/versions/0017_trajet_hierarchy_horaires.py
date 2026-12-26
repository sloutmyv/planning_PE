"""Hiérarchie parent/fille, temps de route par arrêt et horaires multiples des trajets.

Revision ID: 0017_trajet_hierarchy_horaires
Revises: 0016_base_vie_tables
Create Date: 2026-12-23 23:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017_trajet_hierarchy_horaires"
down_revision: str | None = "0016_base_vie_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trajets",
        sa.Column("parent_trajet_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "trajets",
        sa.Column(
            "temps_vers_service_minutes",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_trajets_parent_trajet_id_trajets",
        "trajets",
        "trajets",
        ["parent_trajet_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_trajets_parent_trajet_id",
        "trajets",
        ["parent_trajet_id"],
        unique=False,
    )
    op.create_check_constraint(
        "ck_trajets_no_self_parent",
        "trajets",
        "parent_trajet_id IS NULL OR parent_trajet_id <> id",
    )
    op.create_check_constraint(
        "ck_trajets_temps_vers_service_non_negative",
        "trajets",
        "temps_vers_service_minutes >= 0",
    )

    op.create_table(
        "trajet_arrets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trajet_id", sa.Integer(), nullable=False),
        sa.Column("arret_navette_id", sa.Integer(), nullable=False),
        sa.Column("ordre", sa.Integer(), nullable=False),
        sa.Column(
            "temps_precedent_minutes",
            sa.Integer(),
            server_default="0",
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
        sa.CheckConstraint(
            "ordre >= 1",
            name="ck_trajet_arrets_ordre_positive",
        ),
        sa.CheckConstraint(
            "temps_precedent_minutes >= 0",
            name="ck_trajet_arrets_temps_non_negative",
        ),
        sa.ForeignKeyConstraint(
            ["arret_navette_id"],
            ["arrets_navette.id"],
            name="fk_trajet_arrets_arret_navette_id_arrets_navette",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["trajet_id"],
            ["trajets.id"],
            name="fk_trajet_arrets_trajet_id_trajets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trajet_arrets"),
        sa.UniqueConstraint(
            "trajet_id",
            "arret_navette_id",
            name="uq_trajet_arrets_trajet_arret",
        ),
        sa.UniqueConstraint(
            "trajet_id",
            "ordre",
            name="uq_trajet_arrets_trajet_ordre",
        ),
    )
    op.create_index(
        "ix_trajet_arrets_trajet_id",
        "trajet_arrets",
        ["trajet_id"],
        unique=False,
    )
    op.create_index(
        "ix_trajet_arrets_arret_navette_id",
        "trajet_arrets",
        ["arret_navette_id"],
        unique=False,
    )

    op.create_table(
        "trajet_horaires",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trajet_id", sa.Integer(), nullable=False),
        sa.Column("heure_sur_site", sa.Time(), nullable=False),
        sa.Column("heure_depart_theorique", sa.Time(), nullable=True),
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
            ["trajet_id"],
            ["trajets.id"],
            name="fk_trajet_horaires_trajet_id_trajets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trajet_horaires"),
        sa.UniqueConstraint(
            "trajet_id",
            "heure_sur_site",
            name="uq_trajet_horaires_trajet_heure_site",
        ),
    )
    op.create_index(
        "ix_trajet_horaires_trajet_id",
        "trajet_horaires",
        ["trajet_id"],
        unique=False,
    )

    # Backfill des trajets existants : arrets_ordonnes (JSON) -> trajet_arrets
    bind = op.get_bind()
    existing_arret_ids = {
        row[0]
        for row in bind.execute(sa.text("SELECT id FROM arrets_navette")).fetchall()
    }
    if existing_arret_ids:
        trajet_rows = bind.execute(
            sa.text("SELECT id, arrets_ordonnes FROM trajets")
        ).fetchall()
        trajet_arrets_table = sa.table(
            "trajet_arrets",
            sa.column("trajet_id", sa.Integer()),
            sa.column("arret_navette_id", sa.Integer()),
            sa.column("ordre", sa.Integer()),
            sa.column("temps_precedent_minutes", sa.Integer()),
        )
        inserts: list[dict[str, int]] = []
        for trajet_id, raw_arrets in trajet_rows:
            if not isinstance(raw_arrets, list):
                continue
            seen: set[int] = set()
            ordre = 1
            for item in raw_arrets:
                if not isinstance(item, int) or isinstance(item, bool):
                    continue
                if item not in existing_arret_ids or item in seen:
                    continue
                seen.add(item)
                inserts.append(
                    {
                        "trajet_id": trajet_id,
                        "arret_navette_id": item,
                        "ordre": ordre,
                        "temps_precedent_minutes": 0,
                    }
                )
                ordre += 1
        if inserts:
            bind.execute(trajet_arrets_table.insert(), inserts)


def downgrade() -> None:
    op.drop_index("ix_trajet_horaires_trajet_id", table_name="trajet_horaires")
    op.drop_table("trajet_horaires")

    op.drop_index("ix_trajet_arrets_arret_navette_id", table_name="trajet_arrets")
    op.drop_index("ix_trajet_arrets_trajet_id", table_name="trajet_arrets")
    op.drop_table("trajet_arrets")

    op.drop_constraint(
        "ck_trajets_temps_vers_service_non_negative",
        "trajets",
        type_="check",
    )
    op.drop_constraint(
        "ck_trajets_no_self_parent",
        "trajets",
        type_="check",
    )
    op.drop_index("ix_trajets_parent_trajet_id", table_name="trajets")
    op.drop_constraint(
        "fk_trajets_parent_trajet_id_trajets",
        "trajets",
        type_="foreignkey",
    )
    op.drop_column("trajets", "temps_vers_service_minutes")
    op.drop_column("trajets", "parent_trajet_id")
