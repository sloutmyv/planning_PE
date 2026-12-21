"""Modèle User et énumérations associées."""
from datetime import date
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.departement import Departement
    from app.models.site import Site
    from app.models.team import Team


class UserRole(str, Enum):
    admin = "admin"
    manager = "manager"
    cadre = "cadre"
    user = "user"


class UserStatut(str, Enum):
    encadrant = "encadrant"
    maitrise = "maitrise"
    executant = "executant"


class TypeAgent(str, Enum):
    enercal = "enercal"
    externe = "externe"


class AccesPlanning(str, Enum):
    lecture_seul = "lecture_seul"
    ecriture_equipe = "ecriture_equipe"
    ecriture_tout = "ecriture_tout"


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("quotite >= 1 AND quotite <= 100", name="quotite_range"),
        CheckConstraint("contrat_heures > 0", name="contrat_heures_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    matricule: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    prenom: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True, index=True
    )
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, native_enum=False, length=32),
        default=UserRole.user,
        nullable=False,
    )
    statut: Mapped[UserStatut] = mapped_column(
        SAEnum(UserStatut, native_enum=False, length=32),
        default=UserStatut.executant,
        nullable=False,
    )
    type_agent: Mapped[TypeAgent] = mapped_column(
        SAEnum(TypeAgent, native_enum=False, length=32),
        default=TypeAgent.enercal,
        nullable=False,
    )
    manager: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cadre: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    acces_planning: Mapped[AccesPlanning] = mapped_column(
        SAEnum(AccesPlanning, native_enum=False, length=32),
        default=AccesPlanning.lecture_seul,
        nullable=False,
    )
    eligible_derogation_60h: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    quotite: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    contrat_heures: Mapped[int] = mapped_column(Integer, default=2100, nullable=False)
    is_cadre_astreinte: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_chef_centrale: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_delegataire_chef: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_top5: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    date_depart: Mapped[date | None] = mapped_column(Date, nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    site_id: Mapped[int | None] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    departement_id: Mapped[int | None] = mapped_column(
        ForeignKey("departements.id", ondelete="SET NULL"), nullable=True, index=True
    )
    equipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_local_account: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site | None"] = relationship("Site", foreign_keys=[site_id])
    departement: Mapped["Departement | None"] = relationship(
        "Departement", foreign_keys=[departement_id]
    )
    equipe: Mapped["Team | None"] = relationship("Team", foreign_keys=[equipe_id])
