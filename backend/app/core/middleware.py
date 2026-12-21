"""Middlewares applicatifs (protection globale des routes d'administration)."""
import inspect
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.database import get_db
from app.core.deps import is_user_allowed
from app.core.exceptions import AppError
from app.core.redis import get_redis, is_token_blacklisted
from app.core.security import decode_token
from app.models.user import User, UserRole

_ADMIN_PREFIX = "/api/v1/admin"


def _error_response(status_code: int, detail: str, code: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "detail": detail,
            "code": code,
            "field": None,
            "context": {},
        },
    )


def _is_admin_path(path: str) -> bool:
    return path == _ADMIN_PREFIX or path.startswith(f"{_ADMIN_PREFIX}/")


@asynccontextmanager
async def _iter_dep(
    app: Any, dep_func: Callable[..., Any]
) -> AsyncIterator[Any]:
    """Résout une dépendance FastAPI (avec dependency_overrides) et garantit sa fermeture."""
    overrides = getattr(app, "dependency_overrides", None) or {}
    provider = overrides.get(dep_func, dep_func)

    if inspect.isasyncgenfunction(provider):
        gen = provider()
        try:
            yield await gen.__anext__()
        finally:
            await gen.aclose()
        return

    if inspect.isgeneratorfunction(provider):
        gen = provider()
        try:
            yield next(gen)
        finally:
            gen.close()
        return

    result = provider()
    if hasattr(result, "__aenter__") and hasattr(result, "__aexit__"):
        async with result as value:
            yield value
        return

    if inspect.isawaitable(result):
        yield await result
        return

    yield result


class AdminGuardMiddleware(BaseHTTPMiddleware):
    """Bloque toute requête vers /api/v1/admin* si l'appelant n'est pas un admin authentifié."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method == "OPTIONS" or not _is_admin_path(request.url.path):
            return await call_next(request)

        auth_header = request.headers.get("authorization")
        if not auth_header:
            return _error_response(401, "Authentification requise", "AUTH_REQUIRED")

        parts = auth_header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            return _error_response(401, "Authentification requise", "AUTH_REQUIRED")

        token = parts[1].strip()
        try:
            payload = decode_token(token, expected_type="access")
        except AppError as exc:
            return _error_response(exc.status_code, exc.detail, exc.code)

        async with _iter_dep(request.app, get_redis) as redis_client:
            if await is_token_blacklisted(redis_client, payload["jti"]):
                return _error_response(401, "Token révoqué", "AUTH_TOKEN_REVOKED")

        try:
            user_id = int(payload["sub"])
        except (ValueError, TypeError):
            return _error_response(401, "Token invalide", "AUTH_TOKEN_INVALID")

        async with _iter_dep(request.app, get_db) as db:
            user = await db.get(User, user_id)

        if not is_user_allowed(user):
            return _error_response(
                401, "Utilisateur inactif ou inexistant", "AUTH_INVALID"
            )

        assert user is not None
        if user.role != UserRole.admin:
            return _error_response(
                403, "Accès réservé aux administrateurs", "ADMIN_REQUIRED"
            )

        return await call_next(request)
