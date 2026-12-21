"""Refactor Site -> Service, User roles/columns, RESTRICT FKs, EquipePoste & AffectationAgentPoste.

Revision ID: 0004_service_roles_links
Revises: 0003_plan_roulement
Create Date: 2026-12-21 22:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_service_roles_links"
down_revision: str | None = "0003_plan_roulement"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. sites -> services
    op.drop_index("ix_sites_code", table_name="sites")
    op.rename_table("sites", "services")
    op.execute("ALTER TABLE services RENAME CONSTRAINT pk_sites TO pk_services")
    op.create_index("ix_services_code", "services", ["code"], unique=True)

    # 2. departements.site_id -> service_id
    op.drop_constraint(
        "fk_departements_site_id_sites", "departements", type_="foreignkey"
    )
    op.drop_constraint(
        "uq_departements_site_code", "departements", type_="unique"
    )
    op.drop_index("ix_departements_site_id", table_name="departements")
    op.alter_column("departements", "site_id", new_column_name="service_id")
    op.create_foreign_key(
        "fk_departements_service_id_services",
        "departements",
        "services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_departements_service_code", "departements", ["service_id", "code"]
    )
    op.create_index(
        "ix_departements_service_id", "departements", ["service_id"], unique=False
    )

    # 3. plans_roulement_journalier.site_id -> service_id
    op.drop_constraint(
        "fk_plans_roulement_journalier_site_id_sites",
        "plans_roulement_journalier",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_plans_journalier_site_nom",
        "plans_roulement_journalier",
        type_="unique",
    )
    op.drop_index(
        "ix_plans_roulement_journalier_site_id",
        table_name="plans_roulement_journalier",
    )
    op.alter_column(
        "plans_roulement_journalier", "site_id", new_column_name="service_id"
    )
    op.create_foreign_key(
        "fk_plans_roulement_journalier_service_id_services",
        "plans_roulement_journalier",
        "services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_plans_journalier_service_nom",
        "plans_roulement_journalier",
        ["service_id", "nom"],
    )
    op.create_index(
        "ix_plans_roulement_journalier_service_id",
        "plans_roulement_journalier",
        ["service_id"],
        unique=False,
    )

    # 4. plans_roulement.site_id -> service_id
    op.drop_constraint(
        "fk_plans_roulement_site_id_sites",
        "plans_roulement",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_plans_roulement_site_nom",
        "plans_roulement",
        type_="unique",
    )
    op.drop_index("ix_plans_roulement_site_id", table_name="plans_roulement")
    op.alter_column("plans_roulement", "site_id", new_column_name="service_id")
    op.create_foreign_key(
        "fk_plans_roulement_service_id_services",
        "plans_roulement",
        "services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_plans_roulement_service_nom",
        "plans_roulement",
        ["service_id", "nom"],
    )
    op.create_index(
        "ix_plans_roulement_service_id",
        "plans_roulement",
        ["service_id"],
        unique=False,
    )

    # 5. users: FKs RESTRICT, roles, suppression champs legacy, site_id -> service_id
    op.drop_constraint("fk_users_site_id_sites", "users", type_="foreignkey")
    op.drop_constraint(
        "fk_users_departement_id_departements", "users", type_="foreignkey"
    )
    op.drop_constraint("fk_users_equipe_id_teams", "users", type_="foreignkey")
    op.drop_index("ix_users_site_id", table_name="users")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_quotite_range")
    op.execute(
        "ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_contrat_heures_positive"
    )

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS userrole")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_userrole")
    op.execute("UPDATE users SET role = 'agent' WHERE role = 'user'")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_userrole "
        "CHECK (role IN ('admin', 'cadre', 'manager', 'agent'))"
    )

    for col_name in (
        "manager",
        "cadre",
        "acces_planning",
        "eligible_derogation_60h",
        "quotite",
        "contrat_heures",
        "is_cadre_astreinte",
        "is_chef_centrale",
        "is_delegataire_chef",
        "is_top5",
    ):
        op.drop_column("users", col_name)

    op.alter_column("users", "site_id", new_column_name="service_id")
    op.create_index("ix_users_service_id", "users", ["service_id"], unique=False)
    op.create_foreign_key(
        "fk_users_service_id_services",
        "users",
        "services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_users_departement_id_departements",
        "users",
        "departements",
        ["departement_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_users_equipe_id_teams",
        "users",
        "teams",
        ["equipe_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # 6. equipe_postes
    op.create_table(
        "equipe_postes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("equipe_id", sa.Integer(), nullable=False),
        sa.Column("poste_id", sa.Integer(), nullable=False),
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
            ["equipe_id"],
            ["teams.id"],
            name="fk_equipe_postes_equipe_id_teams",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["poste_id"],
            ["postes.id"],
            name="fk_equipe_postes_poste_id_postes",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipe_postes"),
        sa.UniqueConstraint(
            "equipe_id", "poste_id", name="uq_equipe_postes_equipe_poste"
        ),
    )
    op.create_index(
        "ix_equipe_postes_equipe_id", "equipe_postes", ["equipe_id"], unique=False
    )
    op.create_index(
        "ix_equipe_postes_poste_id", "equipe_postes", ["poste_id"], unique=False
    )

    # 7. affectations_agent_poste
    op.create_table(
        "affectations_agent_poste",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("poste_id", sa.Integer(), nullable=False),
        sa.Column("equipe_id", sa.Integer(), nullable=False),
        sa.Column("date_debut", sa.Date(), nullable=False),
        sa.Column("date_fin", sa.Date(), nullable=True),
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
            "date_fin IS NULL OR date_fin >= date_debut",
            name="ck_affectations_agent_poste_date_range_valid",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_affectations_agent_poste_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["poste_id"],
            ["postes.id"],
            name="fk_affectations_agent_poste_poste_id_postes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["equipe_id"],
            ["teams.id"],
            name="fk_affectations_agent_poste_equipe_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_affectations_agent_poste"),
    )
    op.create_index(
        "ix_affectations_agent_poste_user_id",
        "affectations_agent_poste",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_agent_poste_poste_id",
        "affectations_agent_poste",
        ["poste_id"],
        unique=False,
    )
    op.create_index(
        "ix_affectations_agent_poste_equipe_id",
        "affectations_agent_poste",
        ["equipe_id"],
        unique=False,
    )


def downgrade() -> None:
    # 7. affectations_agent_poste
    op.drop_index(
        "ix_affectations_agent_poste_equipe_id",
        table_name="affectations_agent_poste",
    )
    op.drop_index(
        "ix_affectations_agent_poste_poste_id",
        table_name="affectations_agent_poste",
    )
    op.drop_index(
        "ix_affectations_agent_poste_user_id",
        table_name="affectations_agent_poste",
    )
    op.drop_table("affectations_agent_poste")

    # 6. equipe_postes
    op.drop_index("ix_equipe_postes_poste_id", table_name="equipe_postes")
    op.drop_index("ix_equipe_postes_equipe_id", table_name="equipe_postes")
    op.drop_table("equipe_postes")

    # 5a. users: drop service_id FKs & index, restore columns & role constraint
    op.drop_constraint(
        "fk_users_service_id_services", "users", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_users_departement_id_departements", "users", type_="foreignkey"
    )
    op.drop_constraint("fk_users_equipe_id_teams", "users", type_="foreignkey")
    op.drop_index("ix_users_service_id", table_name="users")
    op.alter_column("users", "service_id", new_column_name="site_id")

    op.add_column(
        "users",
        sa.Column("manager", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users",
        sa.Column("cadre", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users",
        sa.Column(
            "acces_planning",
            sa.Enum(
                "lecture_seul",
                "ecriture_equipe",
                "ecriture_tout",
                name="accesplanning",
                native_enum=False,
                length=32,
            ),
            nullable=False,
            server_default="lecture_seul",
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "eligible_derogation_60h",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "users",
        sa.Column("quotite", sa.Integer(), nullable=False, server_default="100"),
    )
    op.add_column(
        "users",
        sa.Column(
            "contrat_heures", sa.Integer(), nullable=False, server_default="2100"
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "is_cadre_astreinte",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "is_chef_centrale",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "is_delegataire_chef",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "users",
        sa.Column("is_top5", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    for col_name in (
        "manager",
        "cadre",
        "acces_planning",
        "eligible_derogation_60h",
        "quotite",
        "contrat_heures",
        "is_cadre_astreinte",
        "is_chef_centrale",
        "is_delegataire_chef",
        "is_top5",
    ):
        op.alter_column("users", col_name, server_default=None)

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_userrole")
    op.execute("UPDATE users SET role = 'user' WHERE role = 'agent'")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT userrole "
        "CHECK (role IN ('admin', 'manager', 'cadre', 'user'))"
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_quotite_range "
        "CHECK (quotite >= 1 AND quotite <= 100)"
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_contrat_heures_positive "
        "CHECK (contrat_heures > 0)"
    )

    # 4a. plans_roulement: drop service_id FKs/UQ/IX and rename column
    op.drop_constraint(
        "fk_plans_roulement_service_id_services",
        "plans_roulement",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_plans_roulement_service_nom",
        "plans_roulement",
        type_="unique",
    )
    op.drop_index("ix_plans_roulement_service_id", table_name="plans_roulement")
    op.alter_column("plans_roulement", "service_id", new_column_name="site_id")

    # 3a. plans_roulement_journalier: drop service_id FKs/UQ/IX and rename column
    op.drop_constraint(
        "fk_plans_roulement_journalier_service_id_services",
        "plans_roulement_journalier",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_plans_journalier_service_nom",
        "plans_roulement_journalier",
        type_="unique",
    )
    op.drop_index(
        "ix_plans_roulement_journalier_service_id",
        table_name="plans_roulement_journalier",
    )
    op.alter_column(
        "plans_roulement_journalier", "service_id", new_column_name="site_id"
    )

    # 2a. departements: drop service_id FKs/UQ/IX and rename column
    op.drop_constraint(
        "fk_departements_service_id_services", "departements", type_="foreignkey"
    )
    op.drop_constraint(
        "uq_departements_service_code", "departements", type_="unique"
    )
    op.drop_index("ix_departements_service_id", table_name="departements")
    op.alter_column("departements", "service_id", new_column_name="site_id")

    # 1. services -> sites (avant recréation des FK vers sites.id)
    op.drop_index("ix_services_code", table_name="services")
    op.execute("ALTER TABLE services RENAME CONSTRAINT pk_services TO pk_sites")
    op.rename_table("services", "sites")
    op.create_index("ix_sites_code", "sites", ["code"], unique=True)

    # 2b. departements: restore site_id FK/UQ/IX
    op.create_foreign_key(
        "fk_departements_site_id_sites",
        "departements",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_departements_site_code", "departements", ["site_id", "code"]
    )
    op.create_index(
        "ix_departements_site_id", "departements", ["site_id"], unique=False
    )

    # 3b. plans_roulement_journalier: restore site_id FK/UQ/IX
    op.create_foreign_key(
        "fk_plans_roulement_journalier_site_id_sites",
        "plans_roulement_journalier",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_plans_journalier_site_nom",
        "plans_roulement_journalier",
        ["site_id", "nom"],
    )
    op.create_index(
        "ix_plans_roulement_journalier_site_id",
        "plans_roulement_journalier",
        ["site_id"],
        unique=False,
    )

    # 4b. plans_roulement: restore site_id FK/UQ/IX
    op.create_foreign_key(
        "fk_plans_roulement_site_id_sites",
        "plans_roulement",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_plans_roulement_site_nom",
        "plans_roulement",
        ["site_id", "nom"],
    )
    op.create_index(
        "ix_plans_roulement_site_id",
        "plans_roulement",
        ["site_id"],
        unique=False,
    )

    # 5b. users: restore site_id IX & SET NULL FKs
    op.create_index("ix_users_site_id", "users", ["site_id"], unique=False)
    op.create_foreign_key(
        "fk_users_site_id_sites",
        "users",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_users_departement_id_departements",
        "users",
        "departements",
        ["departement_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_users_equipe_id_teams",
        "users",
        "teams",
        ["equipe_id"],
        ["id"],
        ondelete="SET NULL",
    )
