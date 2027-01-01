"""Tests CRUD et validations pour Équipes et Postes (Bloc 2.2 & 2.9)."""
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
    service, d1, d2 = await _create_service_and_departements(api_client, admin_auth_headers)
    service2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_EQ2", "nom": "Service Secondaire"},
        )
    ).json()
    d_s2 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D3", "nom": "Exploitation", "service_id": service2["id"]},
        )
    ).json()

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
    assert "code" not in created
    assert "date_cloture" not in created
    assert created["nom"] == "Équipe Quart A"
    assert created["description"] is None
    assert created["departement_id"] == d1["id"]
    assert created["departement_nom"] == "Exploitation"
    assert created["service_id"] == service["id"]
    assert created["service_nom"] == "Service Équipes"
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
    assert get_resp.json()["service_id"] == service["id"]
    assert get_resp.json()["service_nom"] == "Service Équipes"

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
    assert updated["service_id"] == service["id"]
    assert updated["service_nom"] == "Service Équipes"
    assert updated["ordre"] == 3
    assert updated["manager_id"] is None
    assert updated["manager_nom"] is None
    assert updated["effectif_cible"] == 15

    # Explicit null on required field (nom, departement_id, ordre) -> 422
    for field_name in ("nom", "departement_id", "ordre"):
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
    service, d1, d2 = await _create_service_and_departements(api_client, admin_auth_headers)
    service2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_EQ2", "nom": "Service Secondaire"},
        )
    ).json()
    d_s2 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D3", "nom": "Exploitation", "service_id": service2["id"]},
        )
    ).json()

    # departement_id inexistant -> 404
    bad_dept = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"nom": "NoDept", "departement_id": 99999},
    )
    assert bad_dept.status_code == 404
    assert bad_dept.json()["code"] == "NOT_FOUND"

    # manager_id inexistant -> 404
    bad_mgr = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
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
            "nom": "BadColor",
            "departement_id": d1["id"],
            "couleur": "blue",
        },
    )
    assert bad_color.status_code == 422

    # Création Alpha (ordre=20) sur d1, Alpha (ordre=5) sur d2, Gamma (ordre=10) sur d1
    r1 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"nom": "Alpha", "departement_id": d1["id"], "ordre": 20},
    )
    assert r1.status_code == 201
    r2 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "nom": "Alpha",
            "departement_id": d2["id"],
            "ordre": 5,
        },
    )
    assert r2.status_code == 201
    r3 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"nom": "Gamma", "departement_id": d1["id"]},
    )
    assert r3.status_code == 201

    # Doublon (departement_id, nom) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"nom": "Alpha", "departement_id": d1["id"]},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"
    assert dup.json()["field"] == "nom"

    # Filtre departement_id
    by_dept = await api_client.get(
        f"/api/v1/admin/equipes?departement_id={d1['id']}",
        headers=admin_auth_headers,
    )
    assert by_dept.status_code == 200
    assert by_dept.json()["total"] == 2

    # Filtre service_id (exclut l'équipe du service secondaire)
    r_s2 = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={"nom": "Equipe S2", "departement_id": d_s2["id"], "ordre": 50},
    )
    assert r_s2.status_code == 201
    assert r_s2.json()["service_id"] == service2["id"]
    assert r_s2.json()["service_nom"] == "Service Secondaire"

    by_svc1 = await api_client.get(
        f"/api/v1/admin/equipes?service_id={service['id']}",
        headers=admin_auth_headers,
    )
    assert by_svc1.status_code == 200
    assert by_svc1.json()["total"] == 3
    assert all(
        item["service_id"] == service["id"]
        and item["service_nom"] == "Service Équipes"
        for item in by_svc1.json()["items"]
    )

    by_svc2 = await api_client.get(
        f"/api/v1/admin/equipes?service_id={service2['id']}",
        headers=admin_auth_headers,
    )
    assert by_svc2.status_code == 200
    assert by_svc2.json()["total"] == 1
    assert by_svc2.json()["items"][0]["nom"] == "Equipe S2"

    # Filtre search sur nom
    by_search = await api_client.get(
        "/api/v1/admin/equipes?search=gam",
        headers=admin_auth_headers,
    )
    assert by_search.status_code == 200
    assert by_search.json()["total"] == 1
    assert by_search.json()["items"][0]["nom"] == "Gamma"

    # Pagination + tri par ordre ASC (Alpha d2 ordre=5, Gamma ordre=10)
    page_resp = await api_client.get(
        "/api/v1/admin/equipes?page=1&page_size=2",
        headers=admin_auth_headers,
    )
    assert page_resp.status_code == 200
    body = page_resp.json()
    assert body["total"] == 4
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["pages"] == 2
    assert [item["id"] for item in body["items"]] == [
        r2.json()["id"],
        r3.json()["id"],
    ]


async def test_postes_crud_filters_and_constraints(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # Create (sans code, couleur, date_cloture)
    create_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={
            "nom": " Chef de quart ",
            "description": "   ",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert "equipe_id" not in created
    assert "couleur" not in created
    assert "code" not in created
    assert "date_cloture" not in created
    assert created["nom"] == "Chef de quart"
    assert created["description"] is None
    poste_id = created["id"]

    # Second poste
    p2_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={"nom": "Opérateur tableau"},
    )
    assert p2_resp.status_code == 201

    # Doublon nom -> 409 CONFLICT_DUPLICATE
    dup_resp = await api_client.post(
        "/api/v1/admin/postes",
        headers=admin_auth_headers,
        json={"nom": "Chef de quart"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"
    assert dup_resp.json()["field"] == "nom"

    # Filtre search sur nom
    search_resp = await api_client.get(
        "/api/v1/admin/postes?search=op%C3%A9r",
        headers=admin_auth_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["nom"] == "Opérateur tableau"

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
        json={"nom": None},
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


async def test_equipes_multi_managers_crud_validation_and_legacy_compat(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    from sqlalchemy import select

    from app.core.seed import seed_vacant_agent
    from app.models.team import TeamManager

    _service, d1, _d2 = await _create_service_and_departements(
        api_client, admin_auth_headers
    )
    mgr1 = User(
        matricule="MM_1",
        nom="Alpha",
        prenom="Alice",
        role=UserRole.manager,
        is_active=True,
    )
    mgr2 = User(
        matricule="MM_2",
        nom="Beta",
        prenom="Benoit",
        role=UserRole.manager,
        is_active=True,
    )
    mgr3 = User(
        matricule="MM_3",
        nom="Gamma",
        prenom="Claire",
        role=UserRole.manager,
        is_active=True,
    )
    db_session.add_all([mgr1, mgr2, mgr3])
    vacant = await seed_vacant_agent(db_session)
    await db_session.commit()
    await db_session.refresh(mgr1)
    await db_session.refresh(mgr2)
    await db_session.refresh(mgr3)

    # GET /managers exclut Poste Vacant
    mgr_opts = await api_client.get(
        "/api/v1/admin/equipes/managers",
        headers=admin_auth_headers,
    )
    assert mgr_opts.status_code == 200
    opt_ids = {m["id"] for m in mgr_opts.json()}
    assert {mgr1.id, mgr2.id, mgr3.id}.issubset(opt_ids)
    assert vacant.id not in opt_ids

    # Rejet Poste Vacant -> 422
    vac_resp = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "nom": "Équipe Vacant Mgr",
            "departement_id": d1["id"],
            "manager_ids": [vacant.id],
        },
    )
    assert vac_resp.status_code == 422
    assert vac_resp.json()["code"] == "VACANT_AGENT_NOT_ALLOWED"

    # Rejet ID inexistant -> 404
    bad_resp = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "nom": "Équipe Bad Mgr",
            "departement_id": d1["id"],
            "manager_ids": [mgr1.id, 999999],
        },
    )
    assert bad_resp.status_code == 404
    assert bad_resp.json()["code"] == "NOT_FOUND"

    # Création avec 2 managers + doublon dédupliqué
    create_resp = await api_client.post(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        json={
            "nom": "Équipe Multi",
            "departement_id": d1["id"],
            "manager_ids": [mgr1.id, mgr2.id, mgr1.id],
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    team_id = created["id"]
    assert created["manager_id"] == mgr1.id
    assert created["manager_ids"] == [mgr1.id, mgr2.id]
    assert created["manager_nom"] == "Alice Alpha, Benoit Beta"
    assert [m["id"] for m in created["managers"]] == [mgr1.id, mgr2.id]

    # Vérification en base
    tm_rows = (
        await db_session.execute(
            select(TeamManager.user_id)
            .where(TeamManager.team_id == team_id)
            .order_by(TeamManager.id.asc())
        )
    ).scalars().all()
    assert list(tm_rows) == [mgr1.id, mgr2.id]

    # Update avec manager_ids -> remplacement par [mgr2, mgr3]
    upd_resp = await api_client.put(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
        json={"manager_ids": [mgr2.id, mgr3.id]},
    )
    assert upd_resp.status_code == 200
    upd = upd_resp.json()
    assert upd["manager_id"] == mgr2.id
    assert upd["manager_ids"] == [mgr2.id, mgr3.id]
    assert upd["manager_nom"] == "Benoit Beta, Claire Gamma"

    # Update avec champ manager_id legacy uniquement -> remplace par [mgr1]
    upd_leg = await api_client.put(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
        json={"manager_id": mgr1.id},
    )
    assert upd_leg.status_code == 200
    assert upd_leg.json()["manager_ids"] == [mgr1.id]
    assert upd_leg.json()["manager_nom"] == "Alice Alpha"

    # Vidage via manager_ids: []
    upd_empty = await api_client.put(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
        json={"manager_ids": []},
    )
    assert upd_empty.status_code == 200
    assert upd_empty.json()["manager_id"] is None
    assert upd_empty.json()["manager_ids"] == []
    assert upd_empty.json()["managers"] == []
    assert upd_empty.json()["manager_nom"] is None

    # GET liste retourne bien les managers hydratés
    await api_client.put(
        f"/api/v1/admin/equipes/{team_id}",
        headers=admin_auth_headers,
        json={"manager_ids": [mgr1.id, mgr3.id]},
    )
    list_resp = await api_client.get(
        "/api/v1/admin/equipes",
        headers=admin_auth_headers,
        params={"search": "Équipe Multi"},
    )
    assert list_resp.status_code == 200
    item = list_resp.json()["items"][0]
    assert item["manager_ids"] == [mgr1.id, mgr3.id]
    assert item["manager_nom"] == "Alice Alpha, Claire Gamma"

