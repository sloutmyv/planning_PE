"""Modèle MiseABlanc (nettoyage / mise à blanc d'une chambre avant l'arrivée d'un agent)."""
import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.chambre import Chambre
    from app.models.service import Service
    from app.models.user import User


class MiseABlancStatut(str, Enum):
    planifie = "planifie"
    realise = "realise"
    annule = "annule"


class MiseABlanc(TimestampMixin, Base):
    __tablename__ = "mises_a_blanc"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('planifie', 'realise', 'annule')",
            name="statut_valid",
        ),
        UniqueConstraint(
            "chambre_id",
            "date",
            name="uq_mises_a_blanc_chambre_date",
        ),
        Index("ix_mises_a_blanc_service_date", "service_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    chambre_id: Mapped[int] = mapped_column(
        ForeignKey("chambres.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    statut: Mapped[MiseABlancStatut] = mapped_column(
        SAEnum(
            MiseABlancStatut,
            native_enum=False,
            length=20,
            create_constraint=False,
        ),
        default=MiseABlancStatut.planifie,
        server_default="planifie",
        nullable=False,
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)

    chambre: Mapped["Chambre"] = relationship("Chambre", foreign_keys=[chambre_id])
    service: Mapped["Service"] = relationship("Service", foreign_keys=[service_id])
    user: Mapped["User | None"] = relationship("User", foreign_keys=[user_id])
