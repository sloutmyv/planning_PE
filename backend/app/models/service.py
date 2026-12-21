"""Modèle Service (organisation / centrale)."""
from typing import TYPE_CHECKING

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.departement import Departement


class Service(TimestampMixin, Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    fuseau_horaire: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Pacific/Noumea"
    )
    adresse: Mapped[str | None] = mapped_column(Text, nullable=True)

    departements: Mapped[list["Departement"]] = relationship(
        "Departement", back_populates="service"
    )
