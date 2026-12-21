"""Schémas Pydantic pour la ressource Site."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import normalize_optional_str


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


def _validate_timezone(value: str) -> str:
    stripped = _validate_non_empty_str(value, "fuseau_horaire")
    if not isinstance(stripped, str):
        return stripped
    try:
        ZoneInfo(stripped)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Fuseau horaire IANA invalide : {stripped}") from exc
    return stripped


class SiteBase(BaseModel):
    code: str = Field(..., max_length=10)
    nom: str = Field(..., max_length=100)
    fuseau_horaire: str = Field(default="Pacific/Noumea", max_length=64)
    adresse: str | None = None

    @field_validator("code", mode="before")
    @classmethod
    def validate_code(cls, value: str) -> str:
        return _validate_non_empty_str(value, "code")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("fuseau_horaire", mode="before")
    @classmethod
    def validate_fuseau_horaire(cls, value: str) -> str:
        return _validate_timezone(value)

    @field_validator("adresse", mode="before")
    @classmethod
    def validate_adresse(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)


class SiteCreate(SiteBase):
    pass


class SiteUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=10)
    nom: str | None = Field(default=None, max_length=100)
    fuseau_horaire: str | None = Field(default=None, max_length=64)
    adresse: str | None = None

    @field_validator("code", mode="before")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "code")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("fuseau_horaire", mode="before")
    @classmethod
    def validate_fuseau_horaire(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_timezone(value)

    @field_validator("adresse", mode="before")
    @classmethod
    def validate_adresse(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "SiteUpdate":
        for field_name in ("code", "nom", "fuseau_horaire"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class SiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str
    fuseau_horaire: str
    adresse: str | None = None
    created_at: datetime
    updated_at: datetime
