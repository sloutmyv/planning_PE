"""Modèle JourFerie (référentiel des jours fériés globaux ou par service)."""
import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service


class TypeJourFerie(str, Enum):
    date_annuel = "date_annuel"
    chome_specifique = "chome_specifique"


class JourFerie(TimestampMixin, Base):
    __tablename__ = "jours_feries"
    __table_args__ = (
        Index("ix_jours_feries_mois_jour", "mois", "jour"),
        CheckConstraint(
            "type IN ('date_annuel', 'chome_specifique')",
            name="typejourferie",
        ),
        CheckConstraint(
            "jour IS NULL OR (jour >= 1 AND jour <= 31)",
            name="jour_range",
        ),
        CheckConstraint(
            "mois IS NULL OR (mois >= 1 AND mois <= 12)",
            name="mois_range",
        ),
        CheckConstraint(
            "(type = 'date_annuel' AND jour IS NOT NULL AND mois IS NOT NULL AND date IS NULL) "
            "OR (type = 'chome_specifique' AND date IS NOT NULL AND jour IS NULL AND mois IS NULL)",
            name="type_date_consistency",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    jour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mois: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date: Mapped[datetime.date | None] = mapped_column(Date, nullable=True, index=True)
    type: Mapped[TypeJourFerie] = mapped_column(
        SAEnum(TypeJourFerie, native_enum=False, length=32, create_constraint=False),
        nullable=False,
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    service: Mapped["Service | None"] = relationship("Service")
