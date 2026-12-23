"""Schémas Pydantic pour l'édition manuelle et la vérification des affectations."""
import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.assignment import AssignmentStatut, DemiJournee


class AssignmentCreateRequest(BaseModel):
    user_id: int
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int
    equipe_id: int | None = None
    poste_id: int | None = None
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    statut: AssignmentStatut = AssignmentStatut.planifie
    override: bool = False
    override_reason: str | None = None


class AssignmentUpdateRequest(BaseModel):
    type_horaire_id: int | None = None
    statut: AssignmentStatut | None = None
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    override: bool = False
    override_reason: str | None = None


class AssignmentCheckRequest(BaseModel):
    user_id: int
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int
    statut: AssignmentStatut = AssignmentStatut.planifie
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    assignment_id: int | None = None


class AssignmentConflictOut(BaseModel):
    code: str
    detail: str
    context: dict[str, Any] = Field(default_factory=dict)


class AssignmentCheckOut(BaseModel):
    has_conflicts: bool
    conflicts: list[AssignmentConflictOut]
