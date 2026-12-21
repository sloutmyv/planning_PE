"""Tests d'intégration et unitaires pour l'authentification LDAP + JWT (Bloc 1.2)."""
import os
from collections.abc import AsyncGenerator
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
import redis.asyncio as redis
from httpx import ASGITransport
from ldap3.utils.conv import escape_filter_chars
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
)
from app.main import app
from app.models.user import User, UserRole
from app.services.ldap_service import LDAPService, LDAPUserInfo, get_ldap_service


class FakeLDAPService(LDAPService):
    """Stub LDAP configurable pour les tests d'authentification."""

    def __init__(self) -> None:
        super().__init__(server="ldap://fake", base_dn="dc=fake,dc=local")
        self.users: dict[str, tuple[str, LDAPUserInfo]] = {}

    def register(
        self,
        matricule: str,
        password: str,
        nom: str = "Dupont",
        prenom: str = "Jean",
        email: str | None = None,
    ) -> None:
        self.users[matricule] = (
            password,
            LDAPUserInfo(
                matricule=matricule,
                nom=nom,
                prenom=prenom,
                email=email,
            ),
        )

    async def authenticate(
        self, matricule: str, password: str
    ) -> LDAPUserInfo | None:
        cleaned = matricule.strip()
        if not cleaned or not password:
            return None
        entry = self.users.get(cleaned)
        if entry is None:
            return None
        expected_password, info = entry
        if password != expected_password:
            return None
        return info


@pytest_asyncio.fixture
async def redis_test_client() -> AsyncGenerator[redis.Redis, None]:
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379/1")
    assert redis_url.endswith("/1"), (
        f"Refusing to run auth tests on non-test Redis DB: {redis_url}"
    )

    client = redis.from_url(redis_url, decode_responses=True)
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()


@pytest.fixture
def fake_ldap() -> FakeLDAPService:
    return FakeLDAPService()


@pytest_asyncio.fixture
async def async_client(
    db_session: AsyncSession,
    redis_test_client: redis.Redis,
    fake_ldap: FakeLDAPService,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    async def override_get_redis() -> AsyncGenerator[redis.Redis, None]:
        yield redis_test_client

    def override_get_ldap_service() -> LDAPService:
        return fake_ldap

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    app.dependency_overrides[get_ldap_service] = override_get_ldap_service

    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def test_login_ldap_success_creates_and_syncs_user(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_ldap: FakeLDAPService,
) -> None:
    fake_ldap.register(
        matricule="E2884",
        password="secret-ldap-password",
        nom="Dupont",
        prenom="Jean",
        email="j.dupont@enercal.nc",
    )

    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E2884", "password": "secret-ldap-password"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data and data["access_token"]
    assert data["token_type"] == "bearer"
    assert "refresh_token" not in data
    assert data["user"]["matricule"] == "E2884"
    assert data["user"]["nom"] == "Dupont"
    assert data["user"]["prenom"] == "Jean"
    assert data["user"]["email"] == "j.dupont@enercal.nc"

    set_cookie = resp.headers.get("set-cookie", "")
    assert "refresh_token=" in set_cookie
    assert "httponly" in set_cookie.lower()
    assert resp.cookies.get("refresh_token")

    user = (
        await db_session.execute(select(User).where(User.matricule == "E2884"))
    ).scalar_one()
    assert user.nom == "Dupont"
    assert user.prenom == "Jean"

    # Synchronisation des attributs lors d'un login suivant
    fake_ldap.register(
        matricule="E2884",
        password="secret-ldap-password",
        nom="Dupont-Modifie",
        prenom="Jean-Luc",
        email="jl.dupont@enercal.nc",
    )
    resp2 = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E2884", "password": "secret-ldap-password"},
    )
    assert resp2.status_code == 200
    await db_session.refresh(user)
    assert user.nom == "Dupont-Modifie"
    assert user.prenom == "Jean-Luc"
    assert user.email == "jl.dupont@enercal.nc"


async def test_login_wrong_password_returns_401(
    async_client: httpx.AsyncClient,
    fake_ldap: FakeLDAPService,
) -> None:
    fake_ldap.register("E1000", "correct-pass")

    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E1000", "password": "wrong-pass"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_INVALID"


async def test_login_empty_password_returns_401(
    async_client: httpx.AsyncClient,
    fake_ldap: FakeLDAPService,
) -> None:
    fake_ldap.register("E1000", "correct-pass")

    resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E1000", "password": ""},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_INVALID"


async def test_login_local_fallback_admin_only(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin_user = User(
        matricule="ADMIN1",
        nom="Admin",
        prenom="Local",
        email="admin@enercal.nc",
        role=UserRole.admin,
        is_local_account=True,
        password_hash=hash_password("admin-local-pass"),
    )
    non_admin_user = User(
        matricule="USER1",
        nom="User",
        prenom="Local",
        email="user@enercal.nc",
        role=UserRole.agent,
        is_local_account=True,
        password_hash=hash_password("user-local-pass"),
    )
    db_session.add_all([admin_user, non_admin_user])
    await db_session.commit()

    ok_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "ADMIN1", "password": "admin-local-pass"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["user"]["matricule"] == "ADMIN1"

    denied_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "USER1", "password": "user-local-pass"},
    )
    assert denied_resp.status_code == 401
    assert denied_resp.json()["code"] == "AUTH_INVALID"


async def test_me_endpoint_token_validation(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = User(
        matricule="E5000",
        nom="Martin",
        prenom="Claire",
        email="c.martin@enercal.nc",
    )
    db_session.add(user)
    await db_session.commit()

    access_token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    me_resp = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["matricule"] == "E5000"
    assert me_resp.json()["role"] == "agent"
    assert me_resp.json()["acces_planning"] == "lecture_seul"

    # Sans token -> 401
    no_token_resp = await async_client.get("/api/v1/auth/me")
    assert no_token_resp.status_code == 401

    # Token expiré -> 401 AUTH_TOKEN_EXPIRED
    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "matricule": user.matricule,
            "role": user.role.value,
            "type": "access",
            "jti": uuid4().hex,
            "iat": int((now - timedelta(minutes=20)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    expired_resp = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_resp.status_code == 401
    assert expired_resp.json()["code"] == "AUTH_TOKEN_EXPIRED"

    # Refresh token passé en Bearer -> 401
    refresh_token, _, _ = create_refresh_token(user.id, user.matricule, user.role.value)
    wrong_type_resp = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert wrong_type_resp.status_code == 401
    assert wrong_type_resp.json()["code"] == "AUTH_TOKEN_INVALID"


async def test_refresh_token_rotation_and_reuse_rejected(
    async_client: httpx.AsyncClient,
    fake_ldap: FakeLDAPService,
) -> None:
    # Sans cookie -> 401
    no_cookie_resp = await async_client.post("/api/v1/auth/refresh")
    assert no_cookie_resp.status_code == 401

    fake_ldap.register("E7000", "pass7000", nom="Rot", prenom="Test")
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E7000", "password": "pass7000"},
    )
    assert login_resp.status_code == 200
    old_refresh = login_resp.cookies.get("refresh_token")
    assert old_refresh
    old_jti = decode_token(old_refresh, expected_type="refresh")["jti"]

    refresh_resp = await async_client.post("/api/v1/auth/refresh")
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["access_token"]
    new_refresh = refresh_resp.cookies.get("refresh_token")
    assert new_refresh
    assert new_refresh != old_refresh
    new_jti = decode_token(new_refresh, expected_type="refresh")["jti"]
    assert new_jti != old_jti

    # Réutilisation de l'ancien refresh token -> 401
    async_client.cookies.set("refresh_token", old_refresh)
    reuse_resp = await async_client.post("/api/v1/auth/refresh")
    assert reuse_resp.status_code == 401


async def test_logout_blacklists_access_and_refresh_tokens(
    async_client: httpx.AsyncClient,
    fake_ldap: FakeLDAPService,
) -> None:
    fake_ldap.register("E8000", "pass8000", nom="Log", prenom="Out")
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E8000", "password": "pass8000"},
    )
    assert login_resp.status_code == 200
    access_token = login_resp.json()["access_token"]
    refresh_token = login_resp.cookies.get("refresh_token")
    assert refresh_token

    logout_resp = await async_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout_resp.status_code == 200
    assert not async_client.cookies.get("refresh_token")

    # Access token blacklisté -> 401
    me_resp = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 401

    # Refresh token blacklisté -> 401
    async_client.cookies.set("refresh_token", refresh_token)
    refresh_resp = await async_client.post("/api/v1/auth/refresh")
    assert refresh_resp.status_code == 401


@pytest.mark.parametrize(
    "depart_date",
    [date.today() - timedelta(days=1), date.today()],
)
async def test_departed_user_rejected_on_login_and_me(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_ldap: FakeLDAPService,
    depart_date: date,
) -> None:
    fake_ldap.register("E9000", "pass9000", nom="Depart", prenom="Agent")
    user = User(
        matricule="E9000",
        nom="Depart",
        prenom="Agent",
        date_depart=depart_date,
    )
    db_session.add(user)
    await db_session.commit()
    user_id = user.id
    user_matricule = user.matricule
    user_role = user.role.value

    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "E9000", "password": "pass9000"},
    )
    assert login_resp.status_code == 401

    access_token, _, _ = create_access_token(user_id, user_matricule, user_role)
    me_resp = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 401


async def test_ldap_service_rejects_empty_credentials_and_escapes_filter() -> None:
    service = LDAPService(
        server="ldaps://ldap.example.com",
        base_dn="dc=example,dc=com",
        bind_dn="cn=service,dc=example,dc=com",
        bind_password="bind-secret",
    )

    with (
        patch("app.services.ldap_service.Server") as mock_server,
        patch("app.services.ldap_service.Connection") as mock_conn,
    ):
        assert await service.authenticate("", "secret") is None
        assert await service.authenticate("   ", "secret") is None
        assert await service.authenticate("E0001", "") is None
        mock_server.assert_not_called()
        mock_conn.assert_not_called()

    special_matricule = "E001*(admin)"
    expected_escaped = escape_filter_chars(special_matricule)

    fake_entry = MagicMock()
    fake_entry.entry_dn = "cn=E001,dc=example,dc=com"
    fake_entry.sn.value = "Admin"
    fake_entry.givenName.value = "Test"
    fake_entry.displayName.value = "Test Admin"
    fake_entry.mail.value = "test@example.com"
    fake_entry.department.value = "EXP"
    fake_entry.memberOf.values = ["cn=Users,dc=example,dc=com"]

    service_conn = MagicMock()
    service_conn.__enter__.return_value = service_conn
    service_conn.entries = [fake_entry]

    user_conn = MagicMock()
    user_conn.__enter__.return_value = user_conn
    user_conn.bound = True

    with (
        patch("app.services.ldap_service.Server"),
        patch(
            "app.services.ldap_service.Connection",
            side_effect=[service_conn, user_conn],
        ),
    ):
        info = await service.authenticate(special_matricule, "user-pass")

    assert info is not None
    assert info.nom == "Admin"
    assert info.prenom == "Test"
    search_call = service_conn.search.call_args
    search_filter = search_call.kwargs["search_filter"]
    assert expected_escaped in search_filter
    assert special_matricule not in search_filter
