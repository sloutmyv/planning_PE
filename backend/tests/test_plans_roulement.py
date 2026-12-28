"""Tests CRUD, validations métier, protection suppression et RBAC pour Plans de roulement (Bloc 2.5 & 2.7)."""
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


async def _seed_refs(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> dict[str, dict]:
    service1 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "DON", "nom": "Doniambo"},
        )
    ).json()
    service2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "PRO", "nom": "Prony"},
        )
    ).json()
    t_jour = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "JTC",
                "nom": "Jour travaillé conduite",
                "couleur": "#2563EB",
                "utilisable_dans_roulement": True,
            },
        )
    ).json()
    t_cp = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "CP",
                "nom": "Congés payés",
                "couleur": "#10B981",
                "utilisable_dans_roulement": True,
            },
        )
    ).json()
    pj_s1_jour = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "Jour 07-19",
                "type_horaire_id": t_jour["id"],
                "service_id": service1["id"],
                "heure_debut": "07:00:00",
                "heure_fin": "19:00:00",
            },
        )
    ).json()
    pj_s1_nuit = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "Nuit 19-07",
                "type_horaire_id": t_jour["id"],
                "service_id": service1["id"],
                "heure_debut": "19:00:00",
                "heure_fin": "07:00:00",
            },
        )
    ).json()
    pj_s1_cp = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "CP service 1",
                "type_horaire_id": t_cp["id"],
                "service_id": service1["id"],
            },
        )
    ).json()
    # Basculer le type horaire à utilisable_dans_roulement=False pour tester la garde sur PlanRoulement
    assert (
        await api_client.put(
            f"/api/v1/admin/types-horaire/{t_cp['id']}",
            headers=admin_auth_headers,
            json={"utilisable_dans_roulement": False},
        )
    ).status_code == 200
    pj_s2_jour = (
        await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": "Jour Prony",
                "type_horaire_id": t_jour["id"],
                "service_id": service2["id"],
            },
        )
    ).json()

    return {
        "service1": service1,
        "service2": service2,
        "pj_s1_jour": pj_s1_jour,
        "pj_s1_nuit": pj_s1_nuit,
        "pj_s1_cp": pj_s1_cp,
        "pj_s2_jour": pj_s2_jour,
    }


async def test_plans_roulement_crud_cycles_and_52_weeks(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    refs = await _seed_refs(api_client, admin_auth_headers)
    s1 = refs["service1"]
    s2 = refs["service2"]
    pj_jour = refs["pj_s1_jour"]
    pj_nuit = refs["pj_s1_nuit"]

    # Cycle 1 semaine avec multi-créneaux sur un même jour et sans champ type
    c1 = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": " Semaine standard ",
            "description": "",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [
                        {
                            "jour": 1,
                            "plan_journalier_ids": [pj_jour["id"], pj_nuit["id"]],
                        },
                        {"jour": 2, "plan_journalier_ids": [pj_jour["id"]]},
                        {"jour": 6, "plan_journalier_ids": []},
                    ],
                }
            ],
        },
    )
    assert c1.status_code == 201
    p1 = c1.json()
    assert p1["nom"] == "Semaine standard"
    assert p1["description"] is None
    assert "type" not in p1
    assert "temps_pause" not in p1
    assert p1["duree_semaines"] == 1
    assert p1["service_nom"] == "Doniambo"
    assert len(p1["sequence"]) == 1
    assert p1["sequence"][0]["jours"][0]["plan_journalier_ids"] == [
        pj_jour["id"],
        pj_nuit["id"],
    ]
    assert p1["sequence"][0]["jours"][2]["plan_journalier_ids"] == []

    # Cycle 4 semaines + compatibilité legacy plan_journalier_id en entrée
    c4 = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Quart 4x8",
            "description": "Roulement continu 4 semaines",
            "duree_semaines": 4,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [{"jour": 1, "plan_journalier_id": pj_jour["id"]}],
                },
                {
                    "semaine": 4,
                    "jours": [
                        {"jour": 6, "plan_journalier_id": None},
                        {"jour": 7, "plan_journalier_ids": [pj_nuit["id"]]},
                    ],
                },
            ],
        },
    )
    assert c4.status_code == 201
    p4 = c4.json()
    assert p4["duree_semaines"] == 4
    assert "type" not in p4
    assert p4["sequence"][0]["jours"][0]["plan_journalier_ids"] == [pj_jour["id"]]
    assert p4["sequence"][1]["jours"][0]["plan_journalier_ids"] == []

    # Cycle 52 semaines accepté
    c52 = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Annuel 52",
            "duree_semaines": 52,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 52,
                    "jours": [{"jour": 5, "plan_journalier_ids": [pj_jour["id"]]}],
                }
            ],
        },
    )
    assert c52.status_code == 201
    assert c52.json()["duree_semaines"] == 52

    # GET detail
    get_resp = await api_client.get(
        f"/api/v1/admin/plans-roulement/{p4['id']}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["nom"] == "Quart 4x8"
    assert "type" not in get_resp.json()

    get_404 = await api_client.get(
        "/api/v1/admin/plans-roulement/999999",
        headers=admin_auth_headers,
    )
    assert get_404.status_code == 404

    # PUT update valide + rejet null explicite
    upd = await api_client.put(
        f"/api/v1/admin/plans-roulement/{p1['id']}",
        headers=admin_auth_headers,
        json={"nom": "Semaine standard v2"},
    )
    assert upd.status_code == 200
    assert upd.json()["nom"] == "Semaine standard v2"
    assert "temps_pause" not in upd.json()

    null_upd = await api_client.put(
        f"/api/v1/admin/plans-roulement/{p1['id']}",
        headers=admin_auth_headers,
        json={"duree_semaines": None},
    )
    assert null_upd.status_code == 422

    # Même nom autorisé sur 2 services différents -> 201
    other_service = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Quart 4x8",
            "duree_semaines": 4,
            "service_id": s2["id"],
            "sequence": [],
        },
    )
    assert other_service.status_code == 201

    # Doublon (service_id, nom) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Quart 4x8",
            "duree_semaines": 4,
            "service_id": s1["id"],
            "sequence": [],
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # Filtres, search et pagination
    list_all = await api_client.get(
        "/api/v1/admin/plans-roulement?page=1&page_size=2",
        headers=admin_auth_headers,
    )
    assert list_all.status_code == 200
    body = list_all.json()
    assert body["total"] == 4
    assert body["pages"] == 2
    assert len(body["items"]) == 2
    assert "type" not in body["items"][0]

    by_service = await api_client.get(
        f"/api/v1/admin/plans-roulement?service_id={s2['id']}",
        headers=admin_auth_headers,
    )
    assert by_service.status_code == 200
    assert by_service.json()["total"] == 1
    assert by_service.json()["items"][0]["service_nom"] == "Prony"

    by_search = await api_client.get(
        "/api/v1/admin/plans-roulement?search=annuel",
        headers=admin_auth_headers,
    )
    assert by_search.status_code == 200
    assert by_search.json()["total"] == 1
    assert by_search.json()["items"][0]["nom"] == "Annuel 52"

    # Delete
    del_ok = await api_client.delete(
        f"/api/v1/admin/plans-roulement/{c52.json()['id']}",
        headers=admin_auth_headers,
    )
    assert del_ok.status_code == 204

    del_404 = await api_client.delete(
        "/api/v1/admin/plans-roulement/999999",
        headers=admin_auth_headers,
    )
    assert del_404.status_code == 404


async def test_plans_roulement_validation_errors(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    refs = await _seed_refs(api_client, admin_auth_headers)
    s1 = refs["service1"]
    s2 = refs["service2"]
    pj_s1_jour = refs["pj_s1_jour"]
    pj_s1_cp = refs["pj_s1_cp"]
    pj_s2_jour = refs["pj_s2_jour"]

    # duree_semaines = 0 ou 53 -> 422
    for invalid_payload in (
        {"nom": "Bad 0", "duree_semaines": 0, "service_id": s1["id"]},
        {"nom": "Bad 53", "duree_semaines": 53, "service_id": s1["id"]},
    ):
        resp = await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json=invalid_payload,
        )
        assert resp.status_code == 422

    # semaine > duree_semaines sur POST -> 422
    over_duration = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Semaine trop grande",
            "duree_semaines": 2,
            "service_id": s1["id"],
            "sequence": [{"semaine": 3, "jours": []}],
        },
    )
    assert over_duration.status_code == 422

    # Doublon de semaine -> 422
    dup_week = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Doublon semaine",
            "duree_semaines": 2,
            "service_id": s1["id"],
            "sequence": [
                {"semaine": 1, "jours": []},
                {"semaine": 1, "jours": []},
            ],
        },
    )
    assert dup_week.status_code == 422

    # Doublon de jour dans une même semaine -> 422
    dup_day = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Doublon jour",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [
                        {"jour": 1, "plan_journalier_ids": [pj_s1_jour["id"]]},
                        {"jour": 1, "plan_journalier_ids": []},
                    ],
                }
            ],
        },
    )
    assert dup_day.status_code == 422

    # Doublon de roulement journalier sur le même jour -> 422
    dup_pj_same_day = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Doublon PJ même jour",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [
                        {
                            "jour": 1,
                            "plan_journalier_ids": [
                                pj_s1_jour["id"],
                                pj_s1_jour["id"],
                            ],
                        },
                    ],
                }
            ],
        },
    )
    assert dup_pj_same_day.status_code == 422

    # plan_journalier_id inexistant -> 404 PLAN_JOURNALIER_NOT_FOUND
    missing_pj = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "PJ inconnu",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [{"jour": 1, "plan_journalier_ids": [999999]}],
                }
            ],
        },
    )
    assert missing_pj.status_code == 404
    assert missing_pj.json()["code"] == "PLAN_JOURNALIER_NOT_FOUND"

    # plan_journalier_id d'un type horaire utilisable_dans_roulement=False -> 422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE
    ineligible_pj = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "PJ CP",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [{"jour": 1, "plan_journalier_ids": [pj_s1_cp["id"]]}],
                }
            ],
        },
    )
    assert ineligible_pj.status_code == 422
    assert ineligible_pj.json()["code"] == "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE"

    # plan_journalier_id d'un autre service sur POST -> 422 PLAN_JOURNALIER_SERVICE_MISMATCH
    mismatch_post = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "PJ autre service",
            "duree_semaines": 1,
            "service_id": s1["id"],
            "sequence": [
                {
                    "semaine": 1,
                    "jours": [{"jour": 1, "plan_journalier_ids": [pj_s2_jour["id"]]}],
                }
            ],
        },
    )
    assert mismatch_post.status_code == 422
    assert mismatch_post.json()["code"] == "PLAN_JOURNALIER_SERVICE_MISMATCH"

    # Créer un plan valide sur 3 semaines avec semaine 3 renseignée pour tester PUT
    created = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={
                "nom": "Plan PUT tests",
                "duree_semaines": 3,
                "service_id": s1["id"],
                "sequence": [
                    {
                        "semaine": 3,
                        "jours": [
                            {"jour": 1, "plan_journalier_ids": [pj_s1_jour["id"]]}
                        ],
                    }
                ],
            },
        )
    ).json()

    # Réduction de duree_semaines sur PUT rendant semaine 3 invalide -> 422 INVALID_SEQUENCE
    reduce_dur = await api_client.put(
        f"/api/v1/admin/plans-roulement/{created['id']}",
        headers=admin_auth_headers,
        json={"duree_semaines": 2},
    )
    assert reduce_dur.status_code == 422
    assert reduce_dur.json()["code"] == "INVALID_SEQUENCE"

    # Changement de service_id sur PUT avec séquence référençant service1 -> 422 PLAN_JOURNALIER_SERVICE_MISMATCH
    change_service = await api_client.put(
        f"/api/v1/admin/plans-roulement/{created['id']}",
        headers=admin_auth_headers,
        json={"service_id": s2["id"]},
    )
    assert change_service.status_code == 422
    assert change_service.json()["code"] == "PLAN_JOURNALIER_SERVICE_MISMATCH"


async def test_delete_plan_journalier_protected_by_plan_roulement(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    refs = await _seed_refs(api_client, admin_auth_headers)
    s1 = refs["service1"]
    pj_jour = refs["pj_s1_jour"]
    pj_nuit = refs["pj_s1_nuit"]

    roulement = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={
                "nom": "Roulement protect",
                "duree_semaines": 1,
                "service_id": s1["id"],
                "sequence": [
                    {
                        "semaine": 1,
                        "jours": [
                            {
                                "jour": 1,
                                "plan_journalier_ids": [pj_jour["id"], pj_nuit["id"]],
                            }
                        ],
                    }
                ],
            },
        )
    ).json()

    # Suppression du roulement journalier référencé dans plan_journalier_ids -> 409 CONFLICT_IN_USE
    del_blocked = await api_client.delete(
        f"/api/v1/admin/plans-journalier/{pj_jour['id']}",
        headers=admin_auth_headers,
    )
    assert del_blocked.status_code == 409
    assert del_blocked.json()["code"] == "CONFLICT_IN_USE"

    del_blocked_nuit = await api_client.delete(
        f"/api/v1/admin/plans-journalier/{pj_nuit['id']}",
        headers=admin_auth_headers,
    )
    assert del_blocked_nuit.status_code == 409
    assert del_blocked_nuit.json()["code"] == "CONFLICT_IN_USE"

    # Suppression du plan de roulement, puis suppression du plan journalier -> 204
    del_r = await api_client.delete(
        f"/api/v1/admin/plans-roulement/{roulement['id']}",
        headers=admin_auth_headers,
    )
    assert del_r.status_code == 204

    del_pj_ok = await api_client.delete(
        f"/api/v1/admin/plans-journalier/{pj_jour['id']}",
        headers=admin_auth_headers,
    )
    assert del_pj_ok.status_code == 204


async def test_plans_roulement_rbac_non_admin_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _user_headers(db_session, "U_RBAC_25")
    resp = await api_client.get("/api/v1/admin/plans-roulement", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == "ADMIN_REQUIRED"


async def test_affectation_plan_poste_lifecycle_validation_and_protection(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    refs = await _seed_refs(api_client, admin_auth_headers)
    s1 = refs["service1"]
    s2 = refs["service2"]

    dept1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D1", "nom": "Exploitation", "service_id": s1["id"]},
        )
    ).json()
    team1 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"nom": "Quart 1", "departement_id": dept1["id"]},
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
        f"/api/v1/admin/equipes/{team1['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )

    pr_s1 = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={"nom": "Cycle S1", "duree_semaines": 1, "service_id": s1["id"]},
        )
    ).json()
    pr_s1_b = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={"nom": "Cycle S1 B", "duree_semaines": 2, "service_id": s1["id"]},
        )
    ).json()
    pr_s2 = (
        await api_client.post(
            "/api/v1/admin/plans-roulement",
            headers=admin_auth_headers,
            json={"nom": "Cycle S2", "duree_semaines": 1, "service_id": s2["id"]},
        )
    ).json()

    today = date.today()

    # Service mismatch -> 422 PLAN_ROULEMENT_SERVICE_MISMATCH
    mismatch = await api_client.post(
        f"/api/v1/admin/equipes/{team1['id']}/postes/{poste['id']}/plans-roulement",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": pr_s2["id"],
            "date_debut": today.isoformat(),
        },
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "PLAN_ROULEMENT_SERVICE_MISMATCH"

    # Affectation passée (historique)
    past_aff = await api_client.post(
        f"/api/v1/admin/equipes/{team1['id']}/postes/{poste['id']}/plans-roulement",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": pr_s1["id"],
            "date_debut": (today - timedelta(days=60)).isoformat(),
            "date_fin": (today - timedelta(days=1)).isoformat(),
        },
    )
    assert past_aff.status_code == 201
    assert past_aff.json()["active"] is False

    # Affectation active
    cur_aff = await api_client.post(
        f"/api/v1/admin/equipes/{team1['id']}/postes/{poste['id']}/plans-roulement",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": pr_s1_b["id"],
            "date_debut": today.isoformat(),
            "date_fin": None,
        },
    )
    assert cur_aff.status_code == 201
    assert cur_aff.json()["active"] is True
    assert "type" not in cur_aff.json()
    cur_id = cur_aff.json()["affectation_id"]

    # Chevauchement -> 409 CONFLICT_OVERLAP
    overlap = await api_client.post(
        f"/api/v1/admin/equipes/{team1['id']}/postes/{poste['id']}/plans-roulement",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": pr_s1["id"],
            "date_debut": (today + timedelta(days=2)).isoformat(),
        },
    )
    assert overlap.status_code == 409
    assert overlap.json()["code"] == "CONFLICT_OVERLAP"

    # PUT modification dates
    upd = await api_client.put(
        f"/api/v1/admin/equipes/{team1['id']}/affectations-plan/{cur_id}",
        headers=admin_auth_headers,
        json={"date_fin": (today + timedelta(days=30)).isoformat()},
    )
    assert upd.status_code == 200
    assert upd.json()["date_fin"] == (today + timedelta(days=30)).isoformat()

    # Composition distingue plans_roulement et plans_roulement_historique
    comp = (
        await api_client.get(
            f"/api/v1/admin/equipes/{team1['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    p_comp = comp["postes"][0]
    assert len(p_comp["plans_roulement"]) == 1
    assert p_comp["plans_roulement"][0]["plan_roulement_id"] == pr_s1_b["id"]
    assert "type" not in p_comp["plans_roulement"][0]
    assert len(p_comp["plans_roulement_historique"]) == 1
    assert p_comp["plans_roulement_historique"][0]["plan_roulement_id"] == pr_s1["id"]
    assert "type" not in p_comp["plans_roulement_historique"][0]

    # Suppression plan roulement protégée -> 409 CONFLICT_IN_USE
    del_blocked = await api_client.delete(
        f"/api/v1/admin/plans-roulement/{pr_s1_b['id']}",
        headers=admin_auth_headers,
    )
    assert del_blocked.status_code == 409
    assert del_blocked.json()["code"] == "CONFLICT_IN_USE"

    # detach-links puis suppression OK
    detach = await api_client.post(
        f"/api/v1/admin/plans-roulement/{pr_s1_b['id']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach.status_code == 200
    assert detach.json()["detached"] == {"affectations_plan_poste": 1}
    assert (
        await api_client.delete(
            f"/api/v1/admin/plans-roulement/{pr_s1_b['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # DELETE affectation-plan directe -> 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{team1['id']}/affectations-plan/{past_aff.json()['affectation_id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204


async def test_plan_roulement_est_quart_crud(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    """Vérifie la valeur par défaut (False) et la persistance de est_quart sur PlanRoulement."""
    refs = await _seed_refs(api_client, admin_auth_headers)

    r_default = await api_client.post(
        "/api/v1/admin/plans-roulement",
        headers=admin_auth_headers,
        json={
            "nom": "Plan standard",
            "service_id": refs["service1"]["id"],
            "duree_semaines": 1,
            "sequence": [],
        },
    )
    assert r_default.status_code == 201, r_default.text
    p_def = r_default.json()
    assert p_def["est_quart"] is False

    r_upd = await api_client.put(
        f"/api/v1/admin/plans-roulement/{p_def['id']}",
        headers=admin_auth_headers,
        json={"est_quart": True},
    )
    assert r_upd.status_code == 200, r_upd.text
    assert r_upd.json()["est_quart"] is True

    r_get = await api_client.get(
        f"/api/v1/admin/plans-roulement/{p_def['id']}",
        headers=admin_auth_headers,
    )
    assert r_get.status_code == 200
    assert r_get.json()["est_quart"] is True

    r_null = await api_client.put(
        f"/api/v1/admin/plans-roulement/{p_def['id']}",
        headers=admin_auth_headers,
        json={"est_quart": None},
    )
    assert r_null.status_code == 422
