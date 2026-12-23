"""Modèle Trajet (itinéraire de navette ordonné rattaché à un service)."""
from datetime import time
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Enum as SAEnum,
    ForeignKey,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service


class DirectionTrajet(str, Enum):
    vers_centrale = "vers_centrale"
    vers_domicile = "vers_domicile"


class Trajet(TimestampMixin, Base):
    __tablename__ = "trajets"
    __table_args__ = (
        CheckConstraint(
            "direction IN ('vers_centrale', 'vers_domicile')",
            name="direction_valid",
        ),
        UniqueConstraint("service_id", "nom", name="uq_trajets_service_nom"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    direction: Mapped[DirectionTrajet] = mapped_column(
        SAEnum(
            DirectionTrajet,
            native_enum=False,
            length=20,
            create_constraint=False,
        ),
        nullable=False,
    )
    arrets_ordonnes: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list
    )
    heure_depart: Mapped[time | None] = mapped_column(Time, nullable=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    actif: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    service: Mapped["Service"] = relationship("Service")
