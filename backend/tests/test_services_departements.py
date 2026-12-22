"""Tests CRUD et validations pour Services et Départements (Étape B)."""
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


async def test_services_crud_lifecycle(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # Create
    create_resp = await api_client.post(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
        json={
            "code": " DON ",
            "nom": " Doniambo ",
            "fuseau_horaire": "Pacific/Noumea",
            "adresse": "   ",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["code"] == "DON"
    assert created["nom"] == "Doniambo"
    assert created["fuseau_horaire"] == "Pacific/Noumea"
    assert created["adresse"] is None
    service_id = created["id"]

    # List
    list_resp = await api_client.get(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["pages"] == 1
    assert list_resp.json()["items"][0]["id"] == service_id

    # Get
    get_resp = await api_client.get(
        f"/api/v1/admin/services/{service_id}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["code"] == "DON"

    # Update
    update_resp = await api_client.put(
        f"/api/v1/admin/services/{service_id}",
        headers=admin_auth_headers,
        json={"nom": "Centrale Doniambo", "adresse": "Presqu'île de Doniambo"},
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["code"] == "DON"
    assert updated["nom"] == "Centrale Doniambo"
    assert updated["adresse"] == "Presqu'île de Doniambo"

    # Delete
    del_resp = await api_client.delete(
        f"/api/v1/admin/services/{service_id}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204

    # Get after delete -> 404
    missing_resp = await api_client.get(
        f"/api/v1/admin/services/{service_id}",
        headers=admin_auth_headers,
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "NOT_FOUND"


async def test_services_pagination_and_search(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    payloads = [
        {"code": "ALP", "nom": "Alpha"},
        {"code": "BET", "nom": "Beta"},
        {"code": "GAM", "nom": "Gamma"},
    ]
    for payload in payloads:
        resp = await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json=payload,
        )
        assert resp.status_code == 201

    page_resp = await api_client.get(
        "/api/v1/admin/services?page=1&page_size=2",
        headers=admin_auth_headers,
    )
    assert page_resp.status_code == 200
    body = page_resp.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["pages"] == 2
    assert [item["code"] for item in body["items"]] == ["ALP", "BET"]

    search_resp = await api_client.get(
        "/api/v1/admin/services?search=gam",
        headers=admin_auth_headers,
    )
    assert search_resp.status_code == 200
    search_body = search_resp.json()
    assert search_body["total"] == 1
    assert search_body["items"][0]["code"] == "GAM"


async def test_services_validation_and_duplicate_conflict(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # Champ obligatoire vide -> 422
    empty_resp = await api_client.post(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
        json={"code": "   ", "nom": "Test"},
    )
    assert empty_resp.status_code == 422

    # Fuseau IANA invalide -> 422
    tz_resp = await api_client.post(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
        json={"code": "BAD", "nom": "Bad TZ", "fuseau_horaire": "Mars/Olympus_Mons"},
    )
    assert tz_resp.status_code == 422

    # Création valide puis doublon code -> 409 CONFLICT_DUPLICATE
    ok_resp = await api_client.post(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
        json={"code": "DUP", "nom": "Service 1"},
    )
    assert ok_resp.status_code == 201
    service_id = ok_resp.json()["id"]

    dup_resp = await api_client.post(
        "/api/v1/admin/services",
        headers=admin_auth_headers,
        json={"code": "DUP", "nom": "Service 2"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"

    # Explicit null on NOT NULL field in update -> 422
    null_resp = await api_client.put(
        f"/api/v1/admin/services/{service_id}",
        headers=admin_auth_headers,
        json={"nom": None},
    )
    assert null_resp.status_code == 422


async def test_departements_crud_filters_and_constraints(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service1 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S1", "nom": "Service Un"},
        )
    ).json()
    service2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S2", "nom": "Service Deux"},
        )
    ).json()

    # ordre négatif -> 422
    bad_ordre = await api_client.post(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
        json={
            "code": "EXP",
            "nom": "Exploitation",
            "service_id": service1["id"],
            "ordre": -1,
        },
    )
    assert bad_ordre.status_code == 422

    # service_id inexistant -> 404
    bad_service = await api_client.post(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
        json={"code": "EXP", "nom": "Exploitation", "service_id": 99999},
    )
    assert bad_service.status_code == 404
    assert bad_service.json()["code"] == "NOT_FOUND"

    # Create dept 1 (service 1)
    d1_resp = await api_client.post(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
        json={
            "code": "EXP",
            "nom": "Exploitation Un",
            "service_id": service1["id"],
            "ordre": 20,
        },
    )
    assert d1_resp.status_code == 201
    d1 = d1_resp.json()
    assert d1["service_nom"] == "Service Un"
    assert d1["ordre"] == 20
    assert "couleur" not in d1

    # Même code sur un autre service -> 201 (ordre par défaut = 10)
    d2_resp = await api_client.post(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
        json={
            "code": "EXP",
            "nom": "Exploitation Deux",
            "service_id": service2["id"],
            "date_cloture": "2026-01-15",
        },
    )
    assert d2_resp.status_code == 201
    d2 = d2_resp.json()
    assert d2["service_nom"] == "Service Deux"
    assert d2["ordre"] == 10

    # Tri par Service.nom ASC, Departement.ordre ASC, Departement.nom ASC
    list_ordered = await api_client.get(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
    )
    assert list_ordered.status_code == 200
    assert [item["id"] for item in list_ordered.json()["items"]] == [d2["id"], d1["id"]]

    # Même code sur le même service -> 409 CONFLICT_DUPLICATE
    dup_resp = await api_client.post(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
        json={
            "code": "EXP",
            "nom": "Doublon",
            "service_id": service1["id"],
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"

    # Filtre service_id
    by_service = await api_client.get(
        f"/api/v1/admin/departements?service_id={service1['id']}",
        headers=admin_auth_headers,
    )
    assert by_service.status_code == 200
    assert by_service.json()["total"] == 1
    assert by_service.json()["items"][0]["id"] == d1["id"]

    # Filtre include_closed=false
    open_only = await api_client.get(
        "/api/v1/admin/departements?include_closed=false",
        headers=admin_auth_headers,
    )
    assert open_only.status_code == 200
    assert open_only.json()["total"] == 1
    assert open_only.json()["items"][0]["id"] == d1["id"]

    # Update dept 1 + rejet ordre=None -> 422
    null_ordre = await api_client.put(
        f"/api/v1/admin/departements/{d1['id']}",
        headers=admin_auth_headers,
        json={"ordre": None},
    )
    assert null_ordre.status_code == 422

    upd_resp = await api_client.put(
        f"/api/v1/admin/departements/{d1['id']}",
        headers=admin_auth_headers,
        json={
            "nom": "Exploitation Modifiée",
            "service_id": service2["id"],
            "code": "EXP2",
            "ordre": 1,
        },
    )
    assert upd_resp.status_code == 200
    upd = upd_resp.json()
    assert upd["nom"] == "Exploitation Modifiée"
    assert upd["service_nom"] == "Service Deux"
    assert upd["code"] == "EXP2"
    assert upd["ordre"] == 1

    # Suppression d'un service avec département rattaché -> 409 CONFLICT_IN_USE
    del_service_in_use = await api_client.delete(
        f"/api/v1/admin/services/{service2['id']}",
        headers=admin_auth_headers,
    )
    assert del_service_in_use.status_code == 409
    assert del_service_in_use.json()["code"] == "CONFLICT_IN_USE"
    assert del_service_in_use.json()["context"]["entity"] == "service"
    assert del_service_in_use.json()["context"]["can_close"] is False

    # Delete dept 1
    del_d1 = await api_client.delete(
        f"/api/v1/admin/departements/{d1['id']}",
        headers=admin_auth_headers,
    )
    assert del_d1.status_code == 204


async def test_departements_sorting_by_service_nom_ordre_nom(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    s_b = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "SB", "nom": "Bravo Service"},
        )
    ).json()
    s_a = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "SA", "nom": "Alpha Service"},
        )
    ).json()

    d_b1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DB1", "nom": "Dept B1", "service_id": s_b["id"], "ordre": 1},
        )
    ).json()
    d_a2 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DA2", "nom": "Zeta", "service_id": s_a["id"], "ordre": 10},
        )
    ).json()
    d_a1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DA1", "nom": "Alpha", "service_id": s_a["id"], "ordre": 10},
        )
    ).json()
    d_a0 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DA0", "nom": "Omega", "service_id": s_a["id"], "ordre": 5},
        )
    ).json()

    resp = await api_client.get(
        "/api/v1/admin/departements",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    assert [item["id"] for item in resp.json()["items"]] == [
        d_a0["id"],
        d_a1["id"],
        d_a2["id"],
        d_b1["id"],
    ]


async def test_services_and_departements_rbac_non_admin_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _user_headers(db_session, "U_RBAC_21")

    for path in ("/api/v1/admin/services", "/api/v1/admin/departements"):
        resp = await api_client.get(path, headers=headers)
        assert resp.status_code == 403
        assert resp.json()["code"] == "ADMIN_REQUIRED"
