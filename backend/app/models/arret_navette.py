"""Modèle ArretNavette (point d'arrêt de navette rattaché à un service)."""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service


class ArretNavette(TimestampMixin, Base):
    __tablename__ = "arrets_navette"
    __table_args__ = (
        UniqueConstraint("service_id", "nom", name="uq_arrets_navette_service_nom"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    adresse: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    actif: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    service: Mapped["Service"] = relationship("Service")
