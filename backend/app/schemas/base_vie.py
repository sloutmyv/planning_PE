"""Schémas Pydantic pour la Base Vie : chambres, affectations et mises à blanc (Bloc 6.3)."""
import datetime as dt
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.mise_a_blanc import MiseABlancStatut
from app.schemas.common import normalize_optional_str


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class ChambreCreate(BaseModel):
    """Création d'une chambre de base vie."""

    nom: str = Field(..., max_length=100)
    service_id: int
    actif: bool = True

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")


class ChambreUpdate(BaseModel):
    """Mise à jour d'une chambre de base vie."""

    nom: str | None = Field(default=None, max_length=100)
    service_id: int | None = None
    actif: bool | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "ChambreUpdate":
        for field_name in ("nom", "service_id", "actif"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class ChambreOut(BaseModel):
    """Représentation détaillée d'une chambre de base vie."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    service_id: int
    service_nom: str
    service_code: str
    actif: bool
    created_at: datetime
    updated_at: datetime


class AffectationAgentChambreCreate(BaseModel):
    """Création d'une affectation périodique agent → chambre."""

    user_id: int
    chambre_id: int
    date_debut: date
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AffectationAgentChambreCreate":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationAgentChambreUpdate(BaseModel):
    """Mise à jour d'une affectation périodique agent → chambre."""

    chambre_id: int | None = None
    date_debut: date | None = None
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "AffectationAgentChambreUpdate":
        for field_name in ("chambre_id", "date_debut"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        if (
            self.date_debut is not None
            and self.date_fin is not None
            and self.date_fin < self.date_debut
        ):
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationAgentChambreOut(BaseModel):
    """Représentation détaillée d'une affectation périodique agent → chambre."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    service_id: int
    service_nom: str
    chambre_id: int
    chambre_nom: str
    date_debut: date
    date_fin: date | None = None
    status: Literal["active", "upcoming", "past"]
    active: bool
    created_at: datetime
    updated_at: datetime


class MiseABlancOut(BaseModel):
    """Représentation détaillée d'une mise à blanc de chambre."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    chambre_id: int
    chambre_nom: str
    service_id: int
    service_nom: str
    user_id: int | None = None
    user_matricule: str | None = None
    user_nom: str | None = None
    user_prenom: str | None = None
    date: dt.date
    statut: MiseABlancStatut
    is_manual: bool
    commentaire: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class BaseVieGenerateRequest(BaseModel):
    """Paramètres de génération automatique des mises à blanc sur une période."""

    service_id: int
    date_debut: dt.date
    date_fin: dt.date
    equipe_ids: list[int] | None = None
    conserver_modifications: bool = True
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> "BaseVieGenerateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 366:
            raise ValueError(
                "La période de génération base vie ne peut pas dépasser 366 jours"
            )
        if self.equipe_ids is not None:
            if not self.equipe_ids:
                raise ValueError("Veuillez sélectionner au moins une équipe")
            self.equipe_ids = list(dict.fromkeys(self.equipe_ids))
        return self


class BaseVieGenerateOut(BaseModel):
    """Bilan de génération (ou simulation dry_run) des mises à blanc."""

    service_id: int
    date_debut: dt.date
    date_fin: dt.date
    dry_run: bool
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    skipped_no_chambre: int
    total_targeted: int


class MiseABlancCreate(BaseModel):
    """Création manuelle d'une mise à blanc de chambre."""

    chambre_id: int
    service_id: int
    date: dt.date
    user_id: int | None = None
    statut: MiseABlancStatut = MiseABlancStatut.planifie
    commentaire: str | None = None

    @field_validator("commentaire", mode="before")
    @classmethod
    def validate_commentaire(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)


class MiseABlancUpdate(BaseModel):
    """Modification manuelle d'une mise à blanc existante."""

    statut: MiseABlancStatut | None = None
    user_id: int | None = None
    commentaire: str | None = None

    @field_validator("commentaire", mode="before")
    @classmethod
    def validate_commentaire(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "MiseABlancUpdate":
        if "statut" in self.model_fields_set and self.statut is None:
            raise ValueError("Le champ 'statut' ne peut pas être nul")
        return self
