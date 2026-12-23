"""Schémas Pydantic pour les référentiels et la gestion du Transport (Blocs 6.1 & 6.2)."""
import datetime as dt
from datetime import date, datetime, time
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.trajet import DirectionTrajet
from app.models.transport import TransportStatut, TypeTransport
from app.schemas.common import normalize_optional_str

_SIMPLE_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


def _validate_arrets_ordonnes(value: list[int]) -> list[int]:
    if any(item < 1 for item in value):
        raise ValueError("Les identifiants d'arrêts doivent être supérieurs ou égaux à 1")
    if len(value) != len(set(value)):
        raise ValueError("Un arrêt ne peut pas figurer deux fois dans le même trajet")
    return value


def _validate_optional_email(value: str | None) -> str | None:
    normalized = normalize_optional_str(value)
    if normalized is None:
        return None
    if not _SIMPLE_EMAIL_RE.match(normalized):
        raise ValueError("Adresse e-mail invalide")
    local, domain = normalized.split("@", 1)
    if (
        not local
        or not domain
        or domain.startswith(".")
        or domain.endswith(".")
        or ".." in domain
    ):
        raise ValueError("Adresse e-mail invalide")
    return normalized


class ArretNavetteCreate(BaseModel):
    """Création d'un arrêt navette."""

    nom: str = Field(..., max_length=100)
    adresse: str | None = None
    service_id: int
    actif: bool = True

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("adresse", mode="before")
    @classmethod
    def validate_adresse(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)


class ArretNavetteUpdate(BaseModel):
    """Mise à jour d'un arrêt navette."""

    nom: str | None = Field(default=None, max_length=100)
    adresse: str | None = None
    service_id: int | None = None
    actif: bool | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("adresse", mode="before")
    @classmethod
    def validate_adresse(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "ArretNavetteUpdate":
        for field_name in ("nom", "service_id", "actif"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class ArretNavetteOut(BaseModel):
    """Représentation détaillée d'un arrêt navette."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    adresse: str | None = None
    service_id: int
    service_nom: str
    service_code: str
    actif: bool
    created_at: datetime
    updated_at: datetime


class TrajetArretDetailOut(BaseModel):
    """Résumé d'un arrêt dans l'itinéraire ordonné d'un trajet."""

    id: int
    nom: str
    actif: bool


class TrajetCreate(BaseModel):
    """Création d'un trajet navette."""

    nom: str = Field(..., max_length=100)
    direction: DirectionTrajet
    arrets_ordonnes: list[int] = Field(default_factory=list)
    heure_depart: time | None = None
    service_id: int
    actif: bool = True

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("arrets_ordonnes")
    @classmethod
    def validate_arrets(cls, value: list[int]) -> list[int]:
        return _validate_arrets_ordonnes(value)


class TrajetUpdate(BaseModel):
    """Mise à jour d'un trajet navette."""

    nom: str | None = Field(default=None, max_length=100)
    direction: DirectionTrajet | None = None
    arrets_ordonnes: list[int] | None = None
    heure_depart: time | None = None
    service_id: int | None = None
    actif: bool | None = None

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("arrets_ordonnes")
    @classmethod
    def validate_arrets(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        return _validate_arrets_ordonnes(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "TrajetUpdate":
        for field_name in (
            "nom",
            "direction",
            "arrets_ordonnes",
            "service_id",
            "actif",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class TrajetOut(BaseModel):
    """Représentation détaillée d'un trajet navette."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    direction: DirectionTrajet
    arrets_ordonnes: list[int]
    arrets_details: list[TrajetArretDetailOut]
    heure_depart: time | None = None
    service_id: int
    service_nom: str
    actif: bool
    created_at: datetime
    updated_at: datetime


class AffectationAgentArretCreate(BaseModel):
    """Création d'une affectation périodique agent → arrêt navette."""

    user_id: int
    arret_navette_id: int
    date_debut: date
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AffectationAgentArretCreate":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationAgentArretUpdate(BaseModel):
    """Mise à jour d'une affectation périodique agent → arrêt navette."""

    arret_navette_id: int | None = None
    date_debut: date | None = None
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "AffectationAgentArretUpdate":
        for field_name in ("arret_navette_id", "date_debut"):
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


class AffectationAgentArretOut(BaseModel):
    """Représentation détaillée d'une affectation périodique agent → arrêt navette."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    service_id: int
    service_nom: str
    arret_navette_id: int
    arret_navette_nom: str
    date_debut: date
    date_fin: date | None = None
    status: Literal["active", "upcoming", "past"]
    active: bool
    created_at: datetime
    updated_at: datetime


class TransportConfigUpsert(BaseModel):
    """Création ou mise à jour de la configuration transport d'un service."""

    email_transporteur: str | None = Field(default=None, max_length=255)
    email_interne: str | None = Field(default=None, max_length=255)
    actif: bool = True

    @field_validator("email_transporteur", "email_interne", mode="before")
    @classmethod
    def validate_emails(cls, value: str | None) -> str | None:
        return _validate_optional_email(value)

    @model_validator(mode="after")
    def reject_null_actif(self) -> "TransportConfigUpsert":
        if "actif" in self.model_fields_set and self.actif is None:
            raise ValueError("Le champ 'actif' ne peut pas être nul")
        return self


class TransportConfigOut(BaseModel):
    """Configuration transport d'un service (avec valeurs par défaut si absente)."""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    service_id: int
    service_code: str
    service_nom: str
    email_transporteur: str | None = None
    email_interne: str | None = None
    actif: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# Transports générés et manuels (Bloc 6.2)
# ---------------------------------------------------------------------------


class TransportOut(BaseModel):
    """Représentation détaillée d'un trajet transport d'un agent."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    equipe_id: int | None = None
    equipe_nom: str | None = None
    service_id: int
    service_nom: str
    date: dt.date
    type: TypeTransport
    arret_navette_id: int
    arret_navette_nom: str
    trajet_id: int | None = None
    trajet_nom: str | None = None
    statut: TransportStatut
    heure_estimee: dt.time | None = None
    is_manual: bool
    commentaire: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class TransportGenerateRequest(BaseModel):
    """Paramètres de génération automatique des transports sur une période."""

    service_id: int
    date_debut: dt.date
    date_fin: dt.date
    equipe_ids: list[int] | None = None
    conserver_modifications: bool = True
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> "TransportGenerateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 366:
            raise ValueError(
                "La période de génération transport ne peut pas dépasser 366 jours"
            )
        if self.equipe_ids is not None:
            if not self.equipe_ids:
                raise ValueError("Veuillez sélectionner au moins une équipe")
            self.equipe_ids = list(dict.fromkeys(self.equipe_ids))
        return self


class TransportGenerateOut(BaseModel):
    """Bilan de génération (ou simulation dry_run) des transports."""

    service_id: int
    date_debut: dt.date
    date_fin: dt.date
    dry_run: bool
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    skipped_no_arret: int
    total_targeted: int


class TransportCreate(BaseModel):
    """Création manuelle d'un transport pour un agent."""

    user_id: int
    service_id: int
    date: dt.date
    type: TypeTransport
    arret_navette_id: int
    trajet_id: int | None = None
    statut: TransportStatut = TransportStatut.planifie
    heure_estimee: dt.time | None = None
    commentaire: str | None = None

    @field_validator("commentaire", mode="before")
    @classmethod
    def validate_commentaire(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)


class TransportUpdate(BaseModel):
    """Modification manuelle d'un transport existant."""

    arret_navette_id: int | None = None
    trajet_id: int | None = None
    statut: TransportStatut | None = None
    heure_estimee: dt.time | None = None
    commentaire: str | None = None

    @field_validator("commentaire", mode="before")
    @classmethod
    def validate_commentaire(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "TransportUpdate":
        for field_name in ("arret_navette_id", "statut"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self
