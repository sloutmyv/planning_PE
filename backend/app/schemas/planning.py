"""Schémas Pydantic pour la génération et la consultation du planning."""
import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.assignment import AssignmentStatut, DemiJournee
from app.models.transport import TransportStatut, TypeTransport
from app.schemas.shift_type import ShiftTypeCategorie

JoursFeriesMode = Literal["poste", "tous", "aucun"]


class PlanningConflictOut(BaseModel):
    code: str
    detail: str
    date: datetime.date | None = None
    user_id: int | None = None
    demi_journee: str | None = None
    poste_id: int | None = None
    equipe_id: int | None = None


class TeamGenerateSummaryOut(BaseModel):
    equipe_id: int
    equipe_nom: str
    generated: int
    holidays_applied: int
    skipped_existing: int
    conflicts_count: int


class TeamRegenerateSummaryOut(BaseModel):
    equipe_id: int
    equipe_nom: str
    date_fin: datetime.date
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    holidays_applied: int
    regenerated: int
    conflicts_count: int


class _MultiTeamPlanningRequest(BaseModel):
    equipe_id: int | None = None
    equipe_ids: list[int] | None = None

    @model_validator(mode="after")
    def validate_teams(self) -> "_MultiTeamPlanningRequest":
        if self.equipe_ids is not None:
            if not self.equipe_ids:
                raise ValueError("Veuillez sélectionner au moins une équipe")
            deduped = list(dict.fromkeys(self.equipe_ids))
            if self.equipe_id is not None and self.equipe_id not in deduped:
                raise ValueError("equipe_id doit appartenir à equipe_ids")
            self.equipe_ids = deduped
        elif self.equipe_id is not None:
            self.equipe_ids = [self.equipe_id]
        else:
            raise ValueError("Veuillez sélectionner au moins une équipe")
        return self

    @property
    def resolved_equipe_ids(self) -> list[int]:
        return list(self.equipe_ids or [])


class PlanningGenerateRequest(_MultiTeamPlanningRequest):
    date_debut: datetime.date
    date_fin: datetime.date
    jours_feries_mode: JoursFeriesMode = "poste"
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_period(self) -> "PlanningGenerateRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 730:
            raise ValueError(
                "La période de génération ne peut pas dépasser 730 jours"
            )
        return self


class PlanningGenerateOut(BaseModel):
    equipe_id: int | None
    equipe_ids: list[int]
    date_debut: datetime.date
    date_fin: datetime.date
    dry_run: bool
    generated: int
    holidays_applied: int
    skipped_existing: int
    conflicts: list[PlanningConflictOut]
    per_team: list[TeamGenerateSummaryOut]


class PlanningRegenerateRequest(_MultiTeamPlanningRequest):
    date_debut: datetime.date
    date_fin: datetime.date | None = None
    conserver_modifications: bool = True
    jours_feries_mode: JoursFeriesMode = "poste"
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_period(self) -> "PlanningRegenerateRequest":
        if self.date_fin is not None:
            if self.date_fin < self.date_debut:
                raise ValueError(
                    "La date de fin doit être postérieure ou égale à la date de début"
                )
            if (self.date_fin - self.date_debut).days > 730:
                raise ValueError(
                    "La période de régénération ne peut pas dépasser 730 jours"
                )
        return self


class PlanningRegenerateOut(BaseModel):
    equipe_id: int | None
    equipe_ids: list[int]
    date_debut: datetime.date
    date_fin: datetime.date
    conserver_modifications: bool
    jours_feries_mode: JoursFeriesMode
    dry_run: bool
    to_create: int
    to_update: int
    to_delete: int
    preserved: int
    holidays_applied: int
    regenerated: int
    conflicts: list[PlanningConflictOut]
    per_team: list[TeamRegenerateSummaryOut]


class TeamClearSummaryOut(BaseModel):
    equipe_id: int
    equipe_nom: str
    deleted: int
    preserved: int


class PlanningClearRequest(_MultiTeamPlanningRequest):
    date_debut: datetime.date
    date_fin: datetime.date
    conserver_modifications: bool = True
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_period(self) -> "PlanningClearRequest":
        if self.date_fin < self.date_debut:
            raise ValueError(
                "La date de fin doit être postérieure ou égale à la date de début"
            )
        if (self.date_fin - self.date_debut).days > 730:
            raise ValueError(
                "La période d'effacement ne peut pas dépasser 730 jours"
            )
        return self


class PlanningClearOut(BaseModel):
    equipe_id: int | None
    equipe_ids: list[int]
    date_debut: datetime.date
    date_fin: datetime.date
    conserver_modifications: bool
    dry_run: bool
    deleted: int
    preserved: int
    per_team: list[TeamClearSummaryOut]


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_matricule: str
    user_nom: str
    user_prenom: str
    equipe_id: int | None
    equipe_nom: str | None
    equipe_poste_id: int | None = None
    poste_id: int | None
    poste_nom: str | None
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    categorie: ShiftTypeCategorie = "travail"
    est_heure_repos: bool = False
    plan_journalier_id: int | None
    custom_group_id: str | None = None
    heure_debut: datetime.time | None
    heure_fin: datetime.time | None
    duree_travail_minutes: int | None = None
    duree_pause_minutes: int | None = None
    statut: AssignmentStatut
    is_manual: bool
    description: str | None = None
    override_reason: str | None
    created_at: datetime.datetime
    updated_at: datetime.datetime
    cell_assignments: list["AssignmentOut"] | None = None
    affected_assignments: list["AssignmentOut"] | None = None


AssignmentOut.model_rebuild()


PlanningPeriod = Literal["1j", "1w", "1m", "3m", "1y", "custom"]


class PlanningMetaServiceOut(BaseModel):
    id: int
    code: str
    nom: str


class PlanningMetaDepartementOut(BaseModel):
    id: int
    code: str
    nom: str
    service_id: int
    ordre: int


class PlanningMetaTeamOut(BaseModel):
    id: int
    nom: str
    departement_id: int
    service_id: int
    couleur: str | None
    ordre: int


class PlanningMetaPosteOut(BaseModel):
    id: int
    nom: str


class PlanningMetaShiftTypeOut(BaseModel):
    id: int
    code: str
    nom: str
    couleur: str
    utilisable_dans_roulement: bool
    categorie: ShiftTypeCategorie = "travail"
    est_heure_repos: bool = False


class PlanningMetaPlanJournalierOut(BaseModel):
    id: int
    nom: str
    service_id: int
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    heure_debut: datetime.time
    heure_fin: datetime.time
    pause_debut: datetime.time | None = None
    pause_fin: datetime.time | None = None
    duree_travail_minutes: int
    duree_pause_minutes: int


class PlanningMetaArretOut(BaseModel):
    id: int
    nom: str
    service_id: int


class PlanningMetaTrajetOut(BaseModel):
    id: int
    nom: str
    direction: str
    service_id: int


class PlanningMetaAgentOut(BaseModel):
    id: int
    matricule: str
    nom: str
    prenom: str
    service_id: int | None
    departement_id: int | None
    equipe_id: int | None
    can_edit: bool
    is_vacant_placeholder: bool = False
    arret_navette_id: int | None = None


class PlanningMetaOut(BaseModel):
    services: list[PlanningMetaServiceOut]
    departements: list[PlanningMetaDepartementOut]
    equipes: list[PlanningMetaTeamOut]
    postes: list[PlanningMetaPosteOut]
    shift_types: list[PlanningMetaShiftTypeOut]
    plans_journalier: list[PlanningMetaPlanJournalierOut] = []
    agents: list[PlanningMetaAgentOut] = []
    arrets_navette: list[PlanningMetaArretOut] = []
    trajets: list[PlanningMetaTrajetOut] = []
    default_service_id: int | None
    default_departement_id: int | None


class PlanningCellAssignmentOut(BaseModel):
    id: int
    date: datetime.date
    demi_journee: DemiJournee
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    categorie: ShiftTypeCategorie = "travail"
    est_heure_repos: bool = False
    plan_journalier_id: int | None = None
    custom_group_id: str | None = None
    heure_debut: datetime.time | None
    heure_fin: datetime.time | None
    duree_travail_minutes: int | None = None
    duree_pause_minutes: int | None = None
    statut: AssignmentStatut
    is_manual: bool
    description: str | None = None
    override_reason: str | None
    equipe_poste_id: int | None = None
    poste_id: int | None
    equipe_id: int | None


class PlanningTransportIndicatorOut(BaseModel):
    id: int
    date: datetime.date
    type: TypeTransport
    arret_navette_id: int
    arret_navette_nom: str
    trajet_id: int | None = None
    trajet_nom: str | None = None
    heure_estimee: datetime.time | None = None
    heure_sur_site: datetime.time | None = None
    display_date: datetime.date | None = None
    display_demi_journee: DemiJournee | None = None
    is_manual: bool = False
    commentaire: str | None = None
    statut: TransportStatut


class PlanningGridRowOut(BaseModel):
    user_id: int
    matricule: str
    nom: str
    prenom: str
    departement_id: int | None
    departement_nom: str | None
    equipe_id: int | None
    equipe_nom: str | None
    equipe_couleur: str | None
    equipe_poste_id: int | None = None
    poste_id: int | None
    poste_nom: str | None
    poste_ordre: int | None
    can_edit: bool
    is_vacant_placeholder: bool = False
    n_chambre: str | None = None
    arret_navette: str | None = None
    assignments: list[PlanningCellAssignmentOut]
    transports: list[PlanningTransportIndicatorOut] = Field(default_factory=list)


class PlanningDeviationOut(BaseModel):
    user_id: int
    date: datetime.date
    regle: str
    libelle: str
    detail: str
    scope: Literal["jour", "semaine"] = "jour"
    week_start: datetime.date | None = None
    week_end: datetime.date | None = None


class PlanningHolidayOut(BaseModel):
    date: datetime.date
    nom: str


class PlanningGridOut(BaseModel):
    period: PlanningPeriod
    reference_date: datetime.date
    period_start: datetime.date
    period_end: datetime.date
    service: PlanningMetaServiceOut | None
    departement: PlanningMetaDepartementOut | None
    rows: list[PlanningGridRowOut]
    deviations: list[PlanningDeviationOut]
    holidays: list[PlanningHolidayOut] = []
