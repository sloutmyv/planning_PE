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


def _validate_manager_ids(value: list[int] | None) -> list[int] | None:
    if value is None:
        return None
    cleaned: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1:
            raise ValueError("Chaque identifiant de manager doit être un entier positif")
        cleaned.append(item)
    return list(dict.fromkeys(cleaned))


class TeamBase(BaseModel):
    nom: str = Field(..., max_length=100)
    description: str | None = None
    departement_id: int
    couleur: str | None = None
    ordre: int = Field(default=10, ge=0)
    manager_id: int | None = None
    manager_ids: list[int] | None = None
    effectif_cible: int | None = Field(default=None, ge=0)

    @field_validator("manager_ids")
    @classmethod
    def validate_manager_ids(cls, value: list[int] | None) -> list[int] | None:
        return _validate_manager_ids(value)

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
    nom: str | None = Field(default=None, max_length=100)
    description: str | None = None
    departement_id: int | None = None
    couleur: str | None = None
    ordre: int | None = Field(default=None, ge=0)
    manager_id: int | None = None
    manager_ids: list[int] | None = None
    effectif_cible: int | None = Field(default=None, ge=0)

    @field_validator("manager_ids")
    @classmethod
    def validate_manager_ids(cls, value: list[int] | None) -> list[int] | None:
        return _validate_manager_ids(value)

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
        for field_name in ("nom", "departement_id", "ordre"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ '{field_name}' ne peut pas être nul")
        return self


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    description: str | None = None
    departement_id: int
    departement_nom: str | None = None
    service_id: int | None = None
    service_nom: str | None = None
    couleur: str | None = None
    ordre: int
    manager_id: int | None = None
    manager_nom: str | None = None
    manager_ids: list[int] = Field(default_factory=list)
    managers: list[ManagerOptionOut] = Field(default_factory=list)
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
    appliquer_jours_feries: bool = False


class TeamPosteOrdreUpdateRequest(BaseModel):
    ordre: int | None = Field(default=None, ge=0)
    appliquer_jours_feries: bool | None = None

    @model_validator(mode="after")
    def validate_updates(self) -> "TeamPosteOrdreUpdateRequest":
        if "ordre" in self.model_fields_set and self.ordre is None:
            raise ValueError("Le champ 'ordre' ne peut pas être nul")
        if (
            "appliquer_jours_feries" in self.model_fields_set
            and self.appliquer_jours_feries is None
        ):
            raise ValueError("Le champ 'appliquer_jours_feries' ne peut pas être nul")
        if not ({"ordre", "appliquer_jours_feries"} & self.model_fields_set):
            raise ValueError("Au moins un champ à mettre à jour doit être fourni")
        return self


class TeamPosteOrdreOut(BaseModel):
    id: int
    equipe_id: int
    poste_id: int
    ordre: int
    appliquer_jours_feries: bool = False
    synced_assignments: int = 0


class TeamPosteLinkOut(BaseModel):
    id: int
    equipe_id: int
    poste_id: int
    nom: str
    ordre: int
    appliquer_jours_feries: bool = False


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
    is_vacant_placeholder: bool = False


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
    nom: str
    ordre: int
    appliquer_jours_feries: bool = False
    agents: list[CompositionAgentOut]
    agents_historique: list[CompositionAgentOut]
    plans_roulement: list[CompositionPlanOut]
    plans_roulement_historique: list[CompositionPlanOut]
    jours_feries: list[CompositionJourFerieOut] = Field(default_factory=list)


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
