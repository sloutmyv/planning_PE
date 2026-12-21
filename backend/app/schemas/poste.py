"""Schémas Pydantic pour la ressource Poste (indépendant des équipes)."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import normalize_optional_str, validate_optional_hex_color


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class PosteBase(BaseModel):
    code: str = Field(..., max_length=20)
    nom: str = Field(..., max_length=100)
    description: str | None = None
    couleur: str | None = None
    date_cloture: date | None = None

    @field_validator("code", mode="before")
    @classmethod
    def validate_code(cls, value: str) -> str:
        return _validate_non_empty_str(value, "code")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @field_validator("couleur", mode="before")
    @classmethod
    def validate_couleur(cls, value: str | None) -> str | None:
        return validate_optional_hex_color(value)


class PosteCreate(PosteBase):
    pass


class PosteUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    nom: str | None = Field(default=None, max_length=100)
    description: str | None = None
    couleur: str | None = None
    date_cloture: date | None = None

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

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @field_validator("couleur", mode="before")
    @classmethod
    def validate_couleur(cls, value: str | None) -> str | None:
        return validate_optional_hex_color(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "PosteUpdate":
        for field_name in ("code", "nom"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class PosteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str
    description: str | None = None
    couleur: str | None = None
    date_cloture: date | None = None
    created_at: datetime
    updated_at: datetime
