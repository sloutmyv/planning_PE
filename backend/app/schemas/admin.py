"""Schémas Pydantic pour l'interface d'administration."""
from pydantic import BaseModel

from app.schemas.auth import UserAuthOut


class AdminDashboardCounts(BaseModel):
    sites: int
    departements: int
    teams: int
    postes: int
    users: int
    shift_types: int


class AdminDashboardOut(BaseModel):
    counts: AdminDashboardCounts
    admin: UserAuthOut
