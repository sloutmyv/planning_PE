"""Modèles Team (équipe rattachée à un département) et TeamManager (multi-managers)."""
import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.departement import Departement
    from app.models.user import User


class TeamManager(Base):
    """Association N:N entre équipes et managers autorisés à les modifier."""

    __tablename__ = "team_managers"
    __table_args__ = (
        UniqueConstraint("team_id", "user_id", name="uq_team_managers_team_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    team: Mapped["Team"] = relationship("Team", back_populates="manager_links")
    user: Mapped["User"] = relationship("User")


class Team(TimestampMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("departement_id", "nom", name="uq_teams_departement_nom"),
        CheckConstraint("ordre >= 0", name="ordre_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    departement_id: Mapped[int] = mapped_column(
        ForeignKey("departements.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    couleur: Mapped[str | None] = mapped_column(String(7), nullable=True)
    ordre: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    manager_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_teams_manager_id",
        ),
        nullable=True,
        index=True,
    )
    effectif_cible: Mapped[int | None] = mapped_column(Integer, nullable=True)

    departement: Mapped["Departement"] = relationship(
        "Departement", back_populates="teams"
    )
    manager: Mapped["User | None"] = relationship(
        "User", foreign_keys=[manager_id]
    )
    manager_links: Mapped[list["TeamManager"]] = relationship(
        "TeamManager",
        back_populates="team",
        cascade="all, delete-orphan",
        order_by="TeamManager.id",
    )
