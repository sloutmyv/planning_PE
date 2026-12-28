"""Ajoute shift_types.categorie ('travail', 'repos', 'astreinte') et reclasse AD/AS."""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0019_shift_type_categorie"
down_revision: str | None = "0018_ep_multi_and_jf_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "shift_types",
        sa.Column(
            "categorie",
            sa.String(length=20),
            nullable=False,
            server_default="travail",
        ),
    )
    op.create_check_constraint(
        "ck_shift_types_categorie",
        "shift_types",
        "categorie IN ('travail', 'repos', 'astreinte')",
    )
    op.execute(
        """
        UPDATE shift_types
        SET categorie = 'astreinte', est_heure_repos = false
        WHERE UPPER(code) IN ('AD', 'AS', 'AS_SITE', 'AS_DOM')
        """
    )
    op.execute(
        """
        UPDATE shift_types
        SET categorie = 'repos'
        WHERE est_heure_repos = true AND categorie = 'travail'
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE shift_types
        SET est_heure_repos = true
        WHERE categorie IN ('repos', 'astreinte')
        """
    )
    op.drop_constraint("ck_shift_types_categorie", "shift_types", type_="check")
    op.drop_column("shift_types", "categorie")
