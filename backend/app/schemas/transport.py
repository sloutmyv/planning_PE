"""Schémas Pydantic pour les référentiels et la gestion du Transport (Blocs 6.1 & 6.2)."""
import datetime as dt
from datetime import date, datetime, time
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.assignment import DemiJournee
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
    ordre: int = 1
    temps_precedent_minutes: int = 0


class TrajetArretInput(BaseModel):
    """Arrêt ordonné avec temps de route depuis l'arrêt précédent."""

    arret_navette_id: int = Field(..., ge=1)
    ordre: int | None = Field(default=None, ge=1)
    temps_precedent_minutes: int = Field(default=0, ge=0, le=1440)


class TrajetHoraireInput(BaseModel):
    """Horaire sur site avec surcharge optionnelle de l'heure de départ théorique."""

    heure_sur_site: time
    heure_depart_theorique: time | None = None


class TrajetArretPassageOut(BaseModel):
    """Heure calculée de passage d'une navette à un arrêt donné."""

    arret_navette_id: int
    arret_nom: str
    ordre: int
    heure_passage: time


class TrajetHoraireOut(BaseModel):
    """Représentation détaillée et calculée d'un horaire sur site."""

    id: int | None = None
    heure_sur_site: time
    heure_depart_theorique: time | None = None
    heure_depart_calculee: time
    heure_depart_effective: time
    is_manual_override: bool
    inherited_from_parent: bool
    heure_correspondance: time | None = None
    passages_arrets: list[TrajetArretPassageOut] = Field(default_factory=list)


class TrajetParentSummaryOut(BaseModel):
    """Résumé d'un trajet parent rattaché à un trajet fille."""

    id: int
    nom: str
    actif: bool


class TrajetEnfantSummaryOut(BaseModel):
    """Résumé d'un trajet fille rattaché à un trajet parent."""

    id: int
    nom: str
    actif: bool


def _validate_parent_trajet_ids(value: list[int] | None) -> list[int] | None:
    if value is None:
        return None
    deduped: list[int] = []
    seen: set[int] = set()
    for pid in value:
        if pid < 1:
            raise ValueError("Identifiant de trajet parent invalide")
        if pid not in seen:
            seen.add(pid)
            deduped.append(pid)
    return deduped


def _normalize_and_validate_arrets_input(
    value: list[TrajetArretInput],
) -> list[TrajetArretInput]:
    seen_ids: set[int] = set()
    seen_ordres: set[int] = set()
    has_explicit_order = any(item.ordre is not None for item in value)
    for item in value:
        if item.arret_navette_id in seen_ids:
            raise ValueError(
                "Un arrêt ne peut pas figurer deux fois dans le même trajet"
            )
        seen_ids.add(item.arret_navette_id)
        if item.ordre is not None:
            if item.ordre in seen_ordres:
                raise ValueError(
                    "Deux arrêts ne peuvent pas avoir le même numéro d'ordre"
                )
            seen_ordres.add(item.ordre)

    if has_explicit_order:
        indexed = sorted(
            enumerate(value),
            key=lambda pair: (
                pair[1].ordre if pair[1].ordre is not None else pair[0] + 1,
                pair[0],
            ),
        )
        ordered = [item for _, item in indexed]
    else:
        ordered = list(value)

    return [
        TrajetArretInput(
            arret_navette_id=item.arret_navette_id,
            ordre=idx + 1,
            temps_precedent_minutes=0 if idx == 0 else item.temps_precedent_minutes,
        )
        for idx, item in enumerate(ordered)
    ]


def _validate_horaires_input(
    value: list[TrajetHoraireInput],
) -> list[TrajetHoraireInput]:
    seen_minutes: set[tuple[int, int]] = set()
    for item in value:
        key = (item.heure_sur_site.hour, item.heure_sur_site.minute)
        if key in seen_minutes:
            raise ValueError(
                "Une même heure sur site ne peut pas figurer deux fois sur un trajet"
            )
        seen_minutes.add(key)
    return sorted(value, key=lambda item: item.heure_sur_site)


class TrajetCreate(BaseModel):
    """Création d'un trajet navette."""

    nom: str = Field(..., max_length=100)
    direction: DirectionTrajet
    arrets_ordonnes: list[int] = Field(default_factory=list)
    arrets: list[TrajetArretInput] | None = None
    heure_depart: time | None = None
    horaires: list[TrajetHoraireInput] | None = None
    parent_trajet_id: int | None = None
    parent_trajet_ids: list[int] | None = None
    temps_vers_service_minutes: int = Field(default=0, ge=0, le=1440)
    service_id: int
    actif: bool = True

    @field_validator("parent_trajet_ids")
    @classmethod
    def validate_parent_trajet_ids(cls, value: list[int] | None) -> list[int] | None:
        return _validate_parent_trajet_ids(value)

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("arrets_ordonnes")
    @classmethod
    def validate_arrets_ordonnes(cls, value: list[int]) -> list[int]:
        return _validate_arrets_ordonnes(value)

    @field_validator("arrets")
    @classmethod
    def validate_arrets(
        cls, value: list[TrajetArretInput] | None
    ) -> list[TrajetArretInput] | None:
        if value is None:
            return None
        return _normalize_and_validate_arrets_input(value)

    @field_validator("horaires")
    @classmethod
    def validate_horaires(
        cls, value: list[TrajetHoraireInput] | None
    ) -> list[TrajetHoraireInput] | None:
        if value is None:
            return None
        return _validate_horaires_input(value)


class TrajetUpdate(BaseModel):
    """Mise à jour d'un trajet navette."""

    nom: str | None = Field(default=None, max_length=100)
    direction: DirectionTrajet | None = None
    arrets_ordonnes: list[int] | None = None
    arrets: list[TrajetArretInput] | None = None
    heure_depart: time | None = None
    horaires: list[TrajetHoraireInput] | None = None
    parent_trajet_id: int | None = None
    parent_trajet_ids: list[int] | None = None
    temps_vers_service_minutes: int | None = Field(default=None, ge=0, le=1440)
    service_id: int | None = None
    actif: bool | None = None

    @field_validator("parent_trajet_ids")
    @classmethod
    def validate_parent_trajet_ids(cls, value: list[int] | None) -> list[int] | None:
        return _validate_parent_trajet_ids(value)

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("arrets_ordonnes")
    @classmethod
    def validate_arrets_ordonnes(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        return _validate_arrets_ordonnes(value)

    @field_validator("arrets")
    @classmethod
    def validate_arrets(
        cls, value: list[TrajetArretInput] | None
    ) -> list[TrajetArretInput] | None:
        if value is None:
            return None
        return _normalize_and_validate_arrets_input(value)

    @field_validator("horaires")
    @classmethod
    def validate_horaires(
        cls, value: list[TrajetHoraireInput] | None
    ) -> list[TrajetHoraireInput] | None:
        if value is None:
            return None
        return _validate_horaires_input(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "TrajetUpdate":
        for field_name in (
            "nom",
            "direction",
            "arrets_ordonnes",
            "arrets",
            "horaires",
            "temps_vers_service_minutes",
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
    parent_trajet_id: int | None = None
    parent_trajet_nom: str | None = None
    parent_trajet_ids: list[int] = Field(default_factory=list)
    parents: list[TrajetParentSummaryOut] = Field(default_factory=list)
    enfants: list[TrajetEnfantSummaryOut] = Field(default_factory=list)
    temps_vers_service_minutes: int = 0
    duree_totale_minutes: int = 0
    horaires: list[TrajetHoraireOut] = Field(default_factory=list)
    horaires_effectifs: list[TrajetHoraireOut] = Field(default_factory=list)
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
    close_previous: bool = False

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


AutoGenerateFrequency = Literal["daily", "every_12h", "every_6h", "weekly"]


class TransportConfigUpsert(BaseModel):
    """Création ou mise à jour partielle de la configuration transport d'un service."""

    email_transporteur: str | None = Field(default=None, max_length=255)
    email_interne: str | None = Field(default=None, max_length=255)
    actif: bool | None = None
    auto_generate_enabled: bool | None = None
    auto_generate_frequency: AutoGenerateFrequency | None = None
    auto_generate_time: time | None = None
    auto_generate_weekday: int | None = Field(default=None, ge=0, le=6)
    horizon_mois: int | None = Field(default=None, ge=1, le=6)
    purge_previous_months: bool | None = None

    @field_validator("email_transporteur", "email_interne", mode="before")
    @classmethod
    def validate_emails(cls, value: str | None) -> str | None:
        return _validate_optional_email(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "TransportConfigUpsert":
        for field_name in (
            "actif",
            "auto_generate_enabled",
            "auto_generate_frequency",
            "auto_generate_time",
            "horizon_mois",
            "purge_previous_months",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class TransportConfigOut(BaseModel):
    """Configuration transport d'un service (avec valeurs par défaut si absente)."""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    service_id: int
    service_code: str
    service_nom: str
    service_fuseau_horaire: str = "Pacific/Noumea"
    email_transporteur: str | None = None
    email_interne: str | None = None
    actif: bool
    auto_generate_enabled: bool = True
    auto_generate_frequency: AutoGenerateFrequency = "daily"
    auto_generate_time: time = time(0, 0)
    auto_generate_weekday: int | None = 0
    horizon_mois: int = 2
    purge_previous_months: bool = True
    last_auto_generated_at: datetime | None = None
    last_auto_generate_summary: str | None = None
    next_auto_generate_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TransportAutoGenerateRunRequest(BaseModel):
    """Exécution immédiate (bypass) de la génération automatique des navettes."""

    service_id: int | None = None
    conserver_modifications: bool = True


class TransportAutoGenerateServiceResultOut(BaseModel):
    """Résultat de la génération automatique immédiate pour un service."""

    service_id: int
    service_nom: str
    date_debut: dt.date
    date_fin: dt.date
    purged_old: int
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    skipped_no_arret: int
    skipped_no_trajet: int = 0
    unmatched_samples: list[str] = Field(default_factory=list)
    total_targeted: int
    last_auto_generated_at: dt.datetime
    summary: str


class TransportAutoGenerateRunOut(BaseModel):
    """Réponse globale de la régénération automatique immédiate."""

    results: list[TransportAutoGenerateServiceResultOut] = Field(default_factory=list)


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
    heure_sur_site: dt.time | None = None
    display_date: dt.date | None = None
    display_demi_journee: DemiJournee | None = None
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
    skipped_no_trajet: int = 0
    unmatched_samples: list[str] = Field(default_factory=list)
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
    heure_sur_site: dt.time | None = None
    display_date: dt.date | None = None
    display_demi_journee: DemiJournee | None = None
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
    heure_sur_site: dt.time | None = None
    display_date: dt.date | None = None
    display_demi_journee: DemiJournee | None = None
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


# ---------------------------------------------------------------------------
# Listes journalières de transport regroupées
# ---------------------------------------------------------------------------


class DailyTransportPassengerOut(BaseModel):
    transport_id: int
    user_id: int
    matricule: str
    nom: str
    prenom: str
    equipe_nom: str | None = None
    statut: TransportStatut
    heure_estimee: dt.time | None = None
    is_manual: bool
    commentaire: str | None = None


class DailyTransportArretOut(BaseModel):
    arret_navette_id: int
    arret_nom: str
    ordre: int
    heure_passage: dt.time | None = None
    passagers: list[DailyTransportPassengerOut] = Field(default_factory=list)


class DailyTransportTrajetOut(BaseModel):
    trajet_id: int | None = None
    trajet_nom: str
    direction: DirectionTrajet
    heure_depart: dt.time | None = None
    is_child: bool = False
    parent_trajet_ids: list[int] = Field(default_factory=list)
    correspondance_count: int = 0
    correspondance_sources: list[str] = Field(default_factory=list)
    total_passagers: int = 0
    arrets: list[DailyTransportArretOut] = Field(default_factory=list)


class DailyTransportSlotOut(BaseModel):
    type: TypeTransport
    direction: DirectionTrajet
    heure_sur_site: dt.time | None = None
    is_past: bool = False
    total_passagers: int = 0
    trajets: list[DailyTransportTrajetOut] = Field(default_factory=list)


class DailyTransportDayOut(BaseModel):
    date: dt.date
    temporal_status: Literal["past", "today", "future"] = "future"
    total_passagers: int = 0
    creneaux: list[DailyTransportSlotOut] = Field(default_factory=list)
