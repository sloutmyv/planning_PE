"""Schémas Pydantic pour la gestion des affectations périodiques (agent-poste et plan-poste)."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.schemas.common import PaginatedResponse

AffectationStatus = Literal["active", "upcoming", "past"]


class AffectationAgentPosteCreate(BaseModel):
    """Création d'une affectation périodique agent-poste."""

    user_id: int
    equipe_id: int
    poste_id: int | None = None
    equipe_poste_id: int | None = None
    date_debut: date
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AffectationAgentPosteCreate":
        if self.equipe_poste_id is None and self.poste_id is None:
            raise ValueError(
                "Le champ 'equipe_poste_id' ou 'poste_id' doit être renseigné"
            )
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationAgentPosteUpdate(BaseModel):
    """Mise à jour des dates d'une affectation périodique agent-poste."""

    date_debut: date | None = None
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "AffectationAgentPosteUpdate":
        if "date_debut" in self.model_fields_set and self.date_debut is None:
            raise ValueError("Le champ 'date_debut' ne peut pas être nul")
        if (
            self.date_debut is not None
            and self.date_fin is not None
            and self.date_fin < self.date_debut
        ):
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationAgentPosteOut(BaseModel):
    """Représentation détaillée d'une affectation périodique agent-poste."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    service_id: int
    service_nom: str
    departement_id: int
    departement_nom: str
    equipe_id: int
    equipe_nom: str
    equipe_poste_id: int
    poste_id: int
    poste_nom: str
    poste_ordre: int | None = None
    date_debut: date
    date_fin: date | None = None
    status: AffectationStatus
    active: bool
    created_at: datetime
    updated_at: datetime


class AffectationPlanPosteCreate(BaseModel):
    """Création d'une affectation périodique plan-poste."""

    plan_roulement_id: int
    equipe_id: int
    poste_id: int | None = None
    equipe_poste_id: int | None = None
    date_debut: date
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AffectationPlanPosteCreate":
        if self.equipe_poste_id is None and self.poste_id is None:
            raise ValueError(
                "Le champ 'equipe_poste_id' ou 'poste_id' doit être renseigné"
            )
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationPlanPosteUpdate(BaseModel):
    """Mise à jour des dates d'une affectation périodique plan-poste."""

    date_debut: date | None = None
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "AffectationPlanPosteUpdate":
        if "date_debut" in self.model_fields_set and self.date_debut is None:
            raise ValueError("Le champ 'date_debut' ne peut pas être nul")
        if (
            self.date_debut is not None
            and self.date_fin is not None
            and self.date_fin < self.date_debut
        ):
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AffectationPlanPosteOut(BaseModel):
    """Représentation détaillée d'une affectation périodique plan-poste."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_roulement_id: int
    plan_roulement_nom: str
    plan_duree_semaines: int
    service_id: int
    service_nom: str
    departement_id: int
    departement_nom: str
    equipe_id: int
    equipe_nom: str
    equipe_poste_id: int
    poste_id: int
    poste_nom: str
    poste_ordre: int | None = None
    date_debut: date
    date_fin: date | None = None
    status: AffectationStatus
    active: bool
    created_at: datetime
    updated_at: datetime


class AffectationsListOut(BaseModel):
    """Réponse combinée paginée des affectations agent-poste et plan-poste."""

    agent_postes: PaginatedResponse[AffectationAgentPosteOut]
    plan_postes: PaginatedResponse[AffectationPlanPosteOut]
