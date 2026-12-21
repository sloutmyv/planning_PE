"""Modèle JourFerie (référentiel des jours fériés globaux ou par service)."""
import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, Enum as SAEnum, ForeignKey, String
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
        CheckConstraint(
            "type IN ('date_annuel', 'chome_specifique')",
            name="typejourferie",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    type: Mapped[TypeJourFerie] = mapped_column(
        SAEnum(TypeJourFerie, native_enum=False, length=32, create_constraint=False),
        nullable=False,
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    service: Mapped["Service | None"] = relationship("Service")
