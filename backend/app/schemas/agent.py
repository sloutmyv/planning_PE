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
    "manager",
    "cadre",
    "acces_planning",
    "eligible_derogation_60h",
    "quotite",
    "contrat_heures",
    "is_cadre_astreinte",
    "is_chef_centrale",
    "is_delegataire_chef",
    "is_top5",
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
    role: UserRole = UserRole.user
    statut: UserStatut = UserStatut.executant
    type_agent: TypeAgent = TypeAgent.enercal
    manager: bool = False
    cadre: bool = False
    acces_planning: AccesPlanning = AccesPlanning.lecture_seul
    eligible_derogation_60h: bool = False
    quotite: int = Field(default=100, ge=1, le=100)
    contrat_heures: int = Field(default=2100, gt=0)
    is_cadre_astreinte: bool = False
    is_chef_centrale: bool = False
    is_delegataire_chef: bool = False
    is_top5: bool = False
    date_depart: date | None = None
    site_id: int | None = None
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
    manager: bool | None = None
    cadre: bool | None = None
    acces_planning: AccesPlanning | None = None
    eligible_derogation_60h: bool | None = None
    quotite: int | None = Field(default=None, ge=1, le=100)
    contrat_heures: int | None = Field(default=None, gt=0)
    is_cadre_astreinte: bool | None = None
    is_chef_centrale: bool | None = None
    is_delegataire_chef: bool | None = None
    is_top5: bool | None = None
    date_depart: date | None = None
    site_id: int | None = None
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
    manager: bool
    cadre: bool
    acces_planning: AccesPlanning
    eligible_derogation_60h: bool
    quotite: int
    contrat_heures: int
    is_cadre_astreinte: bool
    is_chef_centrale: bool
    is_delegataire_chef: bool
    is_top5: bool
    date_depart: date | None = None
    site_id: int | None = None
    site_nom: str | None = None
    departement_id: int | None = None
    departement_nom: str | None = None
    equipe_id: int | None = None
    equipe_nom: str | None = None
    is_local_account: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
