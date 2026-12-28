"""Modèle Transport (trajets aller/retour générés ou manuels par agent et par jour)."""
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
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin
from app.models.assignment import DemiJournee

if TYPE_CHECKING:
    from app.models.arret_navette import ArretNavette
    from app.models.service import Service
    from app.models.trajet import Trajet
    from app.models.user import User


class TypeTransport(str, Enum):
    aller = "aller"
    retour = "retour"


class TransportStatut(str, Enum):
    planifie = "planifie"
    confirme = "confirme"
    annule = "annule"


class Transport(TimestampMixin, Base):
    __tablename__ = "transports"
    __table_args__ = (
        CheckConstraint(
            "type IN ('aller', 'retour')",
            name="type_valid",
        ),
        CheckConstraint(
            "statut IN ('planifie', 'confirme', 'annule')",
            name="statut_valid",
        ),
        CheckConstraint(
            "display_demi_journee IS NULL OR display_demi_journee IN ('07-19', '19-07')",
            name="display_demi_journee_valid",
        ),
        UniqueConstraint(
            "user_id",
            "date",
            "type",
            name="uq_transports_user_date_type",
        ),
        Index("ix_transports_service_date", "service_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    type: Mapped[TypeTransport] = mapped_column(
        SAEnum(
            TypeTransport,
            native_enum=False,
            length=20,
            create_constraint=False,
        ),
        nullable=False,
    )
    arret_navette_id: Mapped[int] = mapped_column(
        ForeignKey("arrets_navette.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    trajet_id: Mapped[int | None] = mapped_column(
        ForeignKey("trajets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    statut: Mapped[TransportStatut] = mapped_column(
        SAEnum(
            TransportStatut,
            native_enum=False,
            length=20,
            create_constraint=False,
        ),
        default=TransportStatut.planifie,
        server_default="planifie",
        nullable=False,
    )
    heure_estimee: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    heure_sur_site: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    display_date: Mapped[datetime.date | None] = mapped_column(Date, nullable=True)
    display_demi_journee: Mapped[DemiJournee | None] = mapped_column(
        SAEnum(
            DemiJournee,
            native_enum=False,
            length=10,
            create_constraint=False,
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=True,
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    service: Mapped["Service"] = relationship("Service", foreign_keys=[service_id])
    arret_navette: Mapped["ArretNavette"] = relationship(
        "ArretNavette", foreign_keys=[arret_navette_id]
    )
    trajet: Mapped["Trajet | None"] = relationship(
        "Trajet", foreign_keys=[trajet_id]
    )
