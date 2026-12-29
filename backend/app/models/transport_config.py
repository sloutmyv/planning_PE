"""Modèle TransportConfig (configuration des notifications et génération auto transport par service)."""
import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.service import Service


class AutoGenerateFrequency(str, Enum):
    daily = "daily"
    every_12h = "every_12h"
    every_6h = "every_6h"
    weekly = "weekly"


class TransportConfig(TimestampMixin, Base):
    __tablename__ = "transport_configs"
    __table_args__ = (
        CheckConstraint(
            "auto_generate_frequency IN ('daily', 'every_12h', 'every_6h', 'weekly')",
            name="auto_freq_valid",
        ),
        CheckConstraint(
            "auto_generate_weekday IS NULL OR (auto_generate_weekday >= 0 AND auto_generate_weekday <= 6)",
            name="auto_weekday_valid",
        ),
        CheckConstraint(
            "horizon_mois >= 1 AND horizon_mois <= 6",
            name="horizon_mois_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    email_transporteur: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_interne: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actif: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    auto_generate_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    auto_generate_frequency: Mapped[str] = mapped_column(
        String(20), default="daily", server_default="daily", nullable=False
    )
    auto_generate_time: Mapped[datetime.time] = mapped_column(
        Time,
        default=datetime.time(0, 0),
        server_default="00:00:00",
        nullable=False,
    )
    auto_generate_weekday: Mapped[int | None] = mapped_column(
        SmallInteger, default=0, server_default="0", nullable=True
    )
    horizon_mois: Mapped[int] = mapped_column(
        SmallInteger, default=2, server_default="2", nullable=False
    )
    purge_previous_months: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    last_auto_generated_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_auto_generate_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    service: Mapped["Service"] = relationship("Service")
