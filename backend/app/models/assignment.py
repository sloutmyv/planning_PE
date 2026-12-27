"""Modèle Assignment (créneau de planning généré ou manuel par demi-journée)."""
import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.equipe_poste import EquipePoste
    from app.models.plan_roulement_journalier import PlanRoulementJournalier
    from app.models.poste import Poste
    from app.models.shift_type import ShiftType
    from app.models.team import Team
    from app.models.user import User


class DemiJournee(str, Enum):
    jour = "07-19"
    nuit = "19-07"


class AssignmentStatut(str, Enum):
    planifie = "planifie"
    confirme = "confirme"
    realise = "realise"
    annule = "annule"
    absent = "absent"


class Assignment(TimestampMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        Index("ix_assignments_user_date_demi", "user_id", "date", "demi_journee"),
        CheckConstraint(
            "demi_journee IN ('07-19', '19-07')",
            name="demi_journee_valid",
        ),
        CheckConstraint(
            "statut IN ('planifie', 'confirme', 'realise', 'annule', 'absent')",
            name="statut_valid",
        ),
        Index("ix_assignments_equipe_date", "equipe_id", "date"),
        Index("ix_assignments_user_date", "user_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    equipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    poste_id: Mapped[int | None] = mapped_column(
        ForeignKey("postes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    equipe_poste_id: Mapped[int | None] = mapped_column(
        ForeignKey("equipe_postes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    demi_journee: Mapped[DemiJournee] = mapped_column(
        SAEnum(
            DemiJournee,
            values_callable=lambda e: [m.value for m in e],
            native_enum=False,
            length=10,
            create_constraint=False,
        ),
        nullable=False,
    )
    type_horaire_id: Mapped[int] = mapped_column(
        ForeignKey("shift_types.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    plan_journalier_id: Mapped[int | None] = mapped_column(
        ForeignKey("plans_roulement_journalier.id", ondelete="SET NULL"),
        nullable=True,
    )
    custom_group_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    heure_debut: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    heure_fin: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    statut: Mapped[AssignmentStatut] = mapped_column(
        SAEnum(
            AssignmentStatut,
            native_enum=False,
            length=20,
            create_constraint=False,
        ),
        default=AssignmentStatut.planifie,
        nullable=False,
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    equipe: Mapped["Team | None"] = relationship("Team", foreign_keys=[equipe_id])
    poste: Mapped["Poste | None"] = relationship("Poste", foreign_keys=[poste_id])
    equipe_poste: Mapped["EquipePoste | None"] = relationship(
        "EquipePoste", foreign_keys=[equipe_poste_id]
    )
    type_horaire: Mapped["ShiftType"] = relationship(
        "ShiftType", foreign_keys=[type_horaire_id]
    )
    plan_journalier: Mapped["PlanRoulementJournalier | None"] = relationship(
        "PlanRoulementJournalier", foreign_keys=[plan_journalier_id]
    )
