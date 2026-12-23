"""Modèle ShiftType (type de créneau / shift)."""
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin


class ShiftType(TimestampMixin, Base):
    __tablename__ = "shift_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    couleur: Mapped[str] = mapped_column(String(7), nullable=False)
    utilisable_dans_roulement: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    est_heure_repos: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
