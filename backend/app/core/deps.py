"""Dépendances FastAPI d'authentification et d'autorisation."""
from datetime import date

import redis.asyncio as redis
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.redis import get_redis, is_token_blacklisted
from app.core.security import decode_token
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def is_user_allowed(user: User | None) -> bool:
    """Vérifie qu'un utilisateur existe, est actif, n'est pas parti et n'est pas un placeholder vacant."""
    if user is None or not user.is_active or user.is_vacant_placeholder:
        return False
    return user.date_depart is None or user.date_depart > date.today()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> User:
    """Résout et valide l'utilisateur authentifié depuis le Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise AppError(401, "Authentification requise", "AUTH_REQUIRED")

    payload = decode_token(credentials.credentials, expected_type="access")
    if await is_token_blacklisted(redis_client, payload["jti"]):
        raise AppError(401, "Token révoqué", "AUTH_TOKEN_REVOKED")

    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise AppError(401, "Token invalide", "AUTH_TOKEN_INVALID") from exc

    user = await db.get(User, user_id)
    if not is_user_allowed(user):
        raise AppError(401, "Utilisateur inactif ou inexistant", "AUTH_INVALID")

    assert user is not None
    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Vérifie que l'utilisateur authentifié possède le rôle administrateur."""
    if current_user.role != UserRole.admin:
        raise AppError(403, "Accès réservé aux administrateurs", "ADMIN_REQUIRED")
    return current_user


async def require_suivi_access(current_user: User = Depends(get_current_user)) -> User:
    """Vérifie que l'utilisateur authentifié a accès au suivi des heures."""
    if current_user.role not in (UserRole.manager, UserRole.cadre, UserRole.admin):
        raise AppError(
            403,
            "Accès réservé aux managers, cadres et administrateurs",
            "SUIVI_ACCESS_DENIED",
        )
    return current_user


def assert_service_access(current_user: User, service_id: int) -> None:
    """Vérifie que l'utilisateur a accès au service demandé."""
    if current_user.role == UserRole.admin:
        return
    if current_user.service_id != service_id:
        raise AppError(
            403,
            "Accès limité à votre service de rattachement",
            "SERVICE_ACCESS_DENIED",
        )
