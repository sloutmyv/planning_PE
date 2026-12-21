"""Suppression PlanRoulement.type, multi-créneaux sequence et catégories JourFerie.

Revision ID: 0006_plans_multi_jf_categories
Revises: 0005_order_colors_team_links
Create Date: 2026-12-21 23:45:00.000000

"""
from collections.abc import Sequence
import json

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_plans_multi_jf_categories"
down_revision: str | None = "0005_order_colors_team_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _parse_sequence(raw_seq: object) -> list[dict] | None:
    if raw_seq is None:
        return None
    if isinstance(raw_seq, str):
        parsed = json.loads(raw_seq)
        return parsed if isinstance(parsed, list) else None
    if isinstance(raw_seq, list):
        return raw_seq
    return None


def upgrade() -> None:
    # 1. plans_roulement : suppression de type + migration JSON sequence
    op.execute(
        "ALTER TABLE plans_roulement "
        "DROP CONSTRAINT IF EXISTS ck_plans_roulement_typeplanroulement"
    )
    op.execute(
        "ALTER TABLE plans_roulement "
        "DROP CONSTRAINT IF EXISTS typeplanroulement"
    )
    op.drop_column("plans_roulement", "type")

    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, sequence FROM plans_roulement")).all()
    for row_id, raw_seq in rows:
        seq = _parse_sequence(raw_seq)
        if not seq:
            continue
        new_seq: list[dict] = []
        changed = False
        for semaine in seq:
            if not isinstance(semaine, dict):
                new_seq.append(semaine)
                continue
            new_jours: list[dict] = []
            for jour in semaine.get("jours", []) or []:
                if not isinstance(jour, dict):
                    new_jours.append(jour)
                    continue
                if "plan_journalier_ids" in jour:
                    new_jours.append(jour)
                else:
                    pid = jour.get("plan_journalier_id")
                    new_jours.append(
                        {
                            "jour": jour["jour"],
                            "plan_journalier_ids": [pid] if pid is not None else [],
                        }
                    )
                    changed = True
            new_semaine = dict(semaine)
            new_semaine["jours"] = new_jours
            new_seq.append(new_semaine)

        if changed:
            bind.execute(
                sa.text(
                    "UPDATE plans_roulement SET sequence = CAST(:seq AS json) WHERE id = :id"
                ),
                {"id": row_id, "seq": json.dumps(new_seq)},
            )

    # 2. jours_feries : catégories date_annuel (jour/mois) et chome_specifique (date)
    op.alter_column(
        "jours_feries",
        "date",
        existing_type=sa.Date(),
        nullable=True,
    )
    op.add_column("jours_feries", sa.Column("jour", sa.Integer(), nullable=True))
    op.add_column("jours_feries", sa.Column("mois", sa.Integer(), nullable=True))
    op.create_index(
        "ix_jours_feries_mois_jour",
        "jours_feries",
        ["mois", "jour"],
        unique=False,
    )

    op.execute(
        "UPDATE jours_feries "
        "SET jour = EXTRACT(DAY FROM date)::integer, "
        "    mois = EXTRACT(MONTH FROM date)::integer, "
        "    date = NULL "
        "WHERE type = 'date_annuel' AND date IS NOT NULL"
    )

    op.execute(
        "ALTER TABLE jours_feries "
        "ADD CONSTRAINT ck_jours_feries_jour_range "
        "CHECK (jour IS NULL OR (jour >= 1 AND jour <= 31))"
    )
    op.execute(
        "ALTER TABLE jours_feries "
        "ADD CONSTRAINT ck_jours_feries_mois_range "
        "CHECK (mois IS NULL OR (mois >= 1 AND mois <= 12))"
    )
    op.execute(
        "ALTER TABLE jours_feries "
        "ADD CONSTRAINT ck_jours_feries_type_date_consistency "
        "CHECK ((type = 'date_annuel' AND jour IS NOT NULL AND mois IS NOT NULL AND date IS NULL) "
        "OR (type = 'chome_specifique' AND date IS NOT NULL AND jour IS NULL AND mois IS NULL))"
    )


def downgrade() -> None:
    # 1. jours_feries : restauration date NOT NULL et suppression jour/mois
    op.execute(
        "ALTER TABLE jours_feries "
        "DROP CONSTRAINT IF EXISTS ck_jours_feries_type_date_consistency"
    )
    op.execute(
        "ALTER TABLE jours_feries "
        "DROP CONSTRAINT IF EXISTS ck_jours_feries_mois_range"
    )
    op.execute(
        "ALTER TABLE jours_feries "
        "DROP CONSTRAINT IF EXISTS ck_jours_feries_jour_range"
    )

    op.execute(
        "UPDATE jours_feries "
        "SET date = make_date(2024, mois, jour) "
        "WHERE type = 'date_annuel' AND date IS NULL AND mois IS NOT NULL AND jour IS NOT NULL"
    )

    op.drop_index("ix_jours_feries_mois_jour", table_name="jours_feries")
    op.drop_column("jours_feries", "mois")
    op.drop_column("jours_feries", "jour")
    op.alter_column(
        "jours_feries",
        "date",
        existing_type=sa.Date(),
        nullable=False,
    )

    # 2. plans_roulement : reconversion JSON + restauration colonne type
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, sequence FROM plans_roulement")).all()
    for row_id, raw_seq in rows:
        seq = _parse_sequence(raw_seq)
        if not seq:
            continue
        new_seq: list[dict] = []
        changed = False
        for semaine in seq:
            if not isinstance(semaine, dict):
                new_seq.append(semaine)
                continue
            new_jours: list[dict] = []
            for jour in semaine.get("jours", []) or []:
                if not isinstance(jour, dict):
                    new_jours.append(jour)
                    continue
                if "plan_journalier_ids" in jour:
                    ids = jour.get("plan_journalier_ids") or []
                    new_jours.append(
                        {
                            "jour": jour["jour"],
                            "plan_journalier_id": ids[0] if ids else None,
                        }
                    )
                    changed = True
                else:
                    new_jours.append(jour)
            new_semaine = dict(semaine)
            new_semaine["jours"] = new_jours
            new_seq.append(new_semaine)

        if changed:
            bind.execute(
                sa.text(
                    "UPDATE plans_roulement SET sequence = CAST(:seq AS json) WHERE id = :id"
                ),
                {"id": row_id, "seq": json.dumps(new_seq)},
            )

    op.add_column(
        "plans_roulement",
        sa.Column(
            "type",
            sa.String(length=32),
            nullable=False,
            server_default="journee",
        ),
    )
    op.execute(
        "ALTER TABLE plans_roulement "
        "ADD CONSTRAINT ck_plans_roulement_typeplanroulement "
        "CHECK (type IN ('journee', 'quart'))"
    )
    op.alter_column("plans_roulement", "type", server_default=None)
