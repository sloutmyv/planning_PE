"""Modèle Team (équipe rattachée à un département)."""
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.departement import Departement
    from app.models.user import User


class Team(TimestampMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("departement_id", "code", name="uq_teams_departement_code"),
        CheckConstraint("ordre >= 0", name="ordre_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    departement_id: Mapped[int] = mapped_column(
        ForeignKey("departements.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    couleur: Mapped[str | None] = mapped_column(String(7), nullable=True)
    ordre: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    date_cloture: Mapped[date | None] = mapped_column(Date, nullable=True)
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
