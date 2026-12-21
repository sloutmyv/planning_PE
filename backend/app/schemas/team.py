"""Schémas Pydantic pour la ressource Team (Équipe) et sa composition."""
import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import normalize_optional_str, validate_optional_hex_color


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class ManagerOptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str


class TeamBase(BaseModel):
    code: str = Field(..., max_length=20)
    nom: str = Field(..., max_length=100)
    description: str | None = None
    departement_id: int
    couleur: str | None = None
    ordre: int = Field(default=10, ge=0)
    date_cloture: datetime.date | None = None
    manager_id: int | None = None
    effectif_cible: int | None = Field(default=None, ge=0)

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


class TeamCreate(TeamBase):
    pass


class TeamUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    nom: str | None = Field(default=None, max_length=100)
    description: str | None = None
    departement_id: int | None = None
    couleur: str | None = None
    ordre: int | None = Field(default=None, ge=0)
    date_cloture: datetime.date | None = None
    manager_id: int | None = None
    effectif_cible: int | None = Field(default=None, ge=0)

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
    def reject_null_required_fields(self) -> "TeamUpdate":
        for field_name in ("code", "nom", "departement_id", "ordre"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str
    description: str | None = None
    departement_id: int
    departement_nom: str | None = None
    couleur: str | None = None
    ordre: int
    date_cloture: datetime.date | None = None
    manager_id: int | None = None
    manager_nom: str | None = None
    effectif_cible: int | None = None
    postes_count: int = 0
    agents_count: int = 0
    created_at: datetime.datetime
    updated_at: datetime.datetime


class TeamDetachLinksRequest(BaseModel):
    target_equipe_id: int | None = None


class TeamPosteAttachRequest(BaseModel):
    poste_id: int
    ordre: int = Field(default=10, ge=0)


class TeamPosteOrdreUpdateRequest(BaseModel):
    ordre: int = Field(..., ge=0)


class TeamPosteOrdreOut(BaseModel):
    id: int
    equipe_id: int
    poste_id: int
    ordre: int


class TeamPosteLinkOut(BaseModel):
    id: int
    equipe_id: int
    poste_id: int
    code: str
    nom: str
    ordre: int


class AgentPosteAssignRequest(BaseModel):
    user_id: int
    date_debut: datetime.date
    date_fin: datetime.date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AgentPosteAssignRequest":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class AgentPosteUpdateRequest(BaseModel):
    date_debut: datetime.date | None = None
    date_fin: datetime.date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "AgentPosteUpdateRequest":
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


class PlanPosteAssignRequest(BaseModel):
    plan_roulement_id: int
    date_debut: datetime.date
    date_fin: datetime.date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "PlanPosteAssignRequest":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class PlanPosteUpdateRequest(BaseModel):
    date_debut: datetime.date | None = None
    date_fin: datetime.date | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "PlanPosteUpdateRequest":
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


class EquipePosteJourFerieAttachRequest(BaseModel):
    jour_ferie_id: int


class CompositionAgentOut(BaseModel):
    affectation_id: int
    user_id: int
    matricule: str
    nom: str
    prenom: str
    role: str
    date_debut: datetime.date
    date_fin: datetime.date | None = None
    active: bool


class CompositionPlanOut(BaseModel):
    affectation_id: int
    plan_roulement_id: int
    nom: str
    duree_semaines: int
    date_debut: datetime.date
    date_fin: datetime.date | None = None
    active: bool


class CompositionJourFerieOut(BaseModel):
    id: int
    nom: str
    jour: int | None = None
    mois: int | None = None
    date: datetime.date | None = None
    type: str
    service_id: int | None = None


class CompositionPosteOut(BaseModel):
    id: int
    poste_id: int
    code: str
    nom: str
    ordre: int
    agents: list[CompositionAgentOut]
    agents_historique: list[CompositionAgentOut]
    plans_roulement: list[CompositionPlanOut]
    plans_roulement_historique: list[CompositionPlanOut]
    jours_feries: list[CompositionJourFerieOut]


class CompositionUnassignedAgentOut(BaseModel):
    id: int
    matricule: str
    nom: str
    prenom: str
    role: str


class TeamCompositionOut(BaseModel):
    team: TeamOut
    postes: list[CompositionPosteOut]
    unassigned_agents: list[CompositionUnassignedAgentOut]
