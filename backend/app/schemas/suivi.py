"""Schémas Pydantic pour le suivi et les compteurs d'heures (Blocs 5.1 et 5.4)."""
import datetime

from pydantic import BaseModel

from app.schemas.shift_type import ShiftTypeCategorie


class SuiviPeriodeOut(BaseModel):
    start: datetime.date
    end: datetime.date


class SuiviTypeHoraireCompteurOut(BaseModel):
    type_horaire_id: int
    type_horaire_code: str
    type_horaire_nom: str
    type_horaire_couleur: str
    categorie: ShiftTypeCategorie = "travail"
    est_heure_repos: bool
    heures: float
    minutes: int
    jours: int
    creneaux: int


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
    heures_astreinte: float = 0.0
    total_heures: float
    jours_travailles: int
    compteurs: list[SuiviTypeHoraireCompteurOut]


class SuiviEquipeHeuresOut(BaseModel):
    equipe_id: int | None
    equipe_nom: str
    nb_agents: int
    heures_travaillees: float
    heures_repos: float
    heures_astreinte: float = 0.0
    total_heures: float


class SuiviTotauxOut(BaseModel):
    nb_agents: int
    heures_travaillees: float
    heures_repos: float
    heures_astreinte: float = 0.0
    total_heures: float


class SuiviHeuresOut(BaseModel):
    periode: SuiviPeriodeOut
    agents: list[SuiviAgentHeuresOut]
    par_equipe: list[SuiviEquipeHeuresOut]
    par_type_horaire: list[SuiviTypeHoraireCompteurOut]
    totaux: SuiviTotauxOut
