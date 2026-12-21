"""Schémas Pydantic pour l'interface d'administration."""
from pydantic import BaseModel

from app.schemas.auth import UserAuthOut


class AdminDashboardCounts(BaseModel):
    services: int
    departements: int
    teams: int
    postes: int
    users: int
    shift_types: int


class AdminDashboardOut(BaseModel):
    counts: AdminDashboardCounts
    admin: UserAuthOut


class SetupStatusOut(BaseModel):
    services: int
    departements: int
    equipes: int
    postes: int
    equipe_postes: int
    agents: int
    affectations_agent_poste: int
    types_horaire: int
    types_horaire_roulement: int
    plans_journalier: int
    plans_journalier_roulement: int
    plans_roulement: int
