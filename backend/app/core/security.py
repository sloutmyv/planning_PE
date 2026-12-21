"""Utilitaires de sécurité : hachage bcrypt et JWT access/refresh."""
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import uuid4

import bcrypt
import jwt

from app.core.config import settings
from app.core.exceptions import AppError

_BCRYPT_MAX_BYTES = 72


def _truncate_password(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """Hache un mot de passe en bcrypt avec troncature UTF-8 à 72 octets."""
    hashed = bcrypt.hashpw(_truncate_password(password), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Vérifie un mot de passe contre un hash bcrypt sans lever d'exception."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            _truncate_password(password), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def _normalize_role(role: str) -> str:
    return role.value if hasattr(role, "value") else str(role)


def create_access_token(
    user_id: int, matricule: str, role: str
) -> tuple[str, str, int]:
    """Crée un JWT d'accès et retourne (token, jti, expires_in_seconds)."""
    now = datetime.now(timezone.utc)
    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    exp = now + timedelta(seconds=expires_in)
    jti = uuid4().hex
    payload = {
        "sub": str(user_id),
        "matricule": matricule,
        "role": _normalize_role(role),
        "type": "access",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_in


def create_refresh_token(
    user_id: int, matricule: str, role: str, remember_me: bool = False
) -> tuple[str, str, int]:
    """Crée un JWT de rafraîchissement et retourne (token, jti, expires_in_seconds)."""
    now = datetime.now(timezone.utc)
    days = (
        settings.REFRESH_TOKEN_REMEMBER_ME_DAYS
        if remember_me
        else settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    expires_in = days * 86400
    exp = now + timedelta(seconds=expires_in)
    jti = uuid4().hex
    payload = {
        "sub": str(user_id),
        "matricule": matricule,
        "role": _normalize_role(role),
        "type": "refresh",
        "remember_me": bool(remember_me),
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_in


def decode_token(
    token: str, expected_type: Literal["access", "refresh"]
) -> dict[str, Any]:
    """Décode et valide un JWT (signature, expiration, type, sub et jti)."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "Token expiré", "AUTH_TOKEN_EXPIRED") from exc
    except jwt.PyJWTError as exc:
        raise AppError(401, "Token invalide", "AUTH_TOKEN_INVALID") from exc

    if (
        not isinstance(payload, dict)
        or payload.get("type") != expected_type
        or not isinstance(payload.get("sub"), str)
        or not payload["sub"]
        or not isinstance(payload.get("jti"), str)
        or not payload["jti"]
    ):
        raise AppError(401, "Token invalide", "AUTH_TOKEN_INVALID")

    return payload
