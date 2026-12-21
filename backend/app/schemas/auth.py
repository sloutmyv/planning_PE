"""Schémas Pydantic pour l'authentification."""
from pydantic import BaseModel, ConfigDict

from app.models.user import AccesPlanning, TypeAgent, UserRole, UserStatut


class LoginRequest(BaseModel):
    matricule: str
    password: str
    remember_me: bool = False


class UserAuthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str
    email: str | None
    role: UserRole
    statut: UserStatut
    type_agent: TypeAgent
    manager: bool
    cadre: bool
    acces_planning: AccesPlanning
    equipe_id: int | None
    departement_id: int | None
    site_id: int | None
    eligible_derogation_60h: bool
    quotite: int
    contrat_heures: int
    is_cadre_astreinte: bool
    is_chef_centrale: bool
    is_delegataire_chef: bool
    is_top5: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserAuthOut
