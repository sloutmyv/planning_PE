"""Schémas Pydantic pour la ressource Team (Équipe) et sa composition."""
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
    date_cloture: date | None = None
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
    date_cloture: date | None = None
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
        for field_name in ("code", "nom", "departement_id"):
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
    date_cloture: date | None = None
    manager_id: int | None = None
    manager_nom: str | None = None
    effectif_cible: int | None = None
    postes_count: int = 0
    agents_count: int = 0
    created_at: datetime
    updated_at: datetime


class TeamDetachLinksRequest(BaseModel):
    target_equipe_id: int | None = None


class TeamPosteAttachRequest(BaseModel):
    poste_id: int


class TeamPosteLinkOut(BaseModel):
    id: int
    equipe_id: int
    poste_id: int
    code: str
    nom: str
    couleur: str | None = None


class AgentPosteAssignRequest(BaseModel):
    user_id: int
    date_debut: date
    date_fin: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "AgentPosteAssignRequest":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        return self


class CompositionAgentOut(BaseModel):
    affectation_id: int
    user_id: int
    matricule: str
    nom: str
    prenom: str
    role: str
    date_debut: date
    date_fin: date | None = None
    active: bool


class CompositionPosteOut(BaseModel):
    id: int
    poste_id: int
    code: str
    nom: str
    couleur: str | None = None
    agents: list[CompositionAgentOut]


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
