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
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.departement import Departement
    from app.models.service import Service
    from app.models.team import Team


class UserRole(str, Enum):
    admin = "admin"
    cadre = "cadre"
    manager = "manager"
    agent = "agent"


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
    ecriture_service = "ecriture_service"
    ecriture_tout = "ecriture_tout"


ROLE_TO_ACCES_PLANNING: dict[UserRole, AccesPlanning] = {
    UserRole.admin: AccesPlanning.ecriture_tout,
    UserRole.cadre: AccesPlanning.ecriture_service,
    UserRole.manager: AccesPlanning.ecriture_equipe,
    UserRole.agent: AccesPlanning.lecture_seul,
}


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'cadre', 'manager', 'agent')",
            name="userrole",
        ),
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
        SAEnum(UserRole, native_enum=False, length=32, create_constraint=False),
        default=UserRole.agent,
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
    date_depart: Mapped[date | None] = mapped_column(Date, nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    departement_id: Mapped[int | None] = mapped_column(
        ForeignKey("departements.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    equipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_local_account: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_vacant_placeholder: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )

    service: Mapped["Service | None"] = relationship(
        "Service", foreign_keys=[service_id]
    )
    departement: Mapped["Departement | None"] = relationship(
        "Departement", foreign_keys=[departement_id]
    )
    equipe: Mapped["Team | None"] = relationship("Team", foreign_keys=[equipe_id])

    @property
    def acces_planning(self) -> AccesPlanning:
        return ROLE_TO_ACCES_PLANNING[self.role]
