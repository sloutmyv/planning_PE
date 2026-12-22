"""Schémas Pydantic pour la génération et la consultation du planning."""
import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.assignment import AssignmentStatut, DemiJournee

JoursFeriesMode = Literal["poste", "tous", "aucun"]


class PlanningConflictOut(BaseModel):
    code: str
    detail: str
    date: datetime.date | None = None
    user_id: int | None = None
    demi_journee: str | None = None
    poste_id: int | None = None


class PlanningGenerateRequest(BaseModel):
    equipe_id: int
    date_debut: datetime.date
    date_fin: datetime.date
    jours_feries_mode: JoursFeriesMode = "poste"
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_period(self) -> "PlanningGenerateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 730:
            raise ValueError(
                "La période de génération ne peut pas dépasser 730 jours"
            )
        return self


class PlanningGenerateOut(BaseModel):
    equipe_id: int
    date_debut: datetime.date
    date_fin: datetime.date
    dry_run: bool
    generated: int
    holidays_applied: int
    skipped_existing: int
    conflicts: list[PlanningConflictOut]


class PlanningRegenerateRequest(BaseModel):
    equipe_id: int
    date_debut: datetime.date
    date_fin: datetime.date | None = None
    conserver_modifications: bool = True
    jours_feries_mode: JoursFeriesMode = "poste"
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_period(self) -> "PlanningRegenerateRequest":
        if self.date_fin is not None:
            if self.date_fin < self.date_debut:
                raise ValueError(
                    "La date de fin doit être postérieure ou égale à la date de début"
                )
            if (self.date_fin - self.date_debut).days > 730:
                raise ValueError(
                    "La période de régénération ne peut pas dépasser 730 jours"
                )
        return self


class PlanningRegenerateOut(BaseModel):
    equipe_id: int
    date_debut: datetime.date
    date_fin: datetime.date
    conserver_modifications: bool
    jours_feries_mode: JoursFeriesMode
    dry_run: bool
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    holidays_applied: int
    regenerated: int
    conflicts: list[PlanningConflictOut]


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    equipe_id: int | None
    equipe_nom: str | None
    poste_id: int | None
    poste_nom: str | None
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    plan_journalier_id: int | None
    heure_debut: datetime.time | None
    heure_fin: datetime.time | None
    statut: AssignmentStatut
    is_manual: bool
    override_reason: str | None
    created_at: datetime.datetime
    updated_at: datetime.datetime
