"""Tests d'intégration pour setup-status, composition d'équipe, verrouillage/détachement et accès service."""
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import assert_service_access
from app.core.exceptions import AppError
from app.models.user import AccesPlanning, User, UserRole


async def test_setup_status_counts(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    empty_resp = await api_client.get(
        "/api/v1/admin/setup-status",
        headers=admin_auth_headers,
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "services": 0,
        "departements": 0,
        "equipes": 0,
        "postes": 0,
        "equipe_postes": 0,
        "agents": 1,  # ADM_TEST créé par la fixture
        "affectations_agent_poste": 0,
        "types_horaire": 0,
        "types_horaire_roulement": 0,
        "plans_journalier": 0,
        "plans_journalier_roulement": 0,
        "plans_roulement": 0,
    }

    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "DON", "nom": "Doniambo"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "EXP", "nom": "Exploitation", "service_id": service["id"]},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Quart 1", "departement_id": dept["id"]},
        )
    ).json()
    poste = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Chef de quart"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )
    agent = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "AG1", "nom": "Test", "prenom": "One"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": agent["id"],
            "date_debut": date.today().isoformat(),
        },
    )
    t_r = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "JTC",
                "nom": "Jour",
                "couleur": "#2563EB",
                "utilisable_dans_roulement": True,
            },
        )
    ).json()
    t_nr = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "CP",
                "nom": "Congés",
                "couleur": "#10B981",
                "utilisable_dans_roulement": False,
            },
        )
    ).json()
    pj_r = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "Plan Jour",
                "type_horaire_id": t_r["id"],
                "service_id": service["id"],
            },
        )
    ).json()
    await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Plan Jour 2",
            "type_horaire_id": t_r["id"],
            "service_id": service["id"],
        },
    )
    await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Cycle 1",
            "duree_semaines": 1,
            "service_id": service["id"],
            "sequence": [
                {"semaine": 1, "jours": [{"jour": 1, "plan_journalier_ids": [pj_r["id"]]}]}
            ],
        },
    )

    resp = await api_client.get(
        "/api/v1/admin/setup-status",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json() == {
        "services": 1,
        "departements": 1,
        "equipes": 1,
        "postes": 1,
        "equipe_postes": 1,
        "agents": 2,
        "affectations_agent_poste": 1,
        "types_horaire": 2,
        "types_horaire_roulement": 1,
        "plans_journalier": 2,
        "plans_journalier_roulement": 2,
        "plans_roulement": 1,
    }


async def test_team_composition_overlap_and_unassigned_agents(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_C", "nom": "Service Comp"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_C", "nom": "Dept Comp", "service_id": service["id"]},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe Comp", "departement_id": dept["id"]},
        )
    ).json()
    p1 = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Poste 1"},
        )
    ).json()
    p2 = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Poste 2"},
        )
    ).json()

    # Attach p1 et p2 ; doublon autorisé (2e instance distincte), puis retiré pour la suite du test
    attach_1 = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": p1["id"]},
    )
    assert attach_1.status_code == 201
    dup_attach = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": p1["id"]},
    )
    assert dup_attach.status_code == 201
    assert dup_attach.json()["id"] != attach_1.json()["id"]
    del_dup = await api_client.delete(
        f"/api/v1/admin/equipes/{team['id']}/equipe-postes/{dup_attach.json()['id']}",
        headers=admin_auth_headers,
    )
    assert del_dup.status_code == 204
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{team['id']}/postes",
            headers=admin_auth_headers,
            json={"poste_id": p2["id"]},
        )
    ).status_code == 201

    # Deux agents : ag1 affecté sur p1 (couvrant aujourd'hui), ag2 rattaché à l'équipe sans affectation
    ag1 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "COMP1", "nom": "Assigné", "prenom": "Un"},
        )
    ).json()
    ag2 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "COMP2",
                "nom": "Libre",
                "prenom": "Deux",
                "service_id": service["id"],
                "departement_id": dept["id"],
                "equipe_id": team["id"],
            },
        )
    ).json()

    today = date.today()
    # Validation date_fin < date_debut -> 422
    bad_dates = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag1["id"],
            "date_debut": today.isoformat(),
            "date_fin": (today - timedelta(days=1)).isoformat(),
        },
    )
    assert bad_dates.status_code == 422

    # Affectation valide couvrant aujourd'hui
    assign_resp = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag1["id"],
            "date_debut": (today - timedelta(days=5)).isoformat(),
            "date_fin": (today + timedelta(days=30)).isoformat(),
        },
    )
    assert assign_resp.status_code == 201
    aff_id = assign_resp.json()["affectation_id"]
    assert assign_resp.json()["active"] is True

    # Synchronisation automatique de user.equipe_id / departement_id / service_id
    ag1_after = (
        await api_client.get(
            f"/api/v1/admin/agents/{ag1['id']}",
            headers=admin_auth_headers,
        )
    ).json()
    assert ag1_after["equipe_id"] == team["id"]
    assert ag1_after["departement_id"] == dept["id"]
    assert ag1_after["service_id"] == service["id"]

    # Chevauchement de période -> 409 CONFLICT_OVERLAP (même sur un autre poste)
    overlap_resp = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p2['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag1["id"],
            "date_debut": (today + timedelta(days=10)).isoformat(),
            "date_fin": None,
        },
    )
    assert overlap_resp.status_code == 409
    assert overlap_resp.json()["code"] == "CONFLICT_OVERLAP"
    ov_debut = (today - timedelta(days=5)).strftime("%d/%m/%Y")
    ov_fin = (today + timedelta(days=30)).strftime("%d/%m/%Y")
    assert overlap_resp.json()["detail"] == (
        f"{ag1['prenom']} {ag1['nom']} est déjà affecté au poste « {p1['nom']} » "
        f"(équipe « {team['nom']} ») du {ov_debut} au {ov_fin}"
    )

    # Période future non chevauchante -> 201
    future_resp = await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p2['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag1["id"],
            "date_debut": (today + timedelta(days=31)).isoformat(),
            "date_fin": None,
        },
    )
    assert future_resp.status_code == 201
    assert future_resp.json()["active"] is False
    future_aff_id = future_resp.json()["affectation_id"]

    # GET composition : postes, agents, unassigned_agents et compteurs sur TeamOut
    comp_resp = await api_client.get(
        f"/api/v1/admin/equipes/{team['id']}/composition",
        headers=admin_auth_headers,
    )
    assert comp_resp.status_code == 200
    comp = comp_resp.json()
    assert comp["team"]["postes_count"] == 2
    assert comp["team"]["agents_count"] == 2
    assert len(comp["postes"]) == 2
    assert "couleur" not in comp["postes"][0]
    assert "code" not in comp["postes"][0]
    assert comp["postes"][0]["ordre"] == 10
    assert comp["postes"][0]["agents_historique"] == []
    assert comp["postes"][0]["plans_roulement"] == []
    assert comp["postes"][0]["plans_roulement_historique"] == []
    assert comp["postes"][0]["jours_feries"] == []
    assert len(comp["postes"][0]["agents"]) == 1
    assert comp["postes"][0]["agents"][0]["matricule"] == "COMP1"
    assert [u["id"] for u in comp["unassigned_agents"]] == [ag2["id"]]

    # DELETE poste bloqué 409 avec context.links
    del_poste_blocked = await api_client.delete(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}",
        headers=admin_auth_headers,
    )
    assert del_poste_blocked.status_code == 409
    ctx = del_poste_blocked.json()["context"]
    assert ctx["entity"] == "equipe_poste"
    assert ctx["can_close"] is False
    assert ctx["links"][0]["count"] == 1

    # Suppression affectations puis détachement poste -> 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{team['id']}/affectations/{aff_id}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{team['id']}/affectations/{future_aff_id}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204


async def test_deletion_guard_and_detach_links_across_all_entities(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    s1 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S1", "nom": "Service 1"},
        )
    ).json()
    s2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S2", "nom": "Service 2"},
        )
    ).json()
    d1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D1", "nom": "Dept 1", "service_id": s1["id"]},
        )
    ).json()
    d2 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D2", "nom": "Dept 2", "service_id": s2["id"]},
        )
    ).json()
    t1 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Team 1", "departement_id": d1["id"]},
        )
    ).json()
    t2 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Team 2", "departement_id": d2["id"]},
        )
    ).json()
    poste = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Poste Test"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )

    mgr = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "MGR_L",
                "nom": "Manager",
                "prenom": "Link",
                "role": "manager",
                "service_id": s1["id"],
                "departement_id": d1["id"],
                "equipe_id": t1["id"],
            },
        )
    ).json()
    await api_client.put(
        f"/api/v1/admin/equipes/{t1['id']}",
        headers=admin_auth_headers,
        json={"manager_id": mgr["id"]},
    )
    await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={"user_id": mgr["id"], "date_debut": date.today().isoformat()},
    )

    th = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "JTC",
                "nom": "Jour",
                "couleur": "#2563EB",
                "utilisable_dans_roulement": True,
            },
        )
    ).json()
    pj = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "PJ Link",
                "type_horaire_id": th["id"],
                "service_id": s1["id"],
            },
        )
    ).json()
    pr = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={
                "nom": "PR Link",
                "duree_semaines": 1,
                "service_id": s1["id"],
                "sequence": [
                    {"semaine": 1, "jours": [{"jour": 1, "plan_journalier_ids": [pj["id"]]}]}
                ],
            },
        )
    ).json()

    # 1. Verrouillages 409 avec context.links
    for url, expected_entity, expected_can_close in (
        (f"/api/v1/admin/types-horaire/{th['id']}", "type_horaire", False),
        (f"/api/v1/admin/plans-journalier/{pj['id']}", "plan_journalier", False),
        (f"/api/v1/admin/services/{s1['id']}", "service", False),
        (f"/api/v1/admin/departements/{d1['id']}", "departement", True),
        (f"/api/v1/admin/equipes/{t1['id']}", "equipe", False),
        (f"/api/v1/admin/postes/{poste['id']}", "poste", False),
        (f"/api/v1/admin/agents/{mgr['id']}", "agent", True),
    ):
        del_resp = await api_client.delete(url, headers=admin_auth_headers)
        assert del_resp.status_code == 409, url
        body = del_resp.json()
        assert body["code"] == "CONFLICT_IN_USE"
        assert body["context"]["entity"] == expected_entity
        assert body["context"]["can_close"] is expected_can_close
        assert len(body["context"]["links"]) >= 1

    # 2. Réaffectation services s1 -> s2 puis suppression s1
    move_service = await api_client.post(
        f"/api/v1/admin/services/{s1['id']}/detach-links",
        headers=admin_auth_headers,
        json={"target_service_id": s2["id"]},
    )
    assert move_service.status_code == 200
    assert move_service.json()["moved"] == {
        "departements": 1,
        "users": 1,
        "plans_journalier": 1,
        "plans_roulement": 1,
        "jours_feries": 0,
    }
    assert (
        await api_client.delete(
            f"/api/v1/admin/services/{s1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # 3. Réaffectation département d1 -> d2 puis suppression d1
    move_dept = await api_client.post(
        f"/api/v1/admin/departements/{d1['id']}/detach-links",
        headers=admin_auth_headers,
        json={"target_departement_id": d2["id"]},
    )
    assert move_dept.status_code == 200
    assert move_dept.json()["moved"] == {"teams": 1, "users": 1}
    assert (
        await api_client.delete(
            f"/api/v1/admin/departements/{d1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # 4. Réaffectation équipe t1 -> t2 puis suppression t1
    move_team = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/detach-links",
        headers=admin_auth_headers,
        json={"target_equipe_id": t2["id"]},
    )
    assert move_team.status_code == 200
    assert move_team.json()["moved"] == {
        "equipe_postes": 1,
        "affectations_agent_poste": 1,
        "affectations_plan_poste": 0,
        "equipe_poste_jours_feries": 0,
        "users": 1,
    }
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{t1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # 5. Détachement sans cible sur équipe t2 puis suppression t2
    detach_team = await api_client.post(
        f"/api/v1/admin/equipes/{t2['id']}/detach-links",
        headers=admin_auth_headers,
        json={"target_equipe_id": None},
    )
    assert detach_team.status_code == 200
    assert detach_team.json()["detached"] == {
        "equipe_postes": 1,
        "affectations_agent_poste": 1,
        "affectations_plan_poste": 0,
        "equipe_poste_jours_feries": 0,
        "users": 1,
    }
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{t2['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # 6. Réattacher poste et agent sur une nouvelle équipe t3 pour tester detach-links poste et agent
    t3 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={
                "nom": "Team 3",
                "departement_id": d2["id"],
                "manager_id": mgr["id"],
            },
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{t3['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )
    await api_client.post(
        f"/api/v1/admin/equipes/{t3['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={"user_id": mgr["id"], "date_debut": date.today().isoformat()},
    )

    # detach-links agent -> libère manager_id et supprime affectation, puis DELETE agent OK
    detach_agent = await api_client.post(
        f"/api/v1/admin/agents/{mgr['id']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_agent.status_code == 200
    assert detach_agent.json()["detached"] == {
        "managed_teams": 1,
        "affectations_agent_poste": 1,
        "assignments": 0,
    }
    assert (
        await api_client.delete(
            f"/api/v1/admin/agents/{mgr['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # detach-links poste -> détache t3, puis DELETE poste OK
    detach_poste = await api_client.post(
        f"/api/v1/admin/postes/{poste['id']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_poste.status_code == 200
    assert detach_poste.json()["detached"] == {
        "affectations_agent_poste": 0,
        "affectations_plan_poste": 0,
        "equipe_poste_jours_feries": 0,
        "equipe_postes": 1,
    }
    assert (
        await api_client.delete(
            f"/api/v1/admin/postes/{poste['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # Cleanup plan de roulement pour confirmer déblocage plan journalier / type horaire
    assert (
        await api_client.delete(
            f"/api/v1/admin/plans-roulement/{pr['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/plans-journalier/{pj['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/types-horaire/{th['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204


def test_assert_service_access_and_acces_planning_all_roles() -> None:
    admin = User(matricule="A1", nom="A", prenom="A", role=UserRole.admin, service_id=1)
    cadre = User(matricule="C1", nom="C", prenom="C", role=UserRole.cadre, service_id=1)
    manager = User(matricule="M1", nom="M", prenom="M", role=UserRole.manager, service_id=1)
    agent = User(matricule="U1", nom="U", prenom="U", role=UserRole.agent, service_id=1)
    unassigned = User(matricule="U2", nom="U", prenom="U", role=UserRole.agent, service_id=None)

    assert admin.acces_planning == AccesPlanning.ecriture_tout
    assert cadre.acces_planning == AccesPlanning.ecriture_service
    assert manager.acces_planning == AccesPlanning.ecriture_equipe
    assert agent.acces_planning == AccesPlanning.lecture_seul

    # Admin accède à tous les services
    assert_service_access(admin, 1)
    assert_service_access(admin, 2)

    # Autres rôles limités à leur service_id
    for user in (cadre, manager, agent):
        assert_service_access(user, 1)
        with pytest.raises(AppError) as exc_info:
            assert_service_access(user, 2)
        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "SERVICE_ACCESS_DENIED"

    with pytest.raises(AppError) as exc_unassigned:
        assert_service_access(unassigned, 1)
    assert exc_unassigned.value.status_code == 403
    assert exc_unassigned.value.code == "SERVICE_ACCESS_DENIED"


async def test_equipe_poste_ordre_and_agent_affectation_update_history(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_ORD", "nom": "Service Ordre"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_ORD", "nom": "Dept Ordre", "service_id": service["id"]},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe Ordre", "departement_id": dept["id"]},
        )
    ).json()
    p1 = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Alpha"},
        )
    ).json()
    p2 = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Beta"},
        )
    ).json()

    await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": p1["id"], "ordre": 20},
    )
    await api_client.post(
        f"/api/v1/admin/equipes/{team['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": p2["id"], "ordre": 5},
    )

    comp1 = (
        await api_client.get(
            f"/api/v1/admin/equipes/{team['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    assert [p["nom"] for p in comp1["postes"]] == ["Beta", "Alpha"]

    # PUT /{team_id}/postes/{poste_id} pour réordonner p1 avant p2
    upd_ordre = await api_client.put(
        f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}",
        headers=admin_auth_headers,
        json={"ordre": 1},
    )
    assert upd_ordre.status_code == 200
    assert upd_ordre.json()["ordre"] == 1

    comp2 = (
        await api_client.get(
            f"/api/v1/admin/equipes/{team['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    assert [p["nom"] for p in comp2["postes"]] == ["Alpha", "Beta"]

    # Agent avec une affectation active + une autre passée (historique) via PUT clôture
    ag = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "HIST1", "nom": "Histo", "prenom": "Agent"},
        )
    ).json()

    today = date.today()
    aff1 = (
        await api_client.post(
            f"/api/v1/admin/equipes/{team['id']}/postes/{p1['id']}/agents",
            headers=admin_auth_headers,
            json={
                "user_id": ag["id"],
                "date_debut": (today - timedelta(days=30)).isoformat(),
                "date_fin": None,
            },
        )
    ).json()
    assert aff1["active"] is True

    # Rejet date_debut=None -> 422
    null_debut = await api_client.put(
        f"/api/v1/admin/equipes/{team['id']}/affectations/{aff1['affectation_id']}",
        headers=admin_auth_headers,
        json={"date_debut": None},
    )
    assert null_debut.status_code == 422

    # Clôture dans le passé via PUT -> bascule dans agents_historique
    close_resp = await api_client.put(
        f"/api/v1/admin/equipes/{team['id']}/affectations/{aff1['affectation_id']}",
        headers=admin_auth_headers,
        json={"date_fin": (today - timedelta(days=1)).isoformat()},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["active"] is False

    # Nouvelle affectation active sur p2
    aff2 = (
        await api_client.post(
            f"/api/v1/admin/equipes/{team['id']}/postes/{p2['id']}/agents",
            headers=admin_auth_headers,
            json={
                "user_id": ag["id"],
                "date_debut": today.isoformat(),
                "date_fin": None,
            },
        )
    ).json()
    assert aff2["active"] is True

    # Tentative de modifier aff1 pour chevaucher aff2 -> 409 CONFLICT_OVERLAP
    overlap_upd = await api_client.put(
        f"/api/v1/admin/equipes/{team['id']}/affectations/{aff1['affectation_id']}",
        headers=admin_auth_headers,
        json={"date_fin": (today + timedelta(days=5)).isoformat()},
    )
    assert overlap_upd.status_code == 409
    assert overlap_upd.json()["code"] == "CONFLICT_OVERLAP"
    assert overlap_upd.json()["detail"] == (
        f"{ag['prenom']} {ag['nom']} est déjà affecté au poste « {p2['nom']} » "
        f"(équipe « {team['nom']} ») à partir du {today.strftime('%d/%m/%Y')}"
    )

    comp3 = (
        await api_client.get(
            f"/api/v1/admin/equipes/{team['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    poste_a = next(p for p in comp3["postes"] if p["nom"] == "Alpha")
    poste_b = next(p for p in comp3["postes"] if p["nom"] == "Beta")
    assert poste_a["agents"] == []
    assert len(poste_a["agents_historique"]) == 1
    assert poste_a["agents_historique"][0]["affectation_id"] == aff1["affectation_id"]
    assert len(poste_b["agents"]) == 1
    assert poste_b["agents"][0]["affectation_id"] == aff2["affectation_id"]


async def test_double_anti_overlap_on_equipe_poste(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_OVL", "nom": "Service Overlap"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_OVL", "nom": "Dept Overlap", "service_id": service["id"]},
        )
    ).json()
    t1 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe 1", "departement_id": dept["id"]},
        )
    ).json()
    t2 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Équipe 2", "departement_id": dept["id"]},
        )
    ).json()
    poste = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Chef de bloc"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )
    await api_client.post(
        f"/api/v1/admin/equipes/{t2['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )

    ag1 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "OVL1", "nom": "Dupont", "prenom": "Jean"},
        )
    ).json()
    ag2 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "OVL2", "nom": "Martin", "prenom": "Claire"},
        )
    ).json()
    ag3 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "OVL3", "nom": "Durand", "prenom": "Paul"},
        )
    ).json()

    # 1. ag1 occupe (t1, poste) du 2026-01-01 au 2026-03-31
    aff_ag1 = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag1["id"],
            "date_debut": "2026-01-01",
            "date_fin": "2026-03-31",
        },
    )
    assert aff_ag1.status_code == 201

    # 2. ag2 sur (t1, poste) en période chevauchante -> 409 CONFLICT_OVERLAP avec nom de ag1
    post_overlap = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag2["id"],
            "date_debut": "2026-03-15",
            "date_fin": "2026-06-30",
        },
    )
    assert post_overlap.status_code == 409
    assert post_overlap.json()["code"] == "CONFLICT_OVERLAP"
    assert "Jean Dupont" in post_overlap.json()["detail"]

    # 3. ag2 sur (t1, poste) en période consécutive non chevauchante (début 2026-04-01) -> 201
    post_consecutive = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag2["id"],
            "date_debut": "2026-04-01",
            "date_fin": None,
        },
    )
    assert post_consecutive.status_code == 201
    aff_ag2_id = post_consecutive.json()["affectation_id"]

    # 4. PUT sur aff_ag2 élargissant date_debut pour chevaucher ag1 -> 409 CONFLICT_OVERLAP
    put_overlap = await api_client.put(
        f"/api/v1/admin/equipes/{t1['id']}/affectations/{aff_ag2_id}",
        headers=admin_auth_headers,
        json={"date_debut": "2026-03-31"},
    )
    assert put_overlap.status_code == 409
    assert put_overlap.json()["code"] == "CONFLICT_OVERLAP"
    assert "Jean Dupont" in put_overlap.json()["detail"]

    # 5. Même poste dans une AUTRE équipe (t2) sur la même période -> 201 autorisé
    other_team_ok = await api_client.post(
        f"/api/v1/admin/equipes/{t2['id']}/postes/{poste['id']}/agents",
        headers=admin_auth_headers,
        json={
            "user_id": ag3["id"],
            "date_debut": "2026-02-01",
            "date_fin": "2026-05-01",
        },
    )
    assert other_team_ok.status_code == 201

    # 6. detach-links t2 -> t1 migre l'instance de poste de t2 comme 2e instance distincte dans t1 (sans chevauchement)
    detach_overlap = await api_client.post(
        f"/api/v1/admin/equipes/{t2['id']}/detach-links",
        headers=admin_auth_headers,
        json={"target_equipe_id": t1["id"]},
    )
    assert detach_overlap.status_code == 200
    assert detach_overlap.json()["moved"]["equipe_postes"] == 1
    assert detach_overlap.json()["moved"]["affectations_agent_poste"] == 1

    # Vérifier que t1 contient 2 instances de "Chef de bloc" (3 affectations au total) et t2 n'en a plus
    comp_t1 = (
        await api_client.get(
            f"/api/v1/admin/equipes/{t1['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    assert len(comp_t1["postes"]) == 2
    assert all(p["nom"] == "Chef de bloc" for p in comp_t1["postes"])
    assert (
        sum(len(p["agents"]) + len(p["agents_historique"]) for p in comp_t1["postes"])
        == 3
    )

    comp_t2 = (
        await api_client.get(
            f"/api/v1/admin/equipes/{t2['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    assert len(comp_t2["postes"]) == 0


async def test_agent_delete_guard_and_detach_multi_managers(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    svc = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_MM", "nom": "Service Multi Mgr"},
        )
    ).json()
    dept = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D_MM", "nom": "Dept MM", "service_id": svc["id"]},
        )
    ).json()
    mgr1 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "MM_DEL1", "nom": "Un", "prenom": "Mgr", "role": "manager"},
        )
    ).json()
    mgr2 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={"matricule": "MM_DEL2", "nom": "Deux", "prenom": "Mgr", "role": "manager"},
        )
    ).json()
    team = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={
                "nom": "Équipe Duo",
                "departement_id": dept["id"],
                "manager_ids": [mgr1["id"], mgr2["id"]],
            },
        )
    ).json()

    # Le 2e manager (absent de team.manager_id) doit être bloqué en 409 CONFLICT_IN_USE
    del_mgr2 = await api_client.delete(
        f"/api/v1/admin/agents/{mgr2['id']}",
        headers=admin_auth_headers,
    )
    assert del_mgr2.status_code == 409
    assert del_mgr2.json()["code"] == "CONFLICT_IN_USE"
    link_keys = {g["type"] for g in del_mgr2.json()["context"]["links"]}
    assert "managed_teams" in link_keys

    # Détacher mgr1 (manager principal) promeut automatiquement mgr2 en manager_id
    detach_mgr1 = await api_client.post(
        f"/api/v1/admin/agents/{mgr1['id']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_mgr1.status_code == 200
    assert detach_mgr1.json()["detached"]["managed_teams"] == 1

    team_after = (
        await api_client.get(
            f"/api/v1/admin/equipes/{team['id']}",
            headers=admin_auth_headers,
        )
    ).json()
    assert team_after["manager_id"] == mgr2["id"]
    assert team_after["manager_ids"] == [mgr2["id"]]
    assert team_after["manager_nom"] == "Mgr Deux"

    # mgr1 peut maintenant être supprimé proprement
    del_mgr1_ok = await api_client.delete(
        f"/api/v1/admin/agents/{mgr1['id']}",
        headers=admin_auth_headers,
    )
    assert del_mgr1_ok.status_code == 204

