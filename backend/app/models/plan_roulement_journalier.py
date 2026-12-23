"""Modèle PlanRoulementJournalier (plan journalier rattaché à un service et un type d'horaire)."""
from datetime import time
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service
    from app.models.shift_type import ShiftType


class PlanRoulementJournalier(TimestampMixin, Base):
    __tablename__ = "plans_roulement_journalier"
    __table_args__ = (
        UniqueConstraint("service_id", "nom", name="uq_plans_journalier_service_nom"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    type_horaire_id: Mapped[int] = mapped_column(
        ForeignKey("shift_types.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    heure_debut: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(7, 0)
    )
    heure_fin: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(19, 0)
    )
    pause_debut: Mapped[time | None] = mapped_column(Time, nullable=True)
    pause_fin: Mapped[time | None] = mapped_column(Time, nullable=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    type_horaire: Mapped["ShiftType"] = relationship("ShiftType")
    service: Mapped["Service"] = relationship("Service")
