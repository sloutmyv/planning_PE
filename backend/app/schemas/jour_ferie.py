"""Schémas Pydantic pour la ressource JourFerie."""
import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.jour_ferie import TypeJourFerie


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class JourFerieBase(BaseModel):
    nom: str = Field(..., max_length=100)
    date: datetime.date
    type: TypeJourFerie = TypeJourFerie.date_annuel
    service_id: int | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")


class JourFerieCreate(JourFerieBase):
    pass


class JourFerieUpdate(BaseModel):
    nom: str | None = Field(default=None, max_length=100)
    date: datetime.date | None = None
    type: TypeJourFerie | None = None
    service_id: int | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "JourFerieUpdate":
        for field_name in ("nom", "date", "type"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class JourFerieOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    date: datetime.date
    type: TypeJourFerie
    service_id: int | None = None
    service_nom: str | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime
