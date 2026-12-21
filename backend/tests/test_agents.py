"""Tests CRUD et validations pour les Agents (Bloc 2.3)."""
from datetime import date

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.user import User, UserRole


async def _user_headers(db_session: AsyncSession, matricule: str) -> dict[str, str]:
    user = User(matricule=matricule, nom="Agent", prenom="Simple", role=UserRole.user)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _create_org_hierarchy(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> tuple[dict, dict, dict]:
    site = (
        await api_client.post(
            "/api/v1/admin/sites",
            headers=admin_auth_headers,
            json={"code": "S_AG", "nom": "Site Agents"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_AG", "nom": "Exploitation", "site_id": site["id"]},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"code": "E_AG", "nom": "Équipe Quart A", "departement_id": dept["id"]},
        )
    ).json()
    return site, dept, team


async def test_agents_crud_lifecycle_and_forbidden_fields(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    site, dept, team = await _create_org_hierarchy(api_client, admin_auth_headers)

    create_resp = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": " AG001 ",
            "nom": " Martin ",
            "prenom": " Sophie ",
            "email": " sophie.martin@enercal.nc ",
            "telephone": " 77.12.34 ",
            "role": "manager",
            "statut": "maitrise",
            "type_agent": "enercal",
            "manager": True,
            "cadre": False,
            "acces_planning": "ecriture_equipe",
            "eligible_derogation_60h": True,
            "quotite": 80,
            "contrat_heures": 1680,
            "is_cadre_astreinte": True,
            "is_chef_centrale": False,
            "is_delegataire_chef": True,
            "is_top5": True,
            "site_id": site["id"],
            "departement_id": dept["id"],
            "equipe_id": team["id"],
            "is_active": True,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["matricule"] == "AG001"
    assert created["nom"] == "Martin"
    assert created["prenom"] == "Sophie"
    assert created["email"] == "sophie.martin@enercal.nc"
    assert created["telephone"] == "77.12.34"
    assert created["role"] == "manager"
    assert created["statut"] == "maitrise"
    assert created["type_agent"] == "enercal"
    assert created["manager"] is True
    assert created["cadre"] is False
    assert created["acces_planning"] == "ecriture_equipe"
    assert created["eligible_derogation_60h"] is True
    assert created["quotite"] == 80
    assert created["contrat_heures"] == 1680
    assert created["is_cadre_astreinte"] is True
    assert created["is_chef_centrale"] is False
    assert created["is_delegataire_chef"] is True
    assert created["is_top5"] is True
    assert created["site_id"] == site["id"]
    assert created["site_nom"] == "Site Agents"
    assert created["departement_id"] == dept["id"]
    assert created["departement_nom"] == "Exploitation"
    assert created["equipe_id"] == team["id"]
    assert created["equipe_nom"] == "Équipe Quart A"
    assert created["is_local_account"] is False
    assert created["is_active"] is True
    assert "password_hash" not in created
    assert "n_chambre" not in created
    assert "arret_navette" not in created
    agent_id = created["id"]

    # Get
    get_resp = await api_client.get(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["equipe_nom"] == "Équipe Quart A"

    # Update
    upd_resp = await api_client.put(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
        json={
            "nom": "Martin-Dupont",
            "email": "",
            "telephone": "   ",
            "quotite": 100,
            "contrat_heures": 2100,
            "eligible_derogation_60h": False,
            "equipe_id": None,
        },
    )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["nom"] == "Martin-Dupont"
    assert updated["email"] is None
    assert updated["telephone"] is None
    assert updated["quotite"] == 100
    assert updated["contrat_heures"] == 2100
    assert updated["eligible_derogation_60h"] is False
    assert updated["equipe_id"] is None
    assert updated["equipe_nom"] is None
    assert updated["site_nom"] == "Site Agents"

    # Delete
    del_resp = await api_client.delete(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204

    missing_resp = await api_client.get(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "NOT_FOUND"


async def test_agents_departed_filters_and_pagination(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    site, dept, team = await _create_org_hierarchy(api_client, admin_auth_headers)

    a1 = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": "ACT1",
            "nom": "Bernard",
            "prenom": "Luc",
            "email": "luc.bernard@enercal.nc",
            "role": "cadre",
            "statut": "encadrant",
            "type_agent": "enercal",
            "site_id": site["id"],
            "departement_id": dept["id"],
            "equipe_id": team["id"],
        },
    )
    a2 = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": "EXT2",
            "nom": "Durand",
            "prenom": "Alice",
            "role": "user",
            "statut": "executant",
            "type_agent": "externe",
        },
    )
    a3 = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": "DEP3",
            "nom": "Ancien",
            "prenom": "Marc",
            "role": "user",
            "statut": "maitrise",
            "type_agent": "enercal",
            "date_depart": date(2025, 11, 30).isoformat(),
        },
    )
    assert a1.status_code == 201
    assert a2.status_code == 201
    assert a3.status_code == 201

    # Par défaut, les agents partis sont masqués
    default_list = await api_client.get(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
    )
    assert default_list.status_code == 200
    matricules_default = [item["matricule"] for item in default_list.json()["items"]]
    assert "ACT1" in matricules_default
    assert "EXT2" in matricules_default
    assert "DEP3" not in matricules_default

    # Avec include_departed=true, l'agent parti est visible
    all_list = await api_client.get(
        "/api/v1/admin/agents?include_departed=true",
        headers=admin_auth_headers,
    )
    assert all_list.status_code == 200
    matricules_all = [item["matricule"] for item in all_list.json()["items"]]
    assert "DEP3" in matricules_all

    # Filtre search (email / matricule / nom / prenom)
    search_resp = await api_client.get(
        "/api/v1/admin/agents?search=luc.bernard",
        headers=admin_auth_headers,
    )
    assert search_resp.status_code == 200
    assert [i["matricule"] for i in search_resp.json()["items"]] == ["ACT1"]

    # Filtres combinés
    filt_resp = await api_client.get(
        f"/api/v1/admin/agents?statut=encadrant&type_agent=enercal&role=cadre"
        f"&site_id={site['id']}&departement_id={dept['id']}&equipe_id={team['id']}",
        headers=admin_auth_headers,
    )
    assert filt_resp.status_code == 200
    assert [i["matricule"] for i in filt_resp.json()["items"]] == ["ACT1"]

    ext_resp = await api_client.get(
        "/api/v1/admin/agents?type_agent=externe",
        headers=admin_auth_headers,
    )
    assert ext_resp.status_code == 200
    assert [i["matricule"] for i in ext_resp.json()["items"]] == ["EXT2"]

    # Pagination
    page_resp = await api_client.get(
        "/api/v1/admin/agents?include_departed=true&page=1&page_size=2",
        headers=admin_auth_headers,
    )
    assert page_resp.status_code == 200
    data = page_resp.json()
    assert data["page"] == 1
    assert data["page_size"] == 2
    assert len(data["items"]) == 2
    assert data["pages"] >= 2


async def test_agents_validations_duplicates_and_fks(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # FKs invalides -> 404
    bad_site = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "FK1", "nom": "A", "prenom": "B", "site_id": 99999},
    )
    assert bad_site.status_code == 404
    assert bad_site.json()["code"] == "NOT_FOUND"

    bad_dept = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "FK2", "nom": "A", "prenom": "B", "departement_id": 99999},
    )
    assert bad_dept.status_code == 404
    assert bad_dept.json()["code"] == "NOT_FOUND"

    bad_team = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "FK3", "nom": "A", "prenom": "B", "equipe_id": 99999},
    )
    assert bad_team.status_code == 404
    assert bad_team.json()["code"] == "NOT_FOUND"

    # Validations 422
    for invalid_payload in (
        {"matricule": "V1", "nom": "A", "prenom": "B", "quotite": 0},
        {"matricule": "V2", "nom": "A", "prenom": "B", "quotite": 101},
        {"matricule": "V3", "nom": "A", "prenom": "B", "contrat_heures": 0},
    ):
        resp = await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json=invalid_payload,
        )
        assert resp.status_code == 422

    # Deux agents sans email ("" -> None) autorisés
    no_email_1 = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "NE1", "nom": "Sans", "prenom": "Email1", "email": ""},
    )
    no_email_2 = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "NE2", "nom": "Sans", "prenom": "Email2", "email": "   "},
    )
    assert no_email_1.status_code == 201
    assert no_email_2.status_code == 201
    assert no_email_1.json()["email"] is None
    assert no_email_2.json()["email"] is None
    agent_id = no_email_1.json()["id"]

    # Null explicite sur champs requis lors de l'update -> 422
    for field_name in (
        "matricule",
        "nom",
        "prenom",
        "role",
        "statut",
        "type_agent",
        "manager",
        "cadre",
        "acces_planning",
        "eligible_derogation_60h",
        "quotite",
        "contrat_heures",
        "is_cadre_astreinte",
        "is_chef_centrale",
        "is_delegataire_chef",
        "is_top5",
        "is_active",
    ):
        resp = await api_client.put(
            f"/api/v1/admin/agents/{agent_id}",
            headers=admin_auth_headers,
            json={field_name: None},
        )
        assert resp.status_code == 422, f"Expected 422 for null {field_name}"

    # Doublon matricule -> 409
    dup_mat = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "NE1", "nom": "Dup", "prenom": "Mat"},
    )
    assert dup_mat.status_code == 409
    assert dup_mat.json()["code"] == "CONFLICT_DUPLICATE"
    assert dup_mat.json()["field"] == "matricule"

    # Doublon email -> 409
    first_email = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": "EM1",
            "nom": "One",
            "prenom": "Mail",
            "email": "dup@enercal.nc",
        },
    )
    assert first_email.status_code == 201
    dup_email = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={
            "matricule": "EM2",
            "nom": "Two",
            "prenom": "Mail",
            "email": "dup@enercal.nc",
        },
    )
    assert dup_email.status_code == 409
    assert dup_email.json()["code"] == "CONFLICT_DUPLICATE"
    assert dup_email.json()["field"] == "email"


async def test_agents_self_protection_and_rbac(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    # Récupérer l'ID de l'admin connecté (ADM_TEST)
    admin_list = await api_client.get(
        "/api/v1/admin/agents?search=ADM_TEST",
        headers=admin_auth_headers,
    )
    assert admin_list.status_code == 200
    admin_id = admin_list.json()["items"][0]["id"]

    # Interdiction d'auto-suppression
    del_self = await api_client.delete(
        f"/api/v1/admin/agents/{admin_id}",
        headers=admin_auth_headers,
    )
    assert del_self.status_code == 409
    assert del_self.json()["code"] == "CANNOT_DELETE_SELF"

    # Interdiction de retirer son propre rôle admin
    demote_self = await api_client.put(
        f"/api/v1/admin/agents/{admin_id}",
        headers=admin_auth_headers,
        json={"role": "user"},
    )
    assert demote_self.status_code == 409
    assert demote_self.json()["code"] == "CANNOT_LOCK_SELF"

    # Interdiction de s'auto-désactiver
    deactivate_self = await api_client.put(
        f"/api/v1/admin/agents/{admin_id}",
        headers=admin_auth_headers,
        json={"is_active": False},
    )
    assert deactivate_self.status_code == 409
    assert deactivate_self.json()["code"] == "CANNOT_LOCK_SELF"

    # Interdiction de renseigner sa propre date_depart
    depart_self = await api_client.put(
        f"/api/v1/admin/agents/{admin_id}",
        headers=admin_auth_headers,
        json={"date_depart": date(2026, 1, 1).isoformat()},
    )
    assert depart_self.status_code == 409
    assert depart_self.json()["code"] == "CANNOT_LOCK_SELF"

    # Protection RBAC 403 pour un non-admin
    user_headers = await _user_headers(db_session, "NON_ADM_AG")
    forbidden_resp = await api_client.get(
        "/api/v1/admin/agents",
        headers=user_headers,
    )
    assert forbidden_resp.status_code == 403
