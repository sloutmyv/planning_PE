"""Schémas Pydantic pour la ressource PlanRoulement."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import normalize_optional_str


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class SequenceJour(BaseModel):
    jour: int = Field(..., ge=1, le=7)
    plan_journalier_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def coerce_legacy_plan_id(cls, value: Any) -> Any:
        if isinstance(value, dict) and "plan_journalier_ids" not in value:
            copied = dict(value)
            if "plan_journalier_id" in copied:
                pid = copied.pop("plan_journalier_id")
                copied["plan_journalier_ids"] = [pid] if pid is not None else []
            return copied
        return value

    @field_validator("plan_journalier_ids")
    @classmethod
    def validate_unique_plan_ids(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError(
                "Un roulement journalier ne peut pas être sélectionné deux fois le même jour"
            )
        return value


class SequenceSemaine(BaseModel):
    semaine: int = Field(..., ge=1, le=52)
    jours: list[SequenceJour] = Field(default_factory=list)

    @field_validator("jours")
    @classmethod
    def validate_unique_jours(cls, value: list[SequenceJour]) -> list[SequenceJour]:
        seen: set[int] = set()
        for item in value:
            if item.jour in seen:
                raise ValueError(
                    f"Le jour {item.jour} est en double dans la semaine"
                )
            seen.add(item.jour)
        return value


def validate_sequence_against_duration(
    sequence: list[SequenceSemaine],
    duree_semaines: int,
) -> None:
    """Valide l'unicité des semaines et leur cohérence avec duree_semaines."""
    seen: set[int] = set()
    for item in sequence:
        if item.semaine in seen:
            raise ValueError(
                f"La semaine {item.semaine} est en double dans la séquence"
            )
        seen.add(item.semaine)
        if not (1 <= item.semaine <= duree_semaines):
            raise ValueError(
                f"La semaine {item.semaine} dépasse la durée du roulement ({duree_semaines})"
            )


class PlanRoulementCreate(BaseModel):
    nom: str = Field(..., max_length=100)
    description: str | None = None
    temps_pause: int = Field(default=0, ge=0)
    duree_semaines: int = Field(default=1, ge=1, le=52)
    sequence: list[SequenceSemaine] = Field(default_factory=list)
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
    def validate_sequence(self) -> "PlanRoulementCreate":
        validate_sequence_against_duration(self.sequence, self.duree_semaines)
        return self


class PlanRoulementUpdate(BaseModel):
    nom: str | None = Field(default=None, max_length=100)
    description: str | None = None
    temps_pause: int | None = Field(default=None, ge=0)
    duree_semaines: int | None = Field(default=None, ge=1, le=52)
    sequence: list[SequenceSemaine] | None = None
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
    def reject_null_required(self) -> "PlanRoulementUpdate":
        for field_name in (
            "nom",
            "temps_pause",
            "duree_semaines",
            "sequence",
            "service_id",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class PlanRoulementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    description: str | None = None
    temps_pause: int
    duree_semaines: int
    sequence: list[SequenceSemaine]
    service_id: int
    service_nom: str | None = None
    created_at: datetime
    updated_at: datetime
