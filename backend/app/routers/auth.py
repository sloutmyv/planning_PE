"""Endpoints d'authentification (login LDAP / fallback admin, refresh, logout, me)."""
from datetime import datetime, timezone
from typing import Any, Literal

import redis.asyncio as redis
from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import bearer_scheme, get_current_user, is_user_allowed
from app.core.exceptions import AppError
from app.core.redis import blacklist_token, get_redis, is_token_blacklisted
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest, TokenResponse, UserAuthOut
from app.services.ldap_service import LDAPService, get_ldap_service

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"

router = APIRouter(tags=["auth"])


def _remaining_ttl(payload: dict[str, Any]) -> int:
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)):
        return 0
    return int(exp) - int(datetime.now(timezone.utc).timestamp())


def _issue_token_response(
    response: Response, user: User, remember_me: bool
) -> TokenResponse:
    access_token, _, expires_in = create_access_token(
        user_id=user.id,
        matricule=user.matricule,
        role=user.role.value,
    )
    refresh_token, _, refresh_ttl = create_refresh_token(
        user_id=user.id,
        matricule=user.matricule,
        role=user.role.value,
        remember_me=remember_me,
    )
    response.set_cookie(
        key=COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path=COOKIE_PATH,
        max_age=refresh_ttl,
    )
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserAuthOut.model_validate(user),
    )


async def _try_blacklist_token(
    redis_client: redis.Redis,
    token: str | None,
    expected_type: Literal["access", "refresh"],
) -> None:
    if not token:
        return
    try:
        payload = decode_token(token, expected_type=expected_type)
    except AppError:
        return
    await blacklist_token(redis_client, payload["jti"], _remaining_ttl(payload))


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    ldap_service: LDAPService = Depends(get_ldap_service),
) -> TokenResponse:
    matricule = payload.matricule.strip()
    if not matricule or not payload.password:
        raise AppError(401, "Matricule ou mot de passe incorrect", "AUTH_INVALID")

    result = await db.execute(select(User).where(User.matricule == matricule))
    user = result.scalar_one_or_none()
    if user is not None and user.is_vacant_placeholder:
        raise AppError(
            401, "Matricule ou mot de passe incorrect", "AUTH_INVALID"
        )

    local_auth_ok = (
        user is not None
        and user.is_local_account is True
        and user.role == UserRole.admin
        and user.password_hash is not None
        and verify_password(payload.password, user.password_hash)
    )

    if not local_auth_ok:
        ldap_info = await ldap_service.authenticate(matricule, payload.password)
        if ldap_info is None:
            raise AppError(
                401, "Matricule ou mot de passe incorrect", "AUTH_INVALID"
            )

        if user is None:
            user = User(
                matricule=ldap_info.matricule,
                nom=ldap_info.nom,
                prenom=ldap_info.prenom,
                email=ldap_info.email,
            )
            db.add(user)
            await db.flush()
        elif not user.is_local_account:
            user.nom = ldap_info.nom
            user.prenom = ldap_info.prenom
            if ldap_info.email is not None:
                user.email = ldap_info.email

        if not is_user_allowed(user):
            await db.rollback()
            raise AppError(401, "Compte désactivé ou expiré", "AUTH_INVALID")

        await db.commit()
        await db.refresh(user)
    elif not is_user_allowed(user):
        raise AppError(401, "Compte désactivé ou expiré", "AUTH_INVALID")

    assert user is not None
    return _issue_token_response(response, user, remember_me=payload.remember_me)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> TokenResponse:
    refresh_token = request.cookies.get(COOKIE_NAME)
    if not refresh_token:
        raise AppError(401, "Refresh token manquant", "AUTH_TOKEN_INVALID")

    payload = decode_token(refresh_token, expected_type="refresh")
    if await is_token_blacklisted(redis_client, payload["jti"]):
        raise AppError(401, "Token révoqué", "AUTH_TOKEN_REVOKED")

    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise AppError(401, "Token invalide", "AUTH_TOKEN_INVALID") from exc

    user = await db.get(User, user_id)
    if not is_user_allowed(user):
        raise AppError(401, "Utilisateur inactif ou inexistant", "AUTH_INVALID")

    await blacklist_token(redis_client, payload["jti"], _remaining_ttl(payload))

    assert user is not None
    remember_me = bool(payload.get("remember_me", False))
    return _issue_token_response(response, user, remember_me=remember_me)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    redis_client: redis.Redis = Depends(get_redis),
) -> dict[str, str]:
    bearer_token = credentials.credentials if credentials else None
    await _try_blacklist_token(redis_client, bearer_token, "access")
    await _try_blacklist_token(
        redis_client, request.cookies.get(COOKIE_NAME), "refresh"
    )
    response.delete_cookie(
        key=COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )
    return {"detail": "Déconnecté"}


@router.get("/me", response_model=UserAuthOut)
async def me(current_user: User = Depends(get_current_user)) -> UserAuthOut:
    return UserAuthOut.model_validate(current_user)
