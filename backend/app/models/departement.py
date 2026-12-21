"""Modèle Departement (rattaché à un service)."""
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service
    from app.models.team import Team


class Departement(TimestampMixin, Base):
    __tablename__ = "departements"
    __table_args__ = (
        UniqueConstraint("service_id", "code", name="uq_departements_service_code"),
        CheckConstraint("ordre >= 0", name="ordre_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ordre: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    date_cloture: Mapped[date | None] = mapped_column(Date, nullable=True)

    service: Mapped["Service"] = relationship("Service", back_populates="departements")
    teams: Mapped[list["Team"]] = relationship("Team", back_populates="departement")
