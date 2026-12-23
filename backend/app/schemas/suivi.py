"""Schémas Pydantic pour le suivi et les compteurs d'heures (Bloc 5.1)."""
import datetime

from pydantic import BaseModel


class SuiviPeriodeOut(BaseModel):
    start: datetime.date
    end: datetime.date


class SuiviTypeHoraireCompteurOut(BaseModel):
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    est_heure_repos: bool
    heures: float
    minutes: int
    jours: int
    creneaux: int


class SuiviHsDetailOut(BaseModel):
    saisies: float
    depassement_hebdo: float
    total: float


class SuiviAgentHeuresOut(BaseModel):
    user_id: int
    matricule: str
    nom: str
    prenom: str
    service_id: int | None
    service_nom: str | None
    departement_id: int | None
    departement_nom: str | None
    equipe_id: int | None
    equipe_nom: str | None
    heures_travaillees: float
    heures_repos: float
    total_heures: float
    jours_travailles: int
    hs: SuiviHsDetailOut
    compteurs: list[SuiviTypeHoraireCompteurOut]


class SuiviEquipeHeuresOut(BaseModel):
    equipe_id: int | None
    equipe_nom: str
    nb_agents: int
    heures_travaillees: float
    heures_repos: float
    total_heures: float
    hs_total: float


class SuiviTotauxOut(BaseModel):
    nb_agents: int
    heures_travaillees: float
    heures_repos: float
    total_heures: float
    hs_saisies: float
    hs_depassement_hebdo: float
    hs_total: float


class SuiviHeuresOut(BaseModel):
    periode: SuiviPeriodeOut
    seuil_hebdo_heures: float
    agents: list[SuiviAgentHeuresOut]
    par_equipe: list[SuiviEquipeHeuresOut]
    par_type_horaire: list[SuiviTypeHoraireCompteurOut]
    totaux: SuiviTotauxOut
