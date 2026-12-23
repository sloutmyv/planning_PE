"""Schémas Pydantic pour la ressource PlanRoulementJournalier."""
from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import normalize_optional_str
from app.services.time_utils import compute_plan_journalier_durations


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class PlanJournalierBase(BaseModel):
    nom: str = Field(..., max_length=100)
    description: str | None = None
    type_horaire_id: int
    heure_debut: time = time(7, 0)
    heure_fin: time = time(19, 0)
    pause_debut: time | None = None
    pause_fin: time | None = None
    service_id: int

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def validate_hours_distinct(self) -> "PlanJournalierBase":
        compute_plan_journalier_durations(
            self.heure_debut,
            self.heure_fin,
            self.pause_debut,
            self.pause_fin,
        )
        return self


class PlanJournalierCreate(PlanJournalierBase):
    pass


class PlanJournalierUpdate(BaseModel):
    nom: str | None = Field(default=None, max_length=100)
    description: str | None = None
    type_horaire_id: int | None = None
    heure_debut: time | None = None
    heure_fin: time | None = None
    pause_debut: time | None = None
    pause_fin: time | None = None
    service_id: int | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_and_equal_hours(self) -> "PlanJournalierUpdate":
        for field_name in (
            "nom",
            "type_horaire_id",
            "heure_debut",
            "heure_fin",
            "service_id",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        if (
            self.heure_debut is not None
            and self.heure_fin is not None
            and self.heure_fin == self.heure_debut
        ):
            raise ValueError(
                "L'heure de fin doit être différente de l'heure de début"
            )
        return self


class PlanJournalierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    description: str | None = None
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    type_horaire_utilisable_dans_roulement: bool
    heure_debut: time
    heure_fin: time
    pause_debut: time | None = None
    pause_fin: time | None = None
    duree_pause_minutes: int
    duree_travail_minutes: int
    service_id: int
    service_code: str
    service_nom: str
    created_at: datetime
    updated_at: datetime
