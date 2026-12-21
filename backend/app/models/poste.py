"""Modèle Poste (indépendant des équipes)."""
from datetime import date

from sqlalchemy import Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin


class Poste(TimestampMixin, Base):
    __tablename__ = "postes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    couleur: Mapped[str | None] = mapped_column(String(7), nullable=True)
    date_cloture: Mapped[date | None] = mapped_column(Date, nullable=True)
