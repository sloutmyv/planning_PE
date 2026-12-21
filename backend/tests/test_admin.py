"""Tests d'intégration et unitaires pour l'administration (Bloc 1.3)."""
import os
from collections.abc import AsyncGenerator
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
import redis.asyncio as redis
from httpx import ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import create_or_update_admin, main
from app.core.config import settings
from app.core.database import get_db
from app.core.redis import blacklist_token, get_redis
from app.core.security import create_access_token, create_refresh_token
from app.main import app
from app.models.departement import Departement
from app.models.poste import Poste
from app.models.shift_type import ShiftType
from app.models.site import Site
from app.models.team import Team
from app.models.user import AccesPlanning, TypeAgent, User, UserRole, UserStatut


@pytest_asyncio.fixture
async def redis_test_client() -> AsyncGenerator[redis.Redis, None]:
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379/1")
    assert redis_url.endswith("/1"), (
        f"Refusing to run admin tests on non-test Redis DB: {redis_url}"
    )

    client = redis.from_url(redis_url, decode_responses=True)
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()


@pytest_asyncio.fixture
async def async_client(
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


async def _create_user(
    db_session: AsyncSession,
    matricule: str,
    role: UserRole = UserRole.user,
    nom: str = "Test",
    prenom: str = "Agent",
) -> User:
    user = User(
        matricule=matricule,
        nom=nom,
        prenom=prenom,
        role=role,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def test_admin_dashboard_without_token_returns_401(
    async_client: httpx.AsyncClient,
) -> None:
    resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_REQUIRED"
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    malformed_resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert malformed_resp.status_code == 401
    assert malformed_resp.json()["code"] == "AUTH_REQUIRED"


async def test_admin_dashboard_expired_and_revoked_tokens_return_401(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    redis_test_client: redis.Redis,
) -> None:
    admin = await _create_user(db_session, "ADM_EXP", role=UserRole.admin)

    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": str(admin.id),
            "matricule": admin.matricule,
            "role": admin.role.value,
            "type": "access",
            "jti": uuid4().hex,
            "iat": int((now - timedelta(minutes=20)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    expired_resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_resp.status_code == 401
    assert expired_resp.json()["code"] == "AUTH_TOKEN_EXPIRED"

    access_token, jti, ttl = create_access_token(
        admin.id, admin.matricule, admin.role.value
    )
    await blacklist_token(redis_test_client, jti, ttl)

    revoked_resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert revoked_resp.status_code == 401
    assert revoked_resp.json()["code"] == "AUTH_TOKEN_REVOKED"

    refresh_token, _, _ = create_refresh_token(
        admin.id, admin.matricule, admin.role.value
    )
    wrong_type_resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert wrong_type_resp.status_code == 401
    assert wrong_type_resp.json()["code"] == "AUTH_TOKEN_INVALID"


@pytest.mark.parametrize(
    "role",
    [UserRole.user, UserRole.manager, UserRole.cadre],
)
async def test_admin_dashboard_non_admin_roles_return_403(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    role: UserRole,
) -> None:
    user = await _create_user(
        db_session, f"U_{role.value.upper()}", role=role
    )
    access_token, _, _ = create_access_token(user.id, user.matricule, user.role.value)

    resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Origin": "http://localhost:5173",
        },
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "ADMIN_REQUIRED"
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


async def test_admin_unknown_route_guarded_for_non_admin_and_anonymous(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    anon_resp = await async_client.get("/api/v1/admin/route-inconnue")
    assert anon_resp.status_code == 401
    assert anon_resp.json()["code"] == "AUTH_REQUIRED"

    user = await _create_user(db_session, "U_GUARD", role=UserRole.user)
    access_token, _, _ = create_access_token(user.id, user.matricule, user.role.value)

    user_resp = await async_client.get(
        "/api/v1/admin/route-inconnue",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert user_resp.status_code == 403
    assert user_resp.json()["code"] == "ADMIN_REQUIRED"


async def test_admin_dashboard_returns_exact_counts_and_admin_profile(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin = await _create_user(
        db_session, "ADM001", role=UserRole.admin, nom="Root", prenom="Super"
    )
    site = Site(code="DON", nom="Doniambo")
    db_session.add(site)
    await db_session.flush()

    dept = Departement(code="EXP", nom="Exploitation", site_id=site.id)
    db_session.add(dept)
    await db_session.flush()

    team = Team(code="EQ1", nom="Équipe 1", departement_id=dept.id)
    poste = Poste(code="QT1", nom="Quart 1")
    shift_type = ShiftType(
        code="J", nom="Jour", couleur="#2563EB", utilisable_dans_roulement=True
    )
    db_session.add_all([team, poste, shift_type])
    await db_session.commit()

    access_token, _, _ = create_access_token(
        admin.id, admin.matricule, admin.role.value
    )
    resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["counts"] == {
        "sites": 1,
        "departements": 1,
        "teams": 1,
        "postes": 1,
        "users": 1,
        "shift_types": 1,
    }
    assert body["admin"]["matricule"] == "ADM001"
    assert body["admin"]["role"] == "admin"


async def test_cli_create_and_update_admin_then_login_and_access_dashboard(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Mot de passe trop court -> ValueError et exit(1) en CLI
    with pytest.raises(ValueError, match="8"):
        await create_or_update_admin(
            session=db_session,
            matricule="ADMIN_CLI",
            password="short",
            nom="Admin",
            prenom="Système",
            email="admin@planning.local",
            update_password=False,
        )

    with pytest.raises(SystemExit) as exc_short:
        main(["create-admin", "--matricule", "ADMIN_CLI", "--password", "short"])
    assert exc_short.value.code == 1
    assert "8" in capsys.readouterr().err

    # Matricule vide -> ValueError et exit(1)
    with pytest.raises(ValueError):
        await create_or_update_admin(
            session=db_session,
            matricule="   ",
            password="valid-password-1",
            nom="Admin",
            prenom="Système",
            email=None,
            update_password=False,
        )

    with pytest.raises(SystemExit) as exc_empty:
        main(["create-admin", "--matricule", "   ", "--password", "valid-password-1"])
    assert exc_empty.value.code == 1
    capsys.readouterr()

    # Création de l'admin local
    created = await create_or_update_admin(
        session=db_session,
        matricule="ADMIN_CLI",
        password="initial-secure-password",
        nom="Admin",
        prenom="Système",
        email="admin@planning.local",
        update_password=False,
    )
    assert created.matricule == "ADMIN_CLI"
    assert created.is_local_account is True
    assert created.role == UserRole.admin
    assert created.statut == UserStatut.encadrant
    assert created.type_agent == TypeAgent.enercal
    assert created.manager is True
    assert created.cadre is True
    assert created.acces_planning == AccesPlanning.ecriture_tout
    assert created.is_active is True

    # Doublon refusé sans --update-password
    with pytest.raises(ValueError, match="existe déjà"):
        await create_or_update_admin(
            session=db_session,
            matricule="ADMIN_CLI",
            password="another-secure-password",
            nom="Admin",
            prenom="Système",
            email="admin@planning.local",
            update_password=False,
        )

    # Mise à jour avec --update-password (préserve nom/prenom/email si None)
    created.is_active = False
    created.date_depart = date.today() - timedelta(days=1)
    await db_session.commit()

    updated = await create_or_update_admin(
        session=db_session,
        matricule="ADMIN_CLI",
        password="updated-secure-password",
        nom=None,
        prenom=None,
        email=None,
        update_password=True,
    )
    assert updated.id == created.id
    assert updated.nom == "Admin"
    assert updated.prenom == "Système"
    assert updated.email == "admin@planning.local"
    assert updated.is_active is True
    assert updated.date_depart is None
    assert updated.role == UserRole.admin
    assert updated.is_local_account is True

    # Vérifie que main([...]) retourne 0 et n'affiche pas le mot de passe
    secret_pw = "super-secret-password-99"
    with patch("app.cli.asyncio.run", return_value=updated):
        rc = main(
            [
                "create-admin",
                "--matricule",
                "ADMIN_CLI",
                "--password",
                secret_pw,
                "--update-password",
            ]
        )
    assert rc == 0
    captured = capsys.readouterr()
    assert "ADMIN_CLI" in captured.out
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err

    # Login réel via POST /api/v1/auth/login avec le nouveau mot de passe
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"matricule": "ADMIN_CLI", "password": "updated-secure-password"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # Accès au dashboard admin avec le token retourné
    dash_resp = await async_client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dash_resp.status_code == 200
    assert dash_resp.json()["admin"]["matricule"] == "ADMIN_CLI"
    assert dash_resp.json()["counts"]["users"] == 1
