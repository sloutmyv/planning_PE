"""Modèle Departement (rattaché à un site)."""
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.site import Site
    from app.models.team import Team


class Departement(TimestampMixin, Base):
    __tablename__ = "departements"
    __table_args__ = (
        UniqueConstraint("site_id", "code", name="uq_departements_site_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    site_id: Mapped[int] = mapped_column(
        ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    couleur: Mapped[str | None] = mapped_column(String(7), nullable=True)
    date_cloture: Mapped[date | None] = mapped_column(Date, nullable=True)

    site: Mapped["Site"] = relationship("Site", back_populates="departements")
    teams: Mapped[list["Team"]] = relationship("Team", back_populates="departement")
