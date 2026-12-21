"""Client Redis asynchrone et gestion de la blacklist JWT."""
from collections.abc import AsyncGenerator

import redis.asyncio as redis

from app.core.config import settings

_BLACKLIST_PREFIX = "jwt:blacklist:"


async def get_redis() -> AsyncGenerator[redis.Redis, None]:
    """Fournit une connexion Redis asynchrone par requête."""
    client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


async def blacklist_token(
    redis_client: redis.Redis, jti: str, ttl_seconds: int
) -> None:
    """Ajoute un identifiant de token (jti) à la blacklist Redis jusqu'à son expiration."""
    if ttl_seconds > 0:
        await redis_client.setex(f"{_BLACKLIST_PREFIX}{jti}", ttl_seconds, "1")


async def is_token_blacklisted(redis_client: redis.Redis, jti: str) -> bool:
    """Indique si un identifiant de token (jti) est révoqué dans Redis."""
    return bool(await redis_client.exists(f"{_BLACKLIST_PREFIX}{jti}"))
