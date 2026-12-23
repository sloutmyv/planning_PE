"""Modèle AffectationAgentChambre (affectation périodique d'un agent à une chambre)."""
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, column, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.chambre import Chambre
    from app.models.user import User


class AffectationAgentChambre(TimestampMixin, Base):
    __tablename__ = "affectations_agent_chambre"
    __table_args__ = (
        CheckConstraint(
            "date_fin IS NULL OR date_fin >= date_debut",
            name="date_range_valid",
        ),
        ExcludeConstraint(
            (column("user_id"), "="),
            (text("daterange(date_debut, date_fin, '[]')"), "&&"),
            name="ex_aff_agent_chambre_user_period",
            using="gist",
        ),
        ExcludeConstraint(
            (column("chambre_id"), "="),
            (text("daterange(date_debut, date_fin, '[]')"), "&&"),
            name="ex_aff_agent_chambre_room_period",
            using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    chambre_id: Mapped[int] = mapped_column(
        ForeignKey("chambres.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date | None] = mapped_column(Date, nullable=True)

    user: Mapped["User"] = relationship("User")
    chambre: Mapped["Chambre"] = relationship("Chambre")
