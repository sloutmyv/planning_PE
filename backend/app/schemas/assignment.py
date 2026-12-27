"""Schémas Pydantic pour l'édition unitaire et en masse des affectations."""
import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.models.assignment import AssignmentStatut, DemiJournee
from app.schemas.planning import AssignmentOut


class AssignmentCreateRequest(BaseModel):
    user_id: int
    date: datetime.date
    date_fin: datetime.date | None = None
    demi_journee: DemiJournee | None = None
    type_horaire_id: int | None = None
    plan_journalier_id: int | None = None
    equipe_id: int | None = None
    poste_id: int | None = None
    equipe_poste_id: int | None = None
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    statut: AssignmentStatut = AssignmentStatut.planifie
    override: bool = False
    override_reason: str | None = None
    description: str | None = Field(default=None, max_length=500)
    replace_existing: bool = True
    check_conflicts: bool = True

    @model_validator(mode="after")
    def validate_date_range(self) -> "AssignmentCreateRequest":
        if self.date_fin is not None:
            if self.date_fin < self.date:
                raise ValueError(
                    "La date de fin doit être postérieure ou égale à la date de début"
                )
            if (self.date_fin - self.date).days > 366:
                raise ValueError("La période ne peut pas dépasser 366 jours")
        if self.plan_journalier_id is None:
            if self.demi_journee is None:
                raise ValueError(
                    "La demi-journée est obligatoire hors roulement journalier"
                )
            if self.type_horaire_id is None:
                raise ValueError(
                    "Le type d'horaire est obligatoire hors roulement journalier"
                )
        return self


class AssignmentUpdateRequest(BaseModel):
    type_horaire_id: int | None = None
    plan_journalier_id: int | None = None
    apply_to_group: bool = False
    statut: AssignmentStatut | None = None
    date_debut: datetime.date | None = None
    date_fin: datetime.date | None = None
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    override: bool = False
    override_reason: str | None = None
    description: str | None = Field(default=None, max_length=500)
    check_conflicts: bool = True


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
    type_horaire_id: int | None = None
    plan_journalier_id: int | None = None
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    ecraser_existants: bool = False
    mode: Literal["per_day", "continuous"] = "per_day"
    description: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_bulk_request(self) -> "AssignmentBulkCreateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 366:
            raise ValueError("La période ne peut pas dépasser 366 jours")
        if self.plan_journalier_id is not None:
            self.demi_journees = list(dict.fromkeys(self.demi_journees))
            return self
        if self.type_horaire_id is None:
            raise ValueError(
                "Le type d'horaire est obligatoire hors roulement journalier"
            )
        if self.mode == "per_day":
            if not self.demi_journees:
                raise ValueError("Veuillez sélectionner au moins une demi-journée")
            self.demi_journees = list(dict.fromkeys(self.demi_journees))
        else:
            self.demi_journees = list(dict.fromkeys(self.demi_journees))
            start_dt = datetime.datetime.combine(
                self.date_debut, self.heure_debut or datetime.time(7, 0)
            )
            end_dt = datetime.datetime.combine(
                self.date_fin, self.heure_fin or datetime.time(19, 0)
            )
            if end_dt <= start_dt:
                raise ValueError(
                    "La date et l'heure de fin doivent être postérieures au début"
                )
        return self


class AssignmentBulkCreateOut(BaseModel):
    created: int
    updated: int
    skipped: int
    assignments: list[AssignmentOut]
