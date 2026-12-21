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
    acces_planning: AccesPlanning
    equipe_id: int | None
    departement_id: int | None
    service_id: int | None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserAuthOut
