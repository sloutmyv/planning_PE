"""Schémas Pydantic pour l'édition unitaire et en masse des affectations."""
import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.models.assignment import AssignmentStatut, DemiJournee
from app.schemas.planning import AssignmentOut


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
    replace_existing: bool = True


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
    replace_mode: Literal["auto", "add", "replace"] = "auto"


class AssignmentConflictOut(BaseModel):
    code: str
    detail: str
    context: dict[str, Any] = Field(default_factory=dict)


class AssignmentCheckOut(BaseModel):
    has_conflicts: bool
    conflicts: list[AssignmentConflictOut]


class AssignmentBulkCreateRequest(BaseModel):
    user_id: int
    date_debut: datetime.date
    date_fin: datetime.date
    demi_journees: list[DemiJournee] = [DemiJournee.jour]
    type_horaire_id: int
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    ecraser_existants: bool = False

    @model_validator(mode="after")
    def validate_bulk_request(self) -> "AssignmentBulkCreateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 366:
            raise ValueError("La période ne peut pas dépasser 366 jours")
        if not self.demi_journees:
            raise ValueError("Veuillez sélectionner au moins une demi-journée")
        self.demi_journees = list(dict.fromkeys(self.demi_journees))
        return self


class AssignmentBulkCreateOut(BaseModel):
    created: int
    updated: int
    skipped: int
    assignments: list[AssignmentOut]
