"""Modèles Trajet, TrajetArret et TrajetHoraire (itinéraires navette hiérarchiques et horaires)."""
from datetime import time
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.arret_navette import ArretNavette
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
        CheckConstraint(
            "parent_trajet_id IS NULL OR parent_trajet_id <> id",
            name="no_self_parent",
        ),
        CheckConstraint(
            "temps_vers_service_minutes >= 0",
            name="temps_vers_service_non_negative",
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
    parent_trajet_id: Mapped[int | None] = mapped_column(
        ForeignKey("trajets.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    temps_vers_service_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    actif: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    service: Mapped["Service"] = relationship("Service")
    parent_trajet: Mapped["Trajet | None"] = relationship(
        "Trajet",
        remote_side="Trajet.id",
        back_populates="enfants",
    )
    enfants: Mapped[list["Trajet"]] = relationship(
        "Trajet",
        back_populates="parent_trajet",
        order_by="Trajet.nom",
    )
    arrets: Mapped[list["TrajetArret"]] = relationship(
        "TrajetArret",
        back_populates="trajet",
        cascade="all, delete-orphan",
        order_by="TrajetArret.ordre",
    )
    horaires: Mapped[list["TrajetHoraire"]] = relationship(
        "TrajetHoraire",
        back_populates="trajet",
        cascade="all, delete-orphan",
        order_by="TrajetHoraire.heure_sur_site",
    )
    parent_links: Mapped[list["TrajetParent"]] = relationship(
        "TrajetParent",
        foreign_keys="TrajetParent.enfant_trajet_id",
        back_populates="enfant_trajet",
        cascade="all, delete-orphan",
        order_by="TrajetParent.id",
    )


class TrajetParent(TimestampMixin, Base):
    __tablename__ = "trajet_parents"
    __table_args__ = (
        CheckConstraint(
            "enfant_trajet_id <> parent_trajet_id",
            name="no_self",
        ),
        UniqueConstraint(
            "enfant_trajet_id",
            "parent_trajet_id",
            name="uq_trajet_parents_enfant_parent",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    enfant_trajet_id: Mapped[int] = mapped_column(
        ForeignKey("trajets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_trajet_id: Mapped[int] = mapped_column(
        ForeignKey("trajets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    enfant_trajet: Mapped["Trajet"] = relationship(
        "Trajet",
        foreign_keys=[enfant_trajet_id],
        back_populates="parent_links",
    )
    parent_trajet: Mapped["Trajet"] = relationship(
        "Trajet",
        foreign_keys=[parent_trajet_id],
    )


class TrajetArret(TimestampMixin, Base):
    __tablename__ = "trajet_arrets"
    __table_args__ = (
        CheckConstraint("ordre >= 1", name="ordre_positive"),
        CheckConstraint("temps_precedent_minutes >= 0", name="temps_non_negative"),
        UniqueConstraint(
            "trajet_id",
            "arret_navette_id",
            name="uq_trajet_arrets_trajet_arret",
        ),
        UniqueConstraint(
            "trajet_id",
            "ordre",
            name="uq_trajet_arrets_trajet_ordre",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trajet_id: Mapped[int] = mapped_column(
        ForeignKey("trajets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    arret_navette_id: Mapped[int] = mapped_column(
        ForeignKey("arrets_navette.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    ordre: Mapped[int] = mapped_column(Integer, nullable=False)
    temps_precedent_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    trajet: Mapped["Trajet"] = relationship("Trajet", back_populates="arrets")
    arret_navette: Mapped["ArretNavette"] = relationship("ArretNavette")


class TrajetHoraire(TimestampMixin, Base):
    __tablename__ = "trajet_horaires"
    __table_args__ = (
        UniqueConstraint(
            "trajet_id",
            "heure_sur_site",
            name="uq_trajet_horaires_trajet_heure_site",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trajet_id: Mapped[int] = mapped_column(
        ForeignKey("trajets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    heure_sur_site: Mapped[time] = mapped_column(Time, nullable=False)
    heure_depart_theorique: Mapped[time | None] = mapped_column(Time, nullable=True)

    trajet: Mapped["Trajet"] = relationship("Trajet", back_populates="horaires")
