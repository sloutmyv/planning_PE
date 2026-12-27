"""Modèle EquipePoste (association réutilisable entre une équipe et un poste)."""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.poste import Poste
    from app.models.team import Team


class EquipePoste(TimestampMixin, Base):
    __tablename__ = "equipe_postes"
    __table_args__ = (
        CheckConstraint("ordre >= 0", name="ordre_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    equipe_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    poste_id: Mapped[int] = mapped_column(
        ForeignKey("postes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ordre: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    appliquer_jours_feries: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    equipe: Mapped["Team"] = relationship("Team")
    poste: Mapped["Poste"] = relationship("Poste")
