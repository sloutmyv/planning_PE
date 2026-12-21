"""Modèle PlanRoulement (plan de roulement multi-semaines rattaché à un site)."""
from enum import Enum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.site import Site


class TypePlanRoulement(str, Enum):
    journee = "journee"
    quart = "quart"


class PlanRoulement(TimestampMixin, Base):
    __tablename__ = "plans_roulement"
    __table_args__ = (
        CheckConstraint("temps_pause >= 0", name="temps_pause_non_negative"),
        CheckConstraint(
            "duree_semaines >= 1 AND duree_semaines <= 52",
            name="duree_semaines_range",
        ),
        UniqueConstraint("site_id", "nom", name="uq_plans_roulement_site_nom"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    type: Mapped[TypePlanRoulement] = mapped_column(
        SAEnum(TypePlanRoulement, native_enum=False, length=32),
        default=TypePlanRoulement.journee,
        nullable=False,
    )
    temps_pause: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duree_semaines: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sequence: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    site_id: Mapped[int] = mapped_column(
        ForeignKey("sites.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    site: Mapped["Site"] = relationship("Site")
