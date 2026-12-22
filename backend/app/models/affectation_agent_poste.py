"""Modèle AffectationAgentPoste (affectation périodique d'un agent à un poste d'équipe)."""
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, column, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.poste import Poste
    from app.models.team import Team
    from app.models.user import User


class AffectationAgentPoste(TimestampMixin, Base):
    __tablename__ = "affectations_agent_poste"
    __table_args__ = (
        CheckConstraint(
            "date_fin IS NULL OR date_fin >= date_debut",
            name="date_range_valid",
        ),
        ExcludeConstraint(
            (column("user_id"), "="),
            (text("daterange(date_debut, date_fin, '[]')"), "&&"),
            name="ex_aff_agent_poste_user_period",
            using="gist",
        ),
        ExcludeConstraint(
            (column("equipe_id"), "="),
            (column("poste_id"), "="),
            (text("daterange(date_debut, date_fin, '[]')"), "&&"),
            name="ex_aff_agent_poste_slot_period",
            using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    poste_id: Mapped[int] = mapped_column(
        ForeignKey("postes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    equipe_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date | None] = mapped_column(Date, nullable=True)

    user: Mapped["User"] = relationship("User")
    poste: Mapped["Poste"] = relationship("Poste")
    equipe: Mapped["Team"] = relationship("Team")
