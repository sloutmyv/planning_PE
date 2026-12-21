"""Modèle EquipePosteJourFerie (association entre un poste d'équipe et un jour férié)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.equipe_poste import EquipePoste
    from app.models.jour_ferie import JourFerie


class EquipePosteJourFerie(TimestampMixin, Base):
    __tablename__ = "equipe_poste_jours_feries"
    __table_args__ = (
        UniqueConstraint("equipe_poste_id", "jour_ferie_id", name="uq_equipe_poste_jf"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    equipe_poste_id: Mapped[int] = mapped_column(
        ForeignKey("equipe_postes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    jour_ferie_id: Mapped[int] = mapped_column(
        ForeignKey("jours_feries.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    equipe_poste: Mapped["EquipePoste"] = relationship("EquipePoste")
    jour_ferie: Mapped["JourFerie"] = relationship("JourFerie")
