"""Schémas Pydantic pour la ressource Agent (User)."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.user import AccesPlanning, TypeAgent, UserRole, UserStatut
from app.schemas.common import normalize_optional_str

_REQUIRED_UPDATE_FIELDS: tuple[str, ...] = (
    "matricule",
    "nom",
    "prenom",
    "role",
    "statut",
    "type_agent",
    "is_active",
)


def _validate_non_empty_str(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Le champ '{field_label}' ne peut pas être vide")
    return stripped


class AgentBase(BaseModel):
    matricule: str = Field(..., max_length=50)
    nom: str = Field(..., max_length=100)
    prenom: str = Field(..., max_length=100)
    email: str | None = Field(default=None, max_length=255)
    telephone: str | None = Field(default=None, max_length=30)
    role: UserRole = UserRole.agent
    statut: UserStatut = UserStatut.executant
    type_agent: TypeAgent = TypeAgent.enercal
    date_depart: date | None = None
    service_id: int | None = None
    departement_id: int | None = None
    equipe_id: int | None = None
    is_active: bool = True

    @field_validator("matricule", mode="before")
    @classmethod
    def validate_matricule(cls, value: str) -> str:
        return _validate_non_empty_str(value, "matricule")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "nom")

    @field_validator("prenom", mode="before")
    @classmethod
    def validate_prenom(cls, value: str) -> str:
        return _validate_non_empty_str(value, "prenom")

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @field_validator("telephone", mode="before")
    @classmethod
    def validate_telephone(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)


class AgentCreate(AgentBase):
    pass


class AgentUpdate(BaseModel):
    matricule: str | None = Field(default=None, max_length=50)
    nom: str | None = Field(default=None, max_length=100)
    prenom: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    telephone: str | None = Field(default=None, max_length=30)
    role: UserRole | None = None
    statut: UserStatut | None = None
    type_agent: TypeAgent | None = None
    date_depart: date | None = None
    service_id: int | None = None
    departement_id: int | None = None
    equipe_id: int | None = None
    is_active: bool | None = None

    @field_validator("matricule", mode="before")
    @classmethod
    def validate_matricule(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "matricule")

    @field_validator("nom", mode="before")
    @classmethod
    def validate_nom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "nom")

    @field_validator("prenom", mode="before")
    @classmethod
    def validate_prenom(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "prenom")

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @field_validator("telephone", mode="before")
    @classmethod
    def validate_telephone(cls, value: str | None) -> str | None:
        return normalize_optional_str(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "AgentUpdate":
        for field_name in _REQUIRED_UPDATE_FIELDS:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str
    email: str | None = None
    telephone: str | None = None
    role: UserRole
    statut: UserStatut
    type_agent: TypeAgent
    acces_planning: AccesPlanning
    date_depart: date | None = None
    service_id: int | None = None
    service_nom: str | None = None
    departement_id: int | None = None
    departement_nom: str | None = None
    equipe_id: int | None = None
    equipe_nom: str | None = None
    is_local_account: bool
    is_active: bool
    is_vacant_placeholder: bool = False
    created_at: datetime
    updated_at: datetime


class AgentAffectationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipe_id: int
    equipe_nom: str
    departement_id: int
    departement_nom: str
    service_id: int
    service_nom: str
    equipe_poste_id: int
    poste_id: int
    poste_nom: str
    date_debut: date
    date_fin: date | None = None
    active: bool


class AgentTransferRequest(BaseModel):
    service_id: int
    departement_id: int | None = None
    equipe_id: int | None = None
    poste_id: int | None = None
    equipe_poste_id: int | None = None
    date_effet: date

    @model_validator(mode="after")
    def validate_poste_requires_equipe(self) -> "AgentTransferRequest":
        if (
            self.poste_id is not None or self.equipe_poste_id is not None
        ) and self.equipe_id is None:
            raise ValueError(
                "Une équipe doit être sélectionnée pour affecter un poste"
            )
        return self


class AgentTransferOut(BaseModel):
    agent: AgentOut
    closed_affectations: int
    created_affectation_id: int | None = None
    effective_immediately: bool
