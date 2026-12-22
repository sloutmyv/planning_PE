"""Tests CRUD et validations pour les Agents (Étape B & Bloc 2.10)."""
from datetime import date, timedelta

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


async def _create_org_hierarchy(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> tuple[dict, dict, dict]:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_AG", "nom": "Service Agents"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_AG", "nom": "Exploitation", "service_id": service["id"]},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe Quart A", "departement_id": dept["id"]},
        )
    ).json()
    return service, dept, team


async def test_agents_crud_lifecycle_and_computed_acces(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service, dept, team = await _create_org_hierarchy(api_client, admin_auth_headers)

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
            "service_id": service["id"],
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
    assert created["acces_planning"] == "ecriture_equipe"
    assert created["service_id"] == service["id"]
    assert created["service_nom"] == "Service Agents"
    assert created["departement_id"] == dept["id"]
    assert created["departement_nom"] == "Exploitation"
    assert created["equipe_id"] == team["id"]
    assert created["equipe_nom"] == "Équipe Quart A"
    assert created["is_local_account"] is False
    assert created["is_active"] is True
    for forbidden_field in (
        "password_hash",
        "n_chambre",
        "arret_navette",
        "manager",
        "cadre",
        "eligible_derogation_60h",
        "quotite",
        "contrat_heures",
        "is_cadre_astreinte",
        "is_chef_centrale",
        "is_delegataire_chef",
        "is_top5",
        "site_id",
    ):
        assert forbidden_field not in created
    agent_id = created["id"]

    # Get
    get_resp = await api_client.get(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["equipe_nom"] == "Équipe Quart A"

    # Update (inclut changement de rôle -> acces_planning recalculé)
    upd_resp = await api_client.put(
        f"/api/v1/admin/agents/{agent_id}",
        headers=admin_auth_headers,
        json={
            "nom": "Martin-Dupont",
            "email": "",
            "telephone": "   ",
            "role": "cadre",
            "equipe_id": None,
        },
    )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["nom"] == "Martin-Dupont"
    assert updated["email"] is None
    assert updated["telephone"] is None
    assert updated["role"] == "cadre"
    assert updated["acces_planning"] == "ecriture_service"
    assert updated["equipe_id"] is None
    assert updated["equipe_nom"] is None
    assert updated["service_nom"] == "Service Agents"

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
    service, dept, team = await _create_org_hierarchy(api_client, admin_auth_headers)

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
            "service_id": service["id"],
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
            "role": "agent",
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
            "role": "agent",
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
        f"&service_id={service['id']}&departement_id={dept['id']}&equipe_id={team['id']}",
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
    bad_service = await api_client.post(
        "/api/v1/admin/agents",
        headers=admin_auth_headers,
        json={"matricule": "FK1", "nom": "A", "prenom": "B", "service_id": 99999},
    )
    assert bad_service.status_code == 404
    assert bad_service.json()["code"] == "NOT_FOUND"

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
        {"matricule": "   ", "nom": "A", "prenom": "B"},
        {"matricule": "V2", "nom": "  ", "prenom": "B"},
        {"matricule": "V3", "nom": "A", "prenom": "B", "role": "user"},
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
    assert no_email_1.json()["role"] == "agent"
    assert no_email_1.json()["acces_planning"] == "lecture_seul"
    agent_id = no_email_1.json()["id"]

    # Null explicite sur champs requis lors de l'update -> 422
    for field_name in (
        "matricule",
        "nom",
        "prenom",
        "role",
        "statut",
        "type_agent",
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
        json={"role": "agent"},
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


async def _create_transfer_setup(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> dict:
    svc_a = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "SVC_A", "nom": "Service A"},
        )
    ).json()
    dept_a = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DEPT_A", "nom": "Département A", "service_id": svc_a["id"]},
        )
    ).json()
    team_a = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe A", "departement_id": dept_a["id"]},
        )
    ).json()
    poste_a = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Poste A"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{team_a['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste_a["id"]},
    )

    svc_b = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "SVC_B", "nom": "Service B"},
        )
    ).json()
    dept_b = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "DEPT_B", "nom": "Département B", "service_id": svc_b["id"]},
        )
    ).json()
    team_b = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe B", "departement_id": dept_b["id"]},
        )
    ).json()
    poste_b = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Poste B"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{team_b['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste_b["id"]},
    )

    return {
        "svc_a": svc_a,
        "dept_a": dept_a,
        "team_a": team_a,
        "poste_a": poste_a,
        "svc_b": svc_b,
        "dept_b": dept_b,
        "team_b": team_b,
        "poste_b": poste_b,
    }


async def test_agent_transfer_immediate_with_poste_and_history(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    setup = await _create_transfer_setup(api_client, admin_auth_headers)
    today = date.today()
    start_a = today - timedelta(days=30)

    agent = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR001",
                "nom": "Muté",
                "prenom": "Jean",
                "service_id": setup["svc_a"]["id"],
                "departement_id": setup["dept_a"]["id"],
                "equipe_id": setup["team_a"]["id"],
            },
        )
    ).json()

    assign_resp = await api_client.post(
        f"/api/v1/admin/equipes/{setup['team_a']['id']}/postes/{setup['poste_a']['id']}/agents",
        headers=admin_auth_headers,
        json={"user_id": agent["id"], "date_debut": start_a.isoformat()},
    )
    assert assign_resp.status_code == 201

    transfer_resp = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "departement_id": setup["dept_b"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "poste_id": setup["poste_b"]["id"],
            "date_effet": today.isoformat(),
        },
    )
    assert transfer_resp.status_code == 200
    body = transfer_resp.json()
    assert body["closed_affectations"] == 1
    assert body["created_affectation_id"] is not None
    assert body["effective_immediately"] is True
    assert body["agent"]["service_id"] == setup["svc_b"]["id"]
    assert body["agent"]["service_nom"] == "Service B"
    assert body["agent"]["departement_id"] == setup["dept_b"]["id"]
    assert body["agent"]["departement_nom"] == "Département B"
    assert body["agent"]["equipe_id"] == setup["team_b"]["id"]
    assert body["agent"]["equipe_nom"] == "Équipe B"

    history_resp = await api_client.get(
        f"/api/v1/admin/agents/{agent['id']}/affectations",
        headers=admin_auth_headers,
    )
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 2

    current_aff, old_aff = history
    assert current_aff["id"] == body["created_affectation_id"]
    assert current_aff["service_id"] == setup["svc_b"]["id"]
    assert current_aff["service_nom"] == "Service B"
    assert current_aff["departement_id"] == setup["dept_b"]["id"]
    assert current_aff["equipe_id"] == setup["team_b"]["id"]
    assert current_aff["poste_id"] == setup["poste_b"]["id"]
    assert current_aff["date_debut"] == today.isoformat()
    assert current_aff["date_fin"] is None
    assert current_aff["active"] is True

    assert old_aff["service_id"] == setup["svc_a"]["id"]
    assert old_aff["equipe_id"] == setup["team_a"]["id"]
    assert old_aff["poste_id"] == setup["poste_a"]["id"]
    assert old_aff["date_debut"] == start_a.isoformat()
    assert old_aff["date_fin"] == (today - timedelta(days=1)).isoformat()
    assert old_aff["active"] is False


async def test_agent_transfer_without_poste_and_future_scheduled(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    setup = await _create_transfer_setup(api_client, admin_auth_headers)
    today = date.today()
    start_a = today - timedelta(days=20)

    # 1. Mutation sans poste : clôture ancienne affectation, maj immédiate rattachement
    agent1 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR002",
                "nom": "SansPoste",
                "prenom": "Luc",
                "service_id": setup["svc_a"]["id"],
                "departement_id": setup["dept_a"]["id"],
                "equipe_id": setup["team_a"]["id"],
            },
        )
    ).json()
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{setup['team_a']['id']}/postes/{setup['poste_a']['id']}/agents",
            headers=admin_auth_headers,
            json={"user_id": agent1["id"], "date_debut": start_a.isoformat()},
        )
    ).status_code == 201

    no_poste_resp = await api_client.post(
        f"/api/v1/admin/agents/{agent1['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "departement_id": setup["dept_b"]["id"],
            "date_effet": today.isoformat(),
        },
    )
    assert no_poste_resp.status_code == 200
    np_body = no_poste_resp.json()
    assert np_body["closed_affectations"] == 1
    assert np_body["created_affectation_id"] is None
    assert np_body["effective_immediately"] is True
    assert np_body["agent"]["service_id"] == setup["svc_b"]["id"]
    assert np_body["agent"]["departement_id"] == setup["dept_b"]["id"]
    assert np_body["agent"]["equipe_id"] is None

    # 2. Mutation planifiée future avec poste : rattachement courant conservé
    future_date = today + timedelta(days=15)
    agent2 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR003",
                "nom": "Futur",
                "prenom": "Alice",
                "service_id": setup["svc_a"]["id"],
                "departement_id": setup["dept_a"]["id"],
                "equipe_id": setup["team_a"]["id"],
            },
        )
    ).json()
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{setup['team_a']['id']}/postes/{setup['poste_a']['id']}/agents",
            headers=admin_auth_headers,
            json={"user_id": agent2["id"], "date_debut": today.isoformat()},
        )
    ).status_code == 201

    future_resp = await api_client.post(
        f"/api/v1/admin/agents/{agent2['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "poste_id": setup["poste_b"]["id"],
            "date_effet": future_date.isoformat(),
        },
    )
    assert future_resp.status_code == 200
    f_body = future_resp.json()
    assert f_body["closed_affectations"] == 1
    assert f_body["created_affectation_id"] is not None
    assert f_body["effective_immediately"] is False
    # Rattachement courant toujours sur service A
    assert f_body["agent"]["service_id"] == setup["svc_a"]["id"]
    assert f_body["agent"]["departement_id"] == setup["dept_a"]["id"]
    assert f_body["agent"]["equipe_id"] == setup["team_a"]["id"]

    f_hist = (
        await api_client.get(
            f"/api/v1/admin/agents/{agent2['id']}/affectations",
            headers=admin_auth_headers,
        )
    ).json()
    assert len(f_hist) == 2
    assert f_hist[0]["date_debut"] == future_date.isoformat()
    assert f_hist[0]["active"] is False
    assert f_hist[1]["date_fin"] == (future_date - timedelta(days=1)).isoformat()
    assert f_hist[1]["active"] is True


async def test_agent_transfer_errors_conflicts_and_validations(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    setup = await _create_transfer_setup(api_client, admin_auth_headers)
    today = date.today()

    agent = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR_ERR",
                "nom": "Erreur",
                "prenom": "Marc",
                "service_id": setup["svc_a"]["id"],
                "departement_id": setup["dept_a"]["id"],
                "equipe_id": setup["team_a"]["id"],
            },
        )
    ).json()
    occupant = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR_OCC",
                "nom": "Occupant",
                "prenom": "Paul",
                "service_id": setup["svc_b"]["id"],
                "departement_id": setup["dept_b"]["id"],
                "equipe_id": setup["team_b"]["id"],
            },
        )
    ).json()

    # 404 agent inconnu (GET affectations & POST transfer)
    assert (
        await api_client.get(
            "/api/v1/admin/agents/999999/affectations",
            headers=admin_auth_headers,
        )
    ).status_code == 404
    assert (
        await api_client.post(
            "/api/v1/admin/agents/999999/transfer",
            headers=admin_auth_headers,
            json={"service_id": setup["svc_b"]["id"], "date_effet": today.isoformat()},
        )
    ).status_code == 404

    # 404 service inconnu
    bad_svc = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={"service_id": 999999, "date_effet": today.isoformat()},
    )
    assert bad_svc.status_code == 404
    assert bad_svc.json()["field"] == "service_id"

    # 422 poste_id sans equipe_id
    no_eq = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "poste_id": setup["poste_b"]["id"],
            "date_effet": today.isoformat(),
        },
    )
    assert no_eq.status_code == 422

    # 422 hiérarchie incohérente : équipe d'un autre service
    wrong_eq = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_a"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "date_effet": today.isoformat(),
        },
    )
    assert wrong_eq.status_code == 422
    assert wrong_eq.json()["field"] == "equipe_id"

    # 404 poste inconnu / non rattaché à l'équipe cible
    bad_poste = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "poste_id": 999999,
            "date_effet": today.isoformat(),
        },
    )
    assert bad_poste.status_code == 404
    assert bad_poste.json()["field"] == "poste_id"

    # 409 CONFLICT_OVERLAP si affectation existante débute >= date_effet
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{setup['team_a']['id']}/postes/{setup['poste_a']['id']}/agents",
            headers=admin_auth_headers,
            json={"user_id": agent["id"], "date_debut": today.isoformat()},
        )
    ).status_code == 201

    overlap_self = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "poste_id": setup["poste_b"]["id"],
            "date_effet": today.isoformat(),
        },
    )
    assert overlap_self.status_code == 409
    assert overlap_self.json()["code"] == "CONFLICT_OVERLAP"
    assert overlap_self.json()["field"] == "date_effet"

    # 409 CONFLICT_OVERLAP si poste cible déjà occupé par un autre agent (vérifie rollback propre)
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{setup['team_b']['id']}/postes/{setup['poste_b']['id']}/agents",
            headers=admin_auth_headers,
            json={
                "user_id": occupant["id"],
                "date_debut": (today - timedelta(days=5)).isoformat(),
            },
        )
    ).status_code == 201

    later_date = today + timedelta(days=5)
    overlap_poste = await api_client.post(
        f"/api/v1/admin/agents/{agent['id']}/transfer",
        headers=admin_auth_headers,
        json={
            "service_id": setup["svc_b"]["id"],
            "equipe_id": setup["team_b"]["id"],
            "poste_id": setup["poste_b"]["id"],
            "date_effet": later_date.isoformat(),
        },
    )
    assert overlap_poste.status_code == 409
    assert overlap_poste.json()["code"] == "CONFLICT_OVERLAP"
    assert overlap_poste.json()["field"] == "poste_id"
    assert "Paul Occupant" in overlap_poste.json()["detail"]

    # Vérifier que l'affectation d'origine de l'agent n'a PAS été clôturée après le rollback
    hist_after_rollback = (
        await api_client.get(
            f"/api/v1/admin/agents/{agent['id']}/affectations",
            headers=admin_auth_headers,
        )
    ).json()
    assert len(hist_after_rollback) == 1
    assert hist_after_rollback[0]["date_fin"] is None
