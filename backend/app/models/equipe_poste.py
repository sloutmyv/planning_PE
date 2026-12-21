"""Modèle EquipePoste (association réutilisable entre une équipe et un poste)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.poste import Poste
    from app.models.team import Team


class EquipePoste(TimestampMixin, Base):
    __tablename__ = "equipe_postes"
    __table_args__ = (
        UniqueConstraint("equipe_id", "poste_id", name="uq_equipe_postes_equipe_poste"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    equipe_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    poste_id: Mapped[int] = mapped_column(
        ForeignKey("postes.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    equipe: Mapped["Team"] = relationship("Team")
    poste: Mapped["Poste"] = relationship("Poste")
