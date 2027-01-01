"""Schémas Pydantic stricts pour l'export et l'import JSON sécurisé (Bloc 5.3)."""
import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.assignment import AssignmentStatut, DemiJournee
from app.models.jour_ferie import TypeJourFerie
from app.models.user import TypeAgent, UserRole, UserStatut
from app.schemas.jour_ferie import validate_jour_ferie_consistency


class JsonExportConfig(BaseModel):
    """Paramètres non sensibles inclus dans le dump JSON."""

    model_config = ConfigDict(extra="forbid")

    app_env: str = Field(default="development", min_length=1, max_length=64)
    seuil_hebdo_heures: float = Field(default=39.0, gt=0)


class JsonExportService(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    code: str = Field(..., min_length=1, max_length=10)
    nom: str = Field(..., min_length=1, max_length=100)
    fuseau_horaire: str = Field(default="Pacific/Noumea", min_length=1, max_length=64)
    adresse: str | None = None


class JsonExportDepartement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    code: str = Field(..., min_length=1, max_length=20)
    nom: str = Field(..., min_length=1, max_length=100)
    service_id: int = Field(..., ge=1)
    ordre: int = Field(default=10, ge=0)
    date_cloture: datetime.date | None = None


class JsonExportPoste(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    nom: str = Field(..., min_length=1, max_length=100)
    description: str | None = None


class JsonExportShiftType(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    code: str = Field(..., min_length=1, max_length=20)
    nom: str = Field(..., min_length=1, max_length=100)
    couleur: str = Field(..., min_length=1, max_length=7)
    utilisable_dans_roulement: bool = False
    categorie: Literal["travail", "repos", "astreinte"] | None = None
    est_heure_repos: bool = False


class JsonExportJourFerie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    nom: str = Field(..., min_length=1, max_length=100)
    jour: int | None = Field(default=None, ge=1, le=31)
    mois: int | None = Field(default=None, ge=1, le=12)
    date: datetime.date | None = None
    type: TypeJourFerie
    service_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_consistency(self) -> "JsonExportJourFerie":
        validate_jour_ferie_consistency(self.type, self.jour, self.mois, self.date)
        return self


class JsonExportTeam(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    nom: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    departement_id: int = Field(..., ge=1)
    couleur: str | None = Field(default=None, max_length=7)
    ordre: int = Field(default=10, ge=0)
    manager_id: int | None = Field(default=None, ge=1)
    manager_ids: list[int] = Field(default_factory=list)
    effectif_cible: int | None = None

    @field_validator("manager_ids")
    @classmethod
    def validate_manager_ids(cls, value: list[int]) -> list[int]:
        cleaned: list[int] = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int) or item < 1:
                raise ValueError(
                    "Chaque identifiant de manager doit être un entier positif"
                )
            cleaned.append(item)
        return list(dict.fromkeys(cleaned))


class JsonExportUser(BaseModel):
    """Ligne utilisateur exportée : whitelist stricte sans password_hash ni secret."""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    matricule: str = Field(..., min_length=1, max_length=50)
    nom: str = Field(..., min_length=1, max_length=100)
    prenom: str = Field(..., min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    role: UserRole = UserRole.agent
    statut: UserStatut = UserStatut.executant
    type_agent: TypeAgent = TypeAgent.enercal
    date_depart: datetime.date | None = None
    photo_url: str | None = Field(default=None, max_length=500)
    telephone: str | None = Field(default=None, max_length=30)
    service_id: int | None = Field(default=None, ge=1)
    departement_id: int | None = Field(default=None, ge=1)
    equipe_id: int | None = Field(default=None, ge=1)
    is_local_account: bool = False
    is_active: bool = True
    is_vacant_placeholder: bool = False


class JsonExportPlanRoulementJournalier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    nom: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    type_horaire_id: int = Field(..., ge=1)
    heure_debut: datetime.time
    heure_fin: datetime.time
    pause_debut: datetime.time | None = None
    pause_fin: datetime.time | None = None
    service_id: int = Field(..., ge=1)


class JsonExportSequenceJour(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jour: int = Field(..., ge=1, le=7)
    plan_journalier_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def coerce_legacy_plan_id(cls, value: Any) -> Any:
        if isinstance(value, dict) and "plan_journalier_ids" not in value:
            copied = dict(value)
            if "plan_journalier_id" in copied:
                pid = copied.pop("plan_journalier_id")
                copied["plan_journalier_ids"] = [pid] if pid is not None else []
            return copied
        return value

    @field_validator("plan_journalier_ids")
    @classmethod
    def validate_plan_ids(cls, value: list[int]) -> list[int]:
        if any(pid < 1 for pid in value):
            raise ValueError("Les identifiants de plan journalier doivent être >= 1")
        if len(value) != len(set(value)):
            raise ValueError(
                "Un roulement journalier ne peut pas être sélectionné deux fois le même jour"
            )
        return value


class JsonExportSequenceSemaine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    semaine: int = Field(..., ge=1, le=52)
    jours: list[JsonExportSequenceJour] = Field(default_factory=list)

    @field_validator("jours")
    @classmethod
    def validate_unique_jours(
        cls, value: list[JsonExportSequenceJour]
    ) -> list[JsonExportSequenceJour]:
        seen: set[int] = set()
        for item in value:
            if item.jour in seen:
                raise ValueError(f"Le jour {item.jour} est en double dans la semaine")
            seen.add(item.jour)
        return value


class JsonExportPlanRoulement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    nom: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    duree_semaines: int = Field(default=1, ge=1, le=52)
    est_quart: bool = False
    sequence: list[JsonExportSequenceSemaine] = Field(default_factory=list)
    service_id: int = Field(..., ge=1)

    @model_validator(mode="after")
    def validate_sequence_duration(self) -> "JsonExportPlanRoulement":
        seen: set[int] = set()
        for item in self.sequence:
            if item.semaine in seen:
                raise ValueError(
                    f"La semaine {item.semaine} est en double dans la séquence"
                )
            seen.add(item.semaine)
            if not (1 <= item.semaine <= self.duree_semaines):
                raise ValueError(
                    f"La semaine {item.semaine} dépasse la durée du roulement ({self.duree_semaines})"
                )
        return self


class JsonExportEquipePoste(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    equipe_id: int = Field(..., ge=1)
    poste_id: int = Field(..., ge=1)
    ordre: int = Field(default=10, ge=0)
    appliquer_jours_feries: bool = False


class JsonExportEquipePosteJourFerie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    equipe_poste_id: int = Field(..., ge=1)
    jour_ferie_id: int = Field(..., ge=1)


class JsonExportAffectationAgentPoste(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    user_id: int = Field(..., ge=1)
    equipe_poste_id: int | None = Field(default=None, ge=1)
    poste_id: int = Field(..., ge=1)
    equipe_id: int = Field(..., ge=1)
    date_debut: datetime.date
    date_fin: datetime.date | None = None
    allow_multi_poste: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "JsonExportAffectationAgentPoste":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "date_fin doit être postérieure ou égale à date_debut"
            )
        return self


class JsonExportAffectationPlanPoste(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    plan_roulement_id: int = Field(..., ge=1)
    equipe_poste_id: int | None = Field(default=None, ge=1)
    poste_id: int = Field(..., ge=1)
    equipe_id: int = Field(..., ge=1)
    date_debut: datetime.date
    date_fin: datetime.date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "JsonExportAffectationPlanPoste":
        if self.date_fin is not None and self.date_fin < self.date_debut:
            raise ValueError(
                "date_fin doit être postérieure ou égale à date_debut"
            )
        return self


class JsonExportAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    user_id: int = Field(..., ge=1)
    equipe_id: int | None = Field(default=None, ge=1)
    equipe_poste_id: int | None = Field(default=None, ge=1)
    poste_id: int | None = Field(default=None, ge=1)
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int = Field(..., ge=1)
    plan_journalier_id: int | None = Field(default=None, ge=1)
    custom_group_id: str | None = Field(default=None, max_length=36)
    heure_debut: datetime.time | None = None
    heure_fin: datetime.time | None = None
    statut: AssignmentStatut = AssignmentStatut.planifie
    is_manual: bool = False
    description: str | None = None
    override_reason: str | None = None
    override_by: int | None = Field(default=None, ge=1)
    created_by: int | None = Field(default=None, ge=1)
    updated_by: int | None = Field(default=None, ge=1)


class JsonExportData(BaseModel):
    """Les 14 tables du domaine dans l'ordre topologique strict."""

    model_config = ConfigDict(extra="forbid")

    services: list[JsonExportService] = Field(default_factory=list)
    departements: list[JsonExportDepartement] = Field(default_factory=list)
    postes: list[JsonExportPoste] = Field(default_factory=list)
    shift_types: list[JsonExportShiftType] = Field(default_factory=list)
    jours_feries: list[JsonExportJourFerie] = Field(default_factory=list)
    teams: list[JsonExportTeam] = Field(default_factory=list)
    users: list[JsonExportUser] = Field(default_factory=list)
    plans_roulement_journalier: list[JsonExportPlanRoulementJournalier] = Field(
        default_factory=list
    )
    plans_roulement: list[JsonExportPlanRoulement] = Field(default_factory=list)
    equipe_postes: list[JsonExportEquipePoste] = Field(default_factory=list)
    equipe_poste_jours_feries: list[JsonExportEquipePosteJourFerie] = Field(
        default_factory=list
    )
    affectations_agent_poste: list[JsonExportAffectationAgentPoste] = Field(
        default_factory=list
    )
    affectations_plan_poste: list[JsonExportAffectationPlanPoste] = Field(
        default_factory=list
    )
    assignments: list[JsonExportAssignment] = Field(default_factory=list)


class JsonExportDump(BaseModel):
    """Enveloppe complète d'export/import JSON."""

    model_config = ConfigDict(extra="forbid")

    format_version: Literal["1.0"] = "1.0"
    exported_at: datetime.datetime
    exported_by: str | None = None
    config: JsonExportConfig
    data: JsonExportData


class JsonImportTableCount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    created: int = 0
    updated: int = 0
    skipped: int = 0


class JsonImportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["merge", "replace"]
    dry_run: bool
    total_created: int
    total_updated: int
    total_skipped: int
    tables: dict[str, JsonImportTableCount]
