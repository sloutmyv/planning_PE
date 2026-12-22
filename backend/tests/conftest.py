"""Fixtures pytest partagées pour les tests async sur PostgreSQL et Redis."""
import os
from collections.abc import AsyncGenerator

import httpx
import pytest_asyncio
import redis.asyncio as redis
from httpx import ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.core.security import create_access_token
from app.main import app
from app.models.user import User, UserRole


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    db_url = get_settings().async_database_url
    assert "test" in db_url, f"Refusing to run tests on non-test DB: {db_url}"

    engine = create_async_engine(db_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
            await conn.run_sync(Base.metadata.create_all)

        session_maker = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
        try:
            async with session_maker() as session:
                yield session
        finally:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def redis_test_client() -> AsyncGenerator[redis.Redis, None]:
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379/1")
    assert redis_url.endswith("/1"), (
        f"Refusing to run tests on non-test Redis DB: {redis_url}"
    )

    client = redis.from_url(redis_url, decode_responses=True)
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()


@pytest_asyncio.fixture
async def api_client(
    db_session: AsyncSession,
    redis_test_client: redis.Redis,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    async def override_get_redis() -> AsyncGenerator[redis.Redis, None]:
        yield redis_test_client

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin_auth_headers(db_session: AsyncSession) -> dict[str, str]:
    admin = User(
        matricule="ADM_TEST",
        nom="Admin",
        prenom="Test",
        role=UserRole.admin,
    )
    db_session.add(admin)
    await db_session.commit()
    await db_session.refresh(admin)

    token, _, _ = create_access_token(admin.id, admin.matricule, admin.role.value)
    return {"Authorization": f"Bearer {token}"}
