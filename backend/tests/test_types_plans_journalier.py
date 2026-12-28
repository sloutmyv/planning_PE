"""Tests CRUD, validations, seed et RBAC pour Types horaire et Plans journalier (Bloc 2.4)."""
import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_default_shift_types, seed_vacant_agent
from app.models.shift_type import ShiftType
from app.models.user import User, UserRole


async def _user_headers(db_session: AsyncSession, matricule: str) -> dict[str, str]:
    user = User(matricule=matricule, nom="Agent", prenom="Simple", role=UserRole.agent)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def test_types_horaire_crud_filter_and_validations(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    # Couleur hex invalide -> 422
    bad_color = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": "BAD",
            "nom": "Mauvaise couleur",
            "couleur": "blue",
            "utilisable_dans_roulement": True,
        },
    )
    assert bad_color.status_code == 422

    # Create utilisable=True
    c1 = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": " JT ",
            "nom": " Jour travaillé ",
            "couleur": "#3b82f6",
            "utilisable_dans_roulement": True,
        },
    )
    assert c1.status_code == 201
    t1 = c1.json()
    assert t1["code"] == "JT"
    assert t1["nom"] == "Jour travaillé"
    assert t1["couleur"] == "#3B82F6"
    assert t1["utilisable_dans_roulement"] is True
    assert t1["est_heure_repos"] is False

    # Create utilisable=False avec est_heure_repos=True
    c2 = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": "CP",
            "nom": "Congés payés",
            "couleur": "#10B981",
            "utilisable_dans_roulement": False,
            "est_heure_repos": True,
        },
    )
    assert c2.status_code == 201
    t2 = c2.json()
    assert t2["est_heure_repos"] is True

    # Doublon code -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": "JT",
            "nom": "Doublon",
            "couleur": "#000000",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # List triée par code
    lst = await api_client.get(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
    )
    assert lst.status_code == 200
    assert [item["code"] for item in lst.json()["items"]] == ["CP", "JT"]

    # Filtre utilisable_dans_roulement=true
    filtered = await api_client.get(
        "/api/v1/admin/types-horaire?utilisable_dans_roulement=true",
        headers=admin_auth_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == t1["id"]

    # Recherche sur nom
    searched = await api_client.get(
        "/api/v1/admin/types-horaire?search=cong",
        headers=admin_auth_headers,
    )
    assert searched.status_code == 200
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["id"] == t2["id"]

    # Update + rejet null explicite
    upd = await api_client.put(
        f"/api/v1/admin/types-horaire/{t1['id']}",
        headers=admin_auth_headers,
        json={
            "nom": "Jour travaillé modifié",
            "couleur": "#2563eb",
            "est_heure_repos": True,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["nom"] == "Jour travaillé modifié"
    assert upd.json()["couleur"] == "#2563EB"
    assert upd.json()["est_heure_repos"] is True

    null_upd = await api_client.put(
        f"/api/v1/admin/types-horaire/{t1['id']}",
        headers=admin_auth_headers,
        json={"couleur": None},
    )
    assert null_upd.status_code == 422

    null_repos = await api_client.put(
        f"/api/v1/admin/types-horaire/{t1['id']}",
        headers=admin_auth_headers,
        json={"est_heure_repos": None},
    )
    assert null_repos.status_code == 422

    # Delete t2
    del_resp = await api_client.delete(
        f"/api/v1/admin/types-horaire/{t2['id']}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204


async def test_plans_journalier_crud_night_shift_and_constraints(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "DON", "nom": "Doniambo"},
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
    t_abs = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "CP",
                "nom": "Congés payés",
                "couleur": "#10B981",
                "utilisable_dans_roulement": False,
            },
        )
    ).json()

    # service_id inexistant -> 404
    bad_service = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Plan X",
            "type_horaire_id": t_jour["id"],
            "service_id": 99999,
        },
    )
    assert bad_service.status_code == 404
    assert bad_service.json()["code"] == "NOT_FOUND"

    # type_horaire_id inexistant -> 404
    bad_type = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Plan Y",
            "type_horaire_id": 99999,
            "service_id": service["id"],
        },
    )
    assert bad_type.status_code == 404
    assert bad_type.json()["code"] == "NOT_FOUND"

    # heure_debut == heure_fin -> 422
    equal_hours = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Plan Egal",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
            "heure_debut": "07:00:00",
            "heure_fin": "07:00:00",
        },
    )
    assert equal_hours.status_code == 422

    # Création avec valeurs par défaut 07:00:00 / 19:00:00
    c_default = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Jour standard",
            "description": "Quart de jour",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
        },
    )
    assert c_default.status_code == 201
    p_jour = c_default.json()
    assert p_jour["heure_debut"] == "07:00:00"
    assert p_jour["heure_fin"] == "19:00:00"
    assert p_jour["pause_debut"] is None
    assert p_jour["pause_fin"] is None
    assert p_jour["duree_pause_minutes"] == 0
    assert p_jour["duree_travail_minutes"] == 720
    assert p_jour["service_code"] == "DON"
    assert p_jour["service_nom"] == "Doniambo"
    assert p_jour["type_horaire_code"] == "JTC"
    assert p_jour["type_horaire_utilisable_dans_roulement"] is True

    # Quart de nuit 19:00 -> 07:00 accepté (201)
    c_night = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Nuit conduite",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
            "heure_debut": "19:00:00",
            "heure_fin": "07:00:00",
        },
    )
    assert c_night.status_code == 201
    p_nuit = c_night.json()
    assert p_nuit["heure_debut"] == "19:00:00"
    assert p_nuit["heure_fin"] == "07:00:00"

    # Plan avec type non utilisable dans roulement -> 422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE
    c_abs = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Plan CP",
            "type_horaire_id": t_abs["id"],
            "service_id": service["id"],
        },
    )
    assert c_abs.status_code == 422
    assert c_abs.json()["code"] == "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE"
    assert c_abs.json()["field"] == "type_horaire_id"

    # PUT vers type non utilisable dans roulement -> 422 SHIFT_TYPE_NOT_ROTATION_ELIGIBLE
    upd_abs = await api_client.put(
        f"/api/v1/admin/plans-journalier/{p_jour['id']}",
        headers=admin_auth_headers,
        json={"type_horaire_id": t_abs["id"]},
    )
    assert upd_abs.status_code == 422
    assert upd_abs.json()["code"] == "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE"
    assert upd_abs.json()["field"] == "type_horaire_id"

    # Doublon (service_id, nom) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Jour standard",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # Filtre utilisable_dans_roulement=true
    filtered = await api_client.get(
        "/api/v1/admin/plans-journalier?utilisable_dans_roulement=true",
        headers=admin_auth_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 2
    assert [item["nom"] for item in filtered.json()["items"]] == [
        "Jour standard",
        "Nuit conduite",
    ]

    # PUT rendant heure_debut == heure_fin après fusion -> 422
    bad_upd = await api_client.put(
        f"/api/v1/admin/plans-journalier/{p_jour['id']}",
        headers=admin_auth_headers,
        json={"heure_fin": "07:00:00"},
    )
    assert bad_upd.status_code == 422

    # Suppression d'un type horaire utilisé par un plan journalier -> 409 CONFLICT_IN_USE
    del_in_use = await api_client.delete(
        f"/api/v1/admin/types-horaire/{t_jour['id']}",
        headers=admin_auth_headers,
    )
    assert del_in_use.status_code == 409
    assert del_in_use.json()["code"] == "CONFLICT_IN_USE"

    # Delete plan
    del_plan = await api_client.delete(
        f"/api/v1/admin/plans-journalier/{p_nuit['id']}",
        headers=admin_auth_headers,
    )
    assert del_plan.status_code == 204


async def test_seed_default_shift_types_idempotent(
    db_session: AsyncSession,
) -> None:
    created_first = await seed_default_shift_types(db_session)
    assert created_first == 28

    created_second = await seed_default_shift_types(db_session)
    assert created_second == 0

    total = int((await db_session.execute(select(func.count(ShiftType.id)))).scalar_one())
    assert total == 28

    all_types = {
        st.code: st
        for st in (await db_session.execute(select(ShiftType))).scalars().all()
    }
    for repos_code in (
        "CP",
        "CP_PREV",
        "RC",
        "JF",
        "CS",
        "MALADIE",
        "ABS_INJ",
        "GREVE",
        "VACANT",
        "REPOS",
        "FERIE",
        "NUIT_SUP",
    ):
        assert all_types[repos_code].est_heure_repos is True
        assert all_types[repos_code].categorie == "repos"
    for ast_code in ("AS_SITE", "AS_DOM"):
        assert all_types[ast_code].categorie == "astreinte"
        assert all_types[ast_code].est_heure_repos is False
    for work_code in ("JT", "JTC", "JTT", "NUIT", "J43", "HS"):
        assert all_types[work_code].est_heure_repos is False
        assert all_types[work_code].categorie == "travail"

    vacant1 = await seed_vacant_agent(db_session)
    vacant2 = await seed_vacant_agent(db_session)
    assert vacant1.id == vacant2.id
    assert vacant1.is_vacant_placeholder is True
    assert vacant1.matricule == "POSTE_VACANT"


async def test_types_and_plans_rbac_non_admin_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _user_headers(db_session, "U_RBAC_24")

    for path in ("/api/v1/admin/types-horaire", "/api/v1/admin/plans-journalier"):
        resp = await api_client.get(path, headers=headers)
        assert resp.status_code == 403
        assert resp.json()["code"] == "ADMIN_REQUIRED"


async def test_plans_journalier_pause_and_durations(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    """Vérifie le calcul des durées travail/pause (jour, nuit, effacement) et les rejets 422."""
    service = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "PAU", "nom": "Service Pause"},
        )
    ).json()
    t_jour = (
        await api_client.post(
            "/api/v1/admin/types-horaire",
            headers=admin_auth_headers,
            json={
                "code": "JTP",
                "nom": "Jour avec pause",
                "couleur": "#2563EB",
                "utilisable_dans_roulement": True,
            },
        )
    ).json()

    # 1. Pause jour 07:00–19:00, pause 12:00–13:00 -> work=660, pause=60
    r_jour = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Jour pause 1h",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
            "heure_debut": "07:00:00",
            "heure_fin": "19:00:00",
            "pause_debut": "12:00:00",
            "pause_fin": "13:00:00",
        },
    )
    assert r_jour.status_code == 201
    p_jour = r_jour.json()
    assert p_jour["pause_debut"] == "12:00:00"
    assert p_jour["pause_fin"] == "13:00:00"
    assert p_jour["duree_pause_minutes"] == 60
    assert p_jour["duree_travail_minutes"] == 660

    # 2. Pause nuit 19:00–07:00 passant minuit (23:30–00:30) -> work=660, pause=60
    r_nuit_mid = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Nuit pause minuit",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
            "heure_debut": "19:00:00",
            "heure_fin": "07:00:00",
            "pause_debut": "23:30:00",
            "pause_fin": "00:30:00",
        },
    )
    assert r_nuit_mid.status_code == 201
    assert r_nuit_mid.json()["duree_pause_minutes"] == 60
    assert r_nuit_mid.json()["duree_travail_minutes"] == 660

    # 3. Pause nuit après minuit (01:00–01:30) -> work=690, pause=30
    r_nuit_after = await api_client.post(
        "/api/v1/admin/plans-journalier",
        headers=admin_auth_headers,
        json={
            "nom": "Nuit pause 01h",
            "type_horaire_id": t_jour["id"],
            "service_id": service["id"],
            "heure_debut": "19:00:00",
            "heure_fin": "07:00:00",
            "pause_debut": "01:00:00",
            "pause_fin": "01:30:00",
        },
    )
    assert r_nuit_after.status_code == 201
    assert r_nuit_after.json()["duree_pause_minutes"] == 30
    assert r_nuit_after.json()["duree_travail_minutes"] == 690

    # 4. Effacement de la pause via PUT (None / None) -> work=720, pause=0
    r_clear = await api_client.put(
        f"/api/v1/admin/plans-journalier/{p_jour['id']}",
        headers=admin_auth_headers,
        json={"pause_debut": None, "pause_fin": None},
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["pause_debut"] is None
    assert r_clear.json()["pause_fin"] is None
    assert r_clear.json()["duree_pause_minutes"] == 0
    assert r_clear.json()["duree_travail_minutes"] == 720

    # 5. Rejets 422 : une seule borne, pause égale, hors quart, 100% du quart
    invalid_pauses = [
        {"pause_debut": "12:00:00", "pause_fin": None},
        {"pause_debut": None, "pause_fin": "13:00:00"},
        {"pause_debut": "12:00:00", "pause_fin": "12:00:00"},
        {"pause_debut": "06:00:00", "pause_fin": "07:30:00"},
        {"pause_debut": "20:00:00", "pause_fin": "21:00:00"},
        {"pause_debut": "07:00:00", "pause_fin": "19:00:00"},
    ]
    for idx, pause_payload in enumerate(invalid_pauses):
        bad = await api_client.post(
            "/api/v1/admin/plans-journalier",
            headers=admin_auth_headers,
            json={
                "nom": f"Plan invalide {idx}",
                "type_horaire_id": t_jour["id"],
                "service_id": service["id"],
                "heure_debut": "07:00:00",
                "heure_fin": "19:00:00",
                **pause_payload,
            },
        )
        assert bad.status_code == 422

    # PUT avec une seule borne -> 422
    bad_put = await api_client.put(
        f"/api/v1/admin/plans-journalier/{p_jour['id']}",
        headers=admin_auth_headers,
        json={"pause_debut": "12:00:00"},
    )
    assert bad_put.status_code == 422


async def test_shift_type_categorie_crud_filter_and_retrocompat(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    """Vérifie la catégorie travail/repos/astreinte, le filtre GET et la rétrocompatibilité est_heure_repos."""
    # 1. Création avec categorie='astreinte' -> est_heure_repos forcé à False
    r_ast = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": "AS_CAT",
            "nom": "Astreinte site",
            "couleur": "#F59E0B",
            "utilisable_dans_roulement": True,
            "categorie": "astreinte",
            "est_heure_repos": True,
        },
    )
    assert r_ast.status_code == 201
    ast_body = r_ast.json()
    assert ast_body["categorie"] == "astreinte"
    assert ast_body["est_heure_repos"] is False

    # 2. Rétrocompatibilité sans categorie : est_heure_repos=True -> categorie='repos'
    r_rep = await api_client.post(
        "/api/v1/admin/types-horaire",
        headers=admin_auth_headers,
        json={
            "code": "CP_CAT",
            "nom": "Congés",
            "couleur": "#10B981",
            "est_heure_repos": True,
        },
    )
    assert r_rep.status_code == 201
    assert r_rep.json()["categorie"] == "repos"
    assert r_rep.json()["est_heure_repos"] is True

    # 3. Filtre GET ?categorie=astreinte
    r_list = await api_client.get(
        "/api/v1/admin/types-horaire?categorie=astreinte",
        headers=admin_auth_headers,
    )
    assert r_list.status_code == 200
    assert [it["code"] for it in r_list.json()["items"]] == ["AS_CAT"]

    # 4. PUT catégorie astreinte -> repos synchronise est_heure_repos=True
    r_upd = await api_client.put(
        f"/api/v1/admin/types-horaire/{ast_body['id']}",
        headers=admin_auth_headers,
        json={"categorie": "repos", "est_heure_repos": False},
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["categorie"] == "repos"
    assert r_upd.json()["est_heure_repos"] is True
