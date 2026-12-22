"""Création de la table assignments pour le planning généré par demi-journée.

Revision ID: 0009_assignments_table
Revises: 0008_affectations_exclusions
Create Date: 2026-12-22 20:15:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_assignments_table"
down_revision: str | None = "0008_affectations_exclusions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("equipe_id", sa.Integer(), nullable=True),
        sa.Column("poste_id", sa.Integer(), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "demi_journee",
            sa.Enum(
                "07-19",
                "19-07",
                name="demijournee",
                native_enum=False,
                length=10,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("type_horaire_id", sa.Integer(), nullable=False),
        sa.Column("plan_journalier_id", sa.Integer(), nullable=True),
        sa.Column("heure_debut", sa.Time(), nullable=True),
        sa.Column("heure_fin", sa.Time(), nullable=True),
        sa.Column(
            "statut",
            sa.Enum(
                "planifie",
                "confirme",
                "realise",
                "annule",
                "absent",
                name="assignmentstatut",
                native_enum=False,
                length=20,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "is_manual",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("override_by", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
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
            "demi_journee IN ('07-19', '19-07')",
            name="ck_assignments_demi_journee_valid",
        ),
        sa.CheckConstraint(
            "statut IN ('planifie', 'confirme', 'realise', 'annule', 'absent')",
            name="ck_assignments_statut_valid",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_assignments_created_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["equipe_id"],
            ["teams.id"],
            name="fk_assignments_equipe_id_teams",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["override_by"],
            ["users.id"],
            name="fk_assignments_override_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["plan_journalier_id"],
            ["plans_roulement_journalier.id"],
            name="fk_assignments_plan_journalier_id_plans_roulement_journalier",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["poste_id"],
            ["postes.id"],
            name="fk_assignments_poste_id_postes",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["type_horaire_id"],
            ["shift_types.id"],
            name="fk_assignments_type_horaire_id_shift_types",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name="fk_assignments_updated_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_assignments_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_assignments"),
        sa.UniqueConstraint(
            "user_id",
            "date",
            "demi_journee",
            name="uq_assignments_user_date_demi",
        ),
    )
    op.create_index("ix_assignments_user_id", "assignments", ["user_id"], unique=False)
    op.create_index(
        "ix_assignments_equipe_id", "assignments", ["equipe_id"], unique=False
    )
    op.create_index(
        "ix_assignments_poste_id", "assignments", ["poste_id"], unique=False
    )
    op.create_index("ix_assignments_date", "assignments", ["date"], unique=False)
    op.create_index(
        "ix_assignments_type_horaire_id",
        "assignments",
        ["type_horaire_id"],
        unique=False,
    )
    op.create_index(
        "ix_assignments_equipe_date",
        "assignments",
        ["equipe_id", "date"],
        unique=False,
    )
    op.create_index(
        "ix_assignments_user_date",
        "assignments",
        ["user_id", "date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_assignments_user_date", table_name="assignments")
    op.drop_index("ix_assignments_equipe_date", table_name="assignments")
    op.drop_index("ix_assignments_type_horaire_id", table_name="assignments")
    op.drop_index("ix_assignments_date", table_name="assignments")
    op.drop_index("ix_assignments_poste_id", table_name="assignments")
    op.drop_index("ix_assignments_equipe_id", table_name="assignments")
    op.drop_index("ix_assignments_user_id", table_name="assignments")
    op.drop_table("assignments")
