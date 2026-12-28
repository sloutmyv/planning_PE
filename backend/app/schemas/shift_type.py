"""Schémas Pydantic pour la ressource ShiftType (types d'horaire)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import validate_required_hex_color

ShiftTypeCategorie = Literal["travail", "repos", "astreinte"]


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class ShiftTypeBase(BaseModel):
    code: str = Field(..., max_length=20)
    nom: str = Field(..., max_length=100)
    couleur: str
    utilisable_dans_roulement: bool = False
    categorie: ShiftTypeCategorie | None = None
    est_heure_repos: bool = False

    @field_validator("code", mode="before")
    @classmethod
    def validate_code(cls, value: str) -> str:
        return _validate_non_empty_str(value, "code")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("couleur", mode="before")
    @classmethod
    def validate_couleur(cls, value: str) -> str:
        return validate_required_hex_color(value)

    @model_validator(mode="after")
    def sync_categorie_and_repos(self) -> "ShiftTypeBase":
        if self.categorie is not None:
            self.est_heure_repos = self.categorie == "repos"
        else:
            self.categorie = "repos" if self.est_heure_repos else "travail"
        return self


class ShiftTypeCreate(ShiftTypeBase):
    pass


class ShiftTypeUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    nom: str | None = Field(default=None, max_length=100)
    couleur: str | None = None
    utilisable_dans_roulement: bool | None = None
    categorie: ShiftTypeCategorie | None = None
    est_heure_repos: bool | None = None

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

    @field_validator("couleur", mode="before")
    @classmethod
    def validate_couleur(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_required_hex_color(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "ShiftTypeUpdate":
        for field_name in (
            "code",
            "nom",
            "couleur",
            "utilisable_dans_roulement",
            "categorie",
            "est_heure_repos",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class ShiftTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str
    couleur: str
    utilisable_dans_roulement: bool
    categorie: ShiftTypeCategorie = "travail"
    est_heure_repos: bool = False
    created_at: datetime
    updated_at: datetime
