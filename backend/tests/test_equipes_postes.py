"""Tests CRUD et validations pour Équipes et Postes (Bloc 2.2)."""
from datetime import date

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.user import User, UserRole


async def _user_headers(db_session: AsyncSession, matricule: str) -> dict[str, str]:
    user = User(matricule=matricule, nom="Agent", prenom="Simple", role=UserRole.agent)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _create_service_and_departements(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> tuple[dict, dict, dict]:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_EQ", "nom": "Service Équipes"},
        )
    ).json()
    d1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D1", "nom": "Exploitation", "service_id": service["id"]},
        )
    ).json()
    d2 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D2", "nom": "Maintenance", "service_id": service["id"]},
        )
    ).json()
    return service, d1, d2


async def test_equipes_crud_lifecycle_and_managers(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    _, d1, d2 = await _create_service_and_departements(api_client, admin_auth_headers)

    active_mgr = User(
        matricule="MGR_ACT",
        nom="Dupont",
        prenom="Claire",
        role=UserRole.manager,
        is_active=True,
        date_depart=None,
    )
    inactive_mgr = User(
        matricule="MGR_INA",
        nom="Inactif",
        prenom="Jean",
        role=UserRole.manager,
        is_active=False,
        date_depart=None,
    )
    departed_mgr = User(
        matricule="MGR_DEP",
        nom="Parti",
        prenom="Marc",
        role=UserRole.manager,
        is_active=True,
        date_depart=date(2025, 12, 31),
    )
    db_session.add_all([active_mgr, inactive_mgr, departed_mgr])
    await db_session.commit()
    await db_session.refresh(active_mgr)

    # GET /managers (doit être routé avant /{team_id})
    mgr_resp = await api_client.get(
        "/api/v1/admin/equipes/managers",
        headers=admin_auth_headers,
    )
    assert mgr_resp.status_code == 200
    mgr_matricules = [m["matricule"] for m in mgr_resp.json()]
    assert "MGR_ACT" in mgr_matricules
    assert "MGR_INA" not in mgr_matricules
    assert "MGR_DEP" not in mgr_matricules

    # Create
    create_resp = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "code": " EQ1 ",
            "nom": " Équipe Quart A ",
            "description": "   ",
            "departement_id": d1["id"],
            "couleur": "#10b981",
            "manager_id": active_mgr.id,
            "effectif_cible": 12,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["code"] == "EQ1"
    assert created["nom"] == "Équipe Quart A"
    assert created["description"] is None
    assert created["departement_id"] == d1["id"]
    assert created["departement_nom"] == "Exploitation"
    assert created["couleur"] == "#10B981"
    assert created["ordre"] == 10
    assert created["manager_id"] == active_mgr.id
    assert created["manager_nom"] == "Claire Dupont"
    assert created["effectif_cible"] == 12
    assert created["postes_count"] == 0
    assert created["agents_count"] == 0
    team_id = created["id"]

    # Get
    get_resp = await api_client.get(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["manager_nom"] == "Claire Dupont"

    # Update (change département, description, retire manager, effectif_cible)
    upd_resp = await api_client.put(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
        json={
            "nom": "Équipe Quart A Modifiée",
            "description": "Rotation 3x8",
            "departement_id": d2["id"],
            "ordre": 3,
            "manager_id": None,
            "effectif_cible": 15,
        },
    )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["nom"] == "Équipe Quart A Modifiée"
    assert updated["description"] == "Rotation 3x8"
    assert updated["departement_nom"] == "Maintenance"
    assert updated["ordre"] == 3
    assert updated["manager_id"] is None
    assert updated["manager_nom"] is None
    assert updated["effectif_cible"] == 15

    # Explicit null on required field (dont ordre) -> 422
    for field_name in ("departement_id", "ordre"):
        null_resp = await api_client.put(
            f"/api/v1/admin/equipes/{team_id}",
            headers=admin_auth_headers,
            json={field_name: None},
        )
        assert null_resp.status_code == 422

    # Delete
    del_resp = await api_client.delete(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204

    missing_resp = await api_client.get(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "NOT_FOUND"


async def test_equipes_constraints_filters_and_pagination(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    _, d1, d2 = await _create_service_and_departements(api_client, admin_auth_headers)

    # departement_id inexistant -> 404
    bad_dept = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"code": "E0", "nom": "NoDept", "departement_id": 99999},
    )
    assert bad_dept.status_code == 404
    assert bad_dept.json()["code"] == "NOT_FOUND"

    # manager_id inexistant -> 404
    bad_mgr = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "code": "E0",
            "nom": "NoMgr",
            "departement_id": d1["id"],
            "manager_id": 99999,
        },
    )
    assert bad_mgr.status_code == 404
    assert bad_mgr.json()["code"] == "NOT_FOUND"

    # effectif_cible < 0 -> 422
    neg_eff = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "code": "E0",
            "nom": "NegEff",
            "departement_id": d1["id"],
            "effectif_cible": -1,
        },
    )
    assert neg_eff.status_code == 422

    # couleur hex invalide -> 422
    bad_color = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "code": "E0",
            "nom": "BadColor",
            "departement_id": d1["id"],
            "couleur": "blue",
        },
    )
    assert bad_color.status_code == 422

    # Création EQ1 (ordre=20) sur d1, EQ1 (ordre=5) sur d2, EQ2 (ordre=10) sur d1
    r1 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"code": "EQ1", "nom": "Alpha", "departement_id": d1["id"], "ordre": 20},
    )
    assert r1.status_code == 201
    r2 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "code": "EQ1",
            "nom": "Beta",
            "departement_id": d2["id"],
            "ordre": 5,
            "date_cloture": "2026-01-10",
        },
    )
    assert r2.status_code == 201
    r3 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"code": "EQ2", "nom": "Gamma", "departement_id": d1["id"]},
    )
    assert r3.status_code == 201

    # Doublon (departement_id, code) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"code": "EQ1", "nom": "Doublon", "departement_id": d1["id"]},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # Filtre departement_id
    by_dept = await api_client.get(
        f"/api/v1/admin/equipes?departement_id={d1['id']}",
        headers=admin_auth_headers,
    )
    assert by_dept.status_code == 200
    assert by_dept.json()["total"] == 2

    # Filtre search
    by_search = await api_client.get(
        "/api/v1/admin/equipes?search=gam",
        headers=admin_auth_headers,
    )
    assert by_search.status_code == 200
    assert by_search.json()["total"] == 1
    assert by_search.json()["items"][0]["nom"] == "Gamma"

    # Filtre include_closed=false
    open_only = await api_client.get(
        "/api/v1/admin/equipes?include_closed=false",
        headers=admin_auth_headers,
    )
    assert open_only.status_code == 200
    assert open_only.json()["total"] == 2
    assert all(item["date_cloture"] is None for item in open_only.json()["items"])

    # Pagination + tri par ordre ASC (Beta ordre=5, Gamma ordre=10)
    page_resp = await api_client.get(
        "/api/v1/admin/equipes?page=1&page_size=2",
        headers=admin_auth_headers,
    )
    assert page_resp.status_code == 200
    body = page_resp.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["pages"] == 2
    assert [item["nom"] for item in body["items"]] == ["Beta", "Gamma"]


async def test_postes_crud_filters_and_constraints(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # Create (sans couleur)
    create_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={
            "code": " CDM ",
            "nom": " Chef de quart ",
            "description": "   ",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert "equipe_id" not in created
    assert "couleur" not in created
    assert created["code"] == "CDM"
    assert created["nom"] == "Chef de quart"
    assert created["description"] is None
    poste_id = created["id"]

    # Second poste clôturé
    p2_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={
            "code": "OPE",
            "nom": "Opérateur tableau",
            "date_cloture": "2026-02-01",
        },
    )
    assert p2_resp.status_code == 201

    # Doublon code -> 409 CONFLICT_DUPLICATE
    dup_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={"code": "CDM", "nom": "Doublon"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"

    # Filtre search
    search_resp = await api_client.get(
        "/api/v1/admin/postes?search=ope",
        headers=admin_auth_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["code"] == "OPE"

    # Filtre include_closed=false
    open_resp = await api_client.get(
        "/api/v1/admin/postes?include_closed=false",
        headers=admin_auth_headers,
    )
    assert open_resp.status_code == 200
    assert open_resp.json()["total"] == 1
    assert open_resp.json()["items"][0]["id"] == poste_id

    # Update
    upd_resp = await api_client.put(
        f"/api/v1/admin/postes/{poste_id}",
        headers=admin_auth_headers,
        json={"nom": "Chef de quart principal", "description": "Conduite centrale"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["nom"] == "Chef de quart principal"
    assert upd_resp.json()["description"] == "Conduite centrale"

    # Explicit null on required field -> 422
    null_resp = await api_client.put(
        f"/api/v1/admin/postes/{poste_id}",
        headers=admin_auth_headers,
        json={"code": None},
    )
    assert null_resp.status_code == 422

    # Delete
    del_resp = await api_client.delete(
        f"/api/v1/admin/postes/{poste_id}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204

    missing_resp = await api_client.get(
        f"/api/v1/admin/postes/{poste_id}",
        headers=admin_auth_headers,
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "NOT_FOUND"


async def test_equipes_and_postes_rbac_non_admin_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _user_headers(db_session, "U_RBAC_22")

    for path in (
        "/api/v1/admin/equipes",
        "/api/v1/admin/equipes/managers",
        "/api/v1/admin/postes",
    ):
        resp = await api_client.get(path, headers=headers)
        assert resp.status_code == 403
        assert resp.json()["code"] == "ADMIN_REQUIRED"
