"""Modèle TransportConfig (configuration des notifications transport par service)."""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service


class TransportConfig(TimestampMixin, Base):
    __tablename__ = "transport_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    email_transporteur: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_interne: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actif: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    service: Mapped["Service"] = relationship("Service")
