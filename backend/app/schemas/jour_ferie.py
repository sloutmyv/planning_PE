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


def _validate_jour_mois(jour: int, mois: int) -> None:
    try:
        datetime.date(2024, mois, jour)
    except ValueError as exc:
        raise ValueError(
            f"Le couple jour={jour} / mois={mois} ne correspond pas à une date calendaire valide"
        ) from exc


def validate_jour_ferie_consistency(
    jf_type: TypeJourFerie,
    jour: int | None,
    mois: int | None,
    date_val: datetime.date | None,
) -> None:
    """Valide la cohérence entre le type de jour férié et les champs jour/mois/date."""
    if jf_type == TypeJourFerie.date_annuel:
        if jour is None or mois is None:
            raise ValueError(
                "Les champs 'jour' et 'mois' sont obligatoires pour un jour férié annuel"
            )
        if date_val is not None:
            raise ValueError(
                "Le champ 'date' doit être nul pour un jour férié annuel"
            )
        _validate_jour_mois(jour, mois)
    elif jf_type == TypeJourFerie.chome_specifique:
        if date_val is None:
            raise ValueError(
                "Le champ 'date' est obligatoire pour un jour chômé spécifique"
            )
        if jour is not None or mois is not None:
            raise ValueError(
                "Les champs 'jour' et 'mois' doivent être nuls pour un jour chômé spécifique"
            )


class JourFerieBase(BaseModel):
    nom: str = Field(..., max_length=100)
    type: TypeJourFerie = TypeJourFerie.date_annuel
    jour: int | None = Field(default=None, ge=1, le=31)
    mois: int | None = Field(default=None, ge=1, le=12)
    date: datetime.date | None = None
    service_id: int | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")


class JourFerieCreate(JourFerieBase):
    @model_validator(mode="after")
    def validate_consistency(self) -> "JourFerieCreate":
        validate_jour_ferie_consistency(
            self.type, self.jour, self.mois, self.date
        )
        return self


class JourFerieUpdate(BaseModel):
    nom: str | None = Field(default=None, max_length=100)
    type: TypeJourFerie | None = None
    jour: int | None = Field(default=None, ge=1, le=31)
    mois: int | None = Field(default=None, ge=1, le=12)
    date: datetime.date | None = None
    service_id: int | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "JourFerieUpdate":
        for field_name in ("nom", "type"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class JourFerieOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    type: TypeJourFerie
    jour: int | None = None
    mois: int | None = None
    date: datetime.date | None = None
    service_id: int | None = None
    service_nom: str | None = None
    synced_assignments: int = 0
    created_at: datetime.datetime
    updated_at: datetime.datetime
