"""Tests DB (contraintes GiST) et API CRUD pour les référentiels Transport (Bloc 6.1)."""
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentArret,
    ArretNavette,
    Service,
    Trajet,
    TransportConfig,
    User,
    UserRole,
)


async def _role_headers(
    db_session: AsyncSession, matricule: str, role: UserRole
) -> dict[str, str]:
    user = User(matricule=matricule, nom="Test", prenom=role.value, role=role)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _setup_services_and_users(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> dict[str, int]:
    s1 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "DON", "nom": "Doniambo"},
        )
    ).json()
    s2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "PRN", "nom": "Prony"},
        )
    ).json()
    u1 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR_AG_1",
                "nom": "Dupont",
                "prenom": "Jean",
                "service_id": s1["id"],
            },
        )
    ).json()
    u2 = (
        await api_client.post(
            "/api/v1/admin/agents",
            headers=admin_auth_headers,
            json={
                "matricule": "TR_AG_2",
                "nom": "Martin",
                "prenom": "Claire",
                "service_id": s1["id"],
            },
        )
    ).json()
    return {
        "s1": s1["id"],
        "s2": s2["id"],
        "u1": u1["id"],
        "u2": u2["id"],
    }


async def test_arrets_navette_crud_filters_pagination_and_uniqueness(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)

    # Création
    c1 = await api_client.post(
        "/api/v1/admin/arrets-navette",
        headers=admin_auth_headers,
        json={
            "nom": " Moselle ",
            "adresse": "  Place des Cocotiers  ",
            "service_id": ctx["s1"],
            "actif": True,
        },
    )
    assert c1.status_code == 201
    a1 = c1.json()
    assert a1["nom"] == "Moselle"
    assert a1["adresse"] == "Place des Cocotiers"
    assert a1["service_nom"] == "Doniambo"
    assert a1["service_code"] == "DON"
    assert a1["actif"] is True

    # Doublon (service_id, nom) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/arrets-navette",
        headers=admin_auth_headers,
        json={"nom": "Moselle", "service_id": ctx["s1"]},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # Même nom sur un autre service -> 201
    c_other = await api_client.post(
        "/api/v1/admin/arrets-navette",
        headers=admin_auth_headers,
        json={"nom": "Moselle", "service_id": ctx["s2"], "actif": False},
    )
    assert c_other.status_code == 201
    a_other = c_other.json()

    # Arrêt supplémentaire sur s1 pour tester pagination/search
    c2 = await api_client.post(
        "/api/v1/admin/arrets-navette",
        headers=admin_auth_headers,
        json={
            "nom": "Anse Vata",
            "adresse": "Promenade Roger Laroque",
            "service_id": ctx["s1"],
            "actif": False,
        },
    )
    assert c2.status_code == 201
    a2 = c2.json()

    # GET /{id}
    get_resp = await api_client.get(
        f"/api/v1/admin/arrets-navette/{a1['id']}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["nom"] == "Moselle"

    # Filtres service_id, actif, search + pagination
    page_resp = await api_client.get(
        f"/api/v1/admin/arrets-navette?service_id={ctx['s1']}&page=1&page_size=1",
        headers=admin_auth_headers,
    )
    assert page_resp.status_code == 200
    page_body = page_resp.json()
    assert page_body["total"] == 2
    assert page_body["pages"] == 2
    assert page_body["items"][0]["id"] == a2["id"]  # Anse Vata avant Moselle

    actif_resp = await api_client.get(
        "/api/v1/admin/arrets-navette?actif=false",
        headers=admin_auth_headers,
    )
    assert actif_resp.status_code == 200
    assert actif_resp.json()["total"] == 2

    search_resp = await api_client.get(
        "/api/v1/admin/arrets-navette?search=cocotiers",
        headers=admin_auth_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["id"] == a1["id"]

    # PUT
    upd = await api_client.put(
        f"/api/v1/admin/arrets-navette/{a2['id']}",
        headers=admin_auth_headers,
        json={"nom": "Baie des Citrons", "adresse": "  ", "actif": True},
    )
    assert upd.status_code == 200
    assert upd.json()["nom"] == "Baie des Citrons"
    assert upd.json()["adresse"] is None
    assert upd.json()["actif"] is True

    # PUT doublon -> 409 CONFLICT_DUPLICATE
    upd_dup = await api_client.put(
        f"/api/v1/admin/arrets-navette/{a2['id']}",
        headers=admin_auth_headers,
        json={"nom": "Moselle"},
    )
    assert upd_dup.status_code == 409
    assert upd_dup.json()["code"] == "CONFLICT_DUPLICATE"

    # DELETE
    del_resp = await api_client.delete(
        f"/api/v1/admin/arrets-navette/{a_other['id']}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204
    missing = await api_client.get(
        f"/api/v1/admin/arrets-navette/{a_other['id']}",
        headers=admin_auth_headers,
    )
    assert missing.status_code == 404


async def test_trajets_crud_validation_order_and_service_mismatch(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)

    a1 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt 1", "service_id": ctx["s1"]},
        )
    ).json()
    a2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt 2", "service_id": ctx["s1"], "actif": False},
        )
    ).json()
    a3 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt 3", "service_id": ctx["s1"]},
        )
    ).json()
    a_s2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt Prony", "service_id": ctx["s2"]},
        )
    ).json()

    # Doublon dans arrets_ordonnes -> 422
    dup_arret = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit A",
            "direction": "vers_centrale",
            "arrets_ordonnes": [a1["id"], a1["id"]],
            "service_id": ctx["s1"],
        },
    )
    assert dup_arret.status_code == 422

    # ID <= 0 -> 422
    bad_id = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit A",
            "direction": "vers_centrale",
            "arrets_ordonnes": [0],
            "service_id": ctx["s1"],
        },
    )
    assert bad_id.status_code == 422

    # Arrêt inexistant -> 404
    missing_arret = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit A",
            "direction": "vers_centrale",
            "arrets_ordonnes": [99999],
            "service_id": ctx["s1"],
        },
    )
    assert missing_arret.status_code == 404

    # Arrêt d'un autre service -> 422 ARRET_SERVICE_MISMATCH
    mismatch = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit A",
            "direction": "vers_centrale",
            "arrets_ordonnes": [a1["id"], a_s2["id"]],
            "service_id": ctx["s1"],
        },
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "ARRET_SERVICE_MISMATCH"

    # Création valide avec ordre inversé [a3, a1, a2]
    create_resp = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit Matin",
            "direction": "vers_centrale",
            "arrets_ordonnes": [a3["id"], a1["id"], a2["id"]],
            "heure_depart": "05:45:00",
            "service_id": ctx["s1"],
            "actif": True,
        },
    )
    assert create_resp.status_code == 201
    t1 = create_resp.json()
    assert t1["service_nom"] == "Doniambo"
    assert t1["heure_depart"] == "05:45:00"
    assert t1["arrets_ordonnes"] == [a3["id"], a1["id"], a2["id"]]
    assert [d["id"] for d in t1["arrets_details"]] == [a3["id"], a1["id"], a2["id"]]
    assert t1["arrets_details"][2]["actif"] is False

    # Unicité (service_id, nom) -> 409 CONFLICT_DUPLICATE
    dup_trajet = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit Matin",
            "direction": "vers_domicile",
            "arrets_ordonnes": [],
            "service_id": ctx["s1"],
        },
    )
    assert dup_trajet.status_code == 409
    assert dup_trajet.json()["code"] == "CONFLICT_DUPLICATE"

    # Même nom sur autre service -> 201
    t2_resp = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit Matin",
            "direction": "vers_domicile",
            "arrets_ordonnes": [a_s2["id"]],
            "service_id": ctx["s2"],
            "actif": False,
        },
    )
    assert t2_resp.status_code == 201
    t2 = t2_resp.json()

    # Filtres direction, actif, service_id, search + pagination
    dir_resp = await api_client.get(
        "/api/v1/admin/trajets?direction=vers_centrale&actif=true&search=matin",
        headers=admin_auth_headers,
    )
    assert dir_resp.status_code == 200
    assert dir_resp.json()["total"] == 1
    assert dir_resp.json()["items"][0]["id"] == t1["id"]

    # GET /{id}
    get_t1 = await api_client.get(
        f"/api/v1/admin/trajets/{t1['id']}",
        headers=admin_auth_headers,
    )
    assert get_t1.status_code == 200
    assert [d["nom"] for d in get_t1.json()["arrets_details"]] == [
        "Arrêt 3",
        "Arrêt 1",
        "Arrêt 2",
    ]

    # PUT changement de service_id sans changer arrets_ordonnes -> revalidation 422 ARRET_SERVICE_MISMATCH
    put_mismatch = await api_client.put(
        f"/api/v1/admin/trajets/{t1['id']}",
        headers=admin_auth_headers,
        json={"service_id": ctx["s2"]},
    )
    assert put_mismatch.status_code == 422
    assert put_mismatch.json()["code"] == "ARRET_SERVICE_MISMATCH"

    # PUT changement service_id + arrets_ordonnes compatibles -> 200
    put_ok = await api_client.put(
        f"/api/v1/admin/trajets/{t1['id']}",
        headers=admin_auth_headers,
        json={
            "nom": "Circuit Soir",
            "service_id": ctx["s2"],
            "arrets_ordonnes": [a_s2["id"]],
            "heure_depart": None,
        },
    )
    assert put_ok.status_code == 200
    assert put_ok.json()["nom"] == "Circuit Soir"
    assert put_ok.json()["heure_depart"] is None
    assert [d["id"] for d in put_ok.json()["arrets_details"]] == [a_s2["id"]]

    # DELETE
    del_t2 = await api_client.delete(
        f"/api/v1/admin/trajets/{t2['id']}",
        headers=admin_auth_headers,
    )
    assert del_t2.status_code == 204


async def test_db_gist_exclusion_constraint_affectation_agent_arret(
    db_session: AsyncSession,
) -> None:
    """Teste directement la contrainte PostgreSQL EXCLUDE USING gist (23P01) sur affectations_agent_arret."""
    service = Service(code="GIST", nom="Service GiST")
    db_session.add(service)
    await db_session.flush()

    a1 = ArretNavette(nom="Arrêt A", service_id=service.id)
    a2 = ArretNavette(nom="Arrêt B", service_id=service.id)
    user = User(matricule="GIST_U1", nom="Nom", prenom="Prenom")
    db_session.add_all([a1, a2, user])
    await db_session.flush()

    a1_id, a2_id, u_id = a1.id, a2.id, user.id
    await db_session.commit()

    db_session.add(
        AffectationAgentArret(
            user_id=u_id,
            arret_navette_id=a1_id,
            date_debut=date(2026, 3, 1),
            date_fin=date(2026, 3, 31),
        )
    )
    await db_session.commit()

    # Chevauchement sur le même jour de borne ('[]') -> IntegrityError pgcode 23P01
    db_session.add(
        AffectationAgentArret(
            user_id=u_id,
            arret_navette_id=a2_id,
            date_debut=date(2026, 3, 31),
            date_fin=date(2026, 4, 15),
        )
    )
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.commit()
    pgcode = getattr(exc_info.value.orig, "pgcode", None) or getattr(
        exc_info.value.orig, "sqlstate", None
    )
    assert pgcode == "23P01"
    await db_session.rollback()

    # Période contiguë (J+1) -> acceptée
    db_session.add(
        AffectationAgentArret(
            user_id=u_id,
            arret_navette_id=a2_id,
            date_debut=date(2026, 4, 1),
            date_fin=None,
        )
    )
    await db_session.commit()


async def test_affectations_agent_arret_crud_overlap_vacant_and_filters(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)
    vacant = await seed_vacant_agent(db_session)

    a1 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt Nord", "service_id": ctx["s1"]},
        )
    ).json()
    a2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt Sud", "service_id": ctx["s2"]},
        )
    ).json()

    today = date.today()
    past_start = today - timedelta(days=20)
    past_end = today - timedelta(days=10)
    active_start = today - timedelta(days=5)
    active_end = today + timedelta(days=5)
    future_start = active_end + timedelta(days=1)

    # Rejet POSTE_VACANT -> 422 VACANT_AGENT_NOT_ALLOWED
    vac_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": vacant.id,
            "arret_navette_id": a1["id"],
            "date_debut": today.isoformat(),
        },
    )
    assert vac_resp.status_code == 422
    assert vac_resp.json()["code"] == "VACANT_AGENT_NOT_ALLOWED"

    # Rejet date_fin < date_debut -> 422
    bad_dates = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "arret_navette_id": a1["id"],
            "date_debut": today.isoformat(),
            "date_fin": past_end.isoformat(),
        },
    )
    assert bad_dates.status_code == 422

    # Création affectation active
    c_active = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "arret_navette_id": a1["id"],
            "date_debut": active_start.isoformat(),
            "date_fin": active_end.isoformat(),
        },
    )
    assert c_active.status_code == 201
    aff_active = c_active.json()
    assert aff_active["status"] == "active"
    assert aff_active["active"] is True
    assert aff_active["user_matricule"] == "TR_AG_1"
    assert aff_active["service_id"] == ctx["s1"]
    assert aff_active["service_nom"] == "Doniambo"
    assert aff_active["arret_navette_nom"] == "Arrêt Nord"

    # Chevauchement -> 409 CONFLICT_OVERLAP
    overlap_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "arret_navette_id": a2["id"],
            "date_debut": active_end.isoformat(),
            "date_fin": (active_end + timedelta(days=3)).isoformat(),
        },
    )
    assert overlap_resp.status_code == 409
    assert overlap_resp.json()["code"] == "CONFLICT_OVERLAP"

    # Période contiguë future -> 201 (upcoming)
    c_upcoming = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "arret_navette_id": a2["id"],
            "date_debut": future_start.isoformat(),
            "date_fin": None,
        },
    )
    assert c_upcoming.status_code == 201
    aff_upcoming = c_upcoming.json()
    assert aff_upcoming["status"] == "upcoming"
    assert aff_upcoming["active"] is False

    # Période passée sur u2 -> 201 (past)
    c_past = await api_client.post(
        "/api/v1/admin/affectations/agent-arret",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u2"],
            "arret_navette_id": a1["id"],
            "date_debut": past_start.isoformat(),
            "date_fin": past_end.isoformat(),
        },
    )
    assert c_past.status_code == 201
    assert c_past.json()["status"] == "past"
    assert c_past.json()["active"] is False

    # Filtres status, service_id, user_id, arret_navette_id, search
    r_active = await api_client.get(
        "/api/v1/admin/affectations/agent-arret?status=active",
        headers=admin_auth_headers,
    )
    assert r_active.status_code == 200
    assert r_active.json()["total"] == 1
    assert r_active.json()["items"][0]["id"] == aff_active["id"]

    r_s2 = await api_client.get(
        f"/api/v1/admin/affectations/agent-arret?service_id={ctx['s2']}&user_id={ctx['u1']}&arret_navette_id={a2['id']}",
        headers=admin_auth_headers,
    )
    assert r_s2.status_code == 200
    assert r_s2.json()["total"] == 1
    assert r_s2.json()["items"][0]["id"] == aff_upcoming["id"]

    r_search = await api_client.get(
        "/api/v1/admin/affectations/agent-arret?search=claire",
        headers=admin_auth_headers,
    )
    assert r_search.status_code == 200
    assert r_search.json()["total"] == 1

    # PUT avec chevauchement -> 409 CONFLICT_OVERLAP
    put_overlap = await api_client.put(
        f"/api/v1/admin/affectations/agent-arret/{aff_active['id']}",
        headers=admin_auth_headers,
        json={"date_fin": future_start.isoformat()},
    )
    assert put_overlap.status_code == 409
    assert put_overlap.json()["code"] == "CONFLICT_OVERLAP"

    # PUT avec date_fin < date_debut existante -> 422 VALIDATION_ERROR
    put_bad_date = await api_client.put(
        f"/api/v1/admin/affectations/agent-arret/{aff_active['id']}",
        headers=admin_auth_headers,
        json={"date_fin": past_end.isoformat()},
    )
    assert put_bad_date.status_code == 422
    assert put_bad_date.json()["code"] == "VALIDATION_ERROR"

    # PUT valide
    put_ok = await api_client.put(
        f"/api/v1/admin/affectations/agent-arret/{aff_active['id']}",
        headers=admin_auth_headers,
        json={"date_fin": (active_end - timedelta(days=1)).isoformat()},
    )
    assert put_ok.status_code == 200

    # DELETE
    del_resp = await api_client.delete(
        f"/api/v1/admin/affectations/agent-arret/{aff_upcoming['id']}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204


async def test_conflict_in_use_guards_for_arret_service_and_agent(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)

    a1 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt A1", "service_id": ctx["s1"]},
        )
    ).json()
    a2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "Arrêt A2", "service_id": ctx["s1"]},
        )
    ).json()
    t1 = (
        await api_client.post(
            "/api/v1/admin/trajets",
            headers=admin_auth_headers,
            json={
                "nom": "Trajet Guard",
                "direction": "vers_centrale",
                "arrets_ordonnes": [a1["id"]],
                "service_id": ctx["s1"],
            },
        )
    ).json()
    aff = (
        await api_client.post(
            "/api/v1/admin/affectations/agent-arret",
            headers=admin_auth_headers,
            json={
                "user_id": ctx["u1"],
                "arret_navette_id": a2["id"],
                "date_debut": date.today().isoformat(),
            },
        )
    ).json()
    await api_client.put(
        f"/api/v1/admin/transport/config/{ctx['s2']}",
        headers=admin_auth_headers,
        json={"email_transporteur": "bus@trans.nc", "actif": True},
    )

    # 1. Suppression arrêt utilisé par trajet -> 409 CONFLICT_IN_USE (can_close=False)
    del_a1 = await api_client.delete(
        f"/api/v1/admin/arrets-navette/{a1['id']}",
        headers=admin_auth_headers,
    )
    assert del_a1.status_code == 409
    assert del_a1.json()["code"] == "CONFLICT_IN_USE"
    assert del_a1.json()["context"]["can_close"] is False
    assert {g["type"] for g in del_a1.json()["context"]["links"]} == {"trajets"}

    # 2. Suppression arrêt utilisé par affectation -> 409 CONFLICT_IN_USE (can_close=False)
    del_a2 = await api_client.delete(
        f"/api/v1/admin/arrets-navette/{a2['id']}",
        headers=admin_auth_headers,
    )
    assert del_a2.status_code == 409
    assert del_a2.json()["code"] == "CONFLICT_IN_USE"
    assert del_a2.json()["context"]["can_close"] is False
    assert {g["type"] for g in del_a2.json()["context"]["links"]} == {
        "affectations_agent_arret"
    }

    # 3. Suppression service utilisé par transport_configs (s2) -> 409 CONFLICT_IN_USE
    del_s2 = await api_client.delete(
        f"/api/v1/admin/services/{ctx['s2']}",
        headers=admin_auth_headers,
    )
    assert del_s2.status_code == 409
    assert del_s2.json()["code"] == "CONFLICT_IN_USE"
    assert {g["type"] for g in del_s2.json()["context"]["links"]} == {
        "transport_configs"
    }

    # 4. Suppression service s1 utilisé par arrets_navette, trajets et users -> 409 CONFLICT_IN_USE
    del_s1 = await api_client.delete(
        f"/api/v1/admin/services/{ctx['s1']}",
        headers=admin_auth_headers,
    )
    assert del_s1.status_code == 409
    assert del_s1.json()["code"] == "CONFLICT_IN_USE"
    s1_link_types = {g["type"] for g in del_s1.json()["context"]["links"]}
    assert {"arrets_navette", "trajets", "users"}.issubset(s1_link_types)

    # 5. Suppression agent utilisé par affectation arrêt -> 409 CONFLICT_IN_USE
    del_u1 = await api_client.delete(
        f"/api/v1/admin/agents/{ctx['u1']}",
        headers=admin_auth_headers,
    )
    assert del_u1.status_code == 409
    assert del_u1.json()["code"] == "CONFLICT_IN_USE"
    assert {g["type"] for g in del_u1.json()["context"]["links"]} == {
        "affectations_agent_arret"
    }

    # detach-links agent puis suppression agent -> 204
    detach_u1 = await api_client.post(
        f"/api/v1/admin/agents/{ctx['u1']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_u1.status_code == 200
    assert detach_u1.json()["detached"]["affectations_agent_arret"] == 1
    assert (
        await api_client.delete(
            f"/api/v1/admin/agents/{ctx['u1']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # Cleanup trajet puis arrets
    assert (
        await api_client.delete(
            f"/api/v1/admin/trajets/{t1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/arrets-navette/{a1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/arrets-navette/{a2['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert aff["id"] > 0


async def test_transport_config_defaults_validation_and_idempotent_upsert(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)

    # GET avant toute persistance -> valeurs par défaut non persistées
    get_all = await api_client.get(
        "/api/v1/admin/transport/config",
        headers=admin_auth_headers,
    )
    assert get_all.status_code == 200
    configs = get_all.json()
    assert len(configs) == 2
    assert configs[0]["service_id"] == ctx["s1"]
    assert configs[0]["email_transporteur"] is None
    assert configs[0]["email_interne"] is None
    assert configs[0]["actif"] is True

    # Aucune ligne persistée en base par GET
    persisted_count = len(
        (await db_session.execute(select(TransportConfig))).scalars().all()
    )
    assert persisted_count == 0

    # Filtre ?service_id=
    get_one = await api_client.get(
        f"/api/v1/admin/transport/config?service_id={ctx['s2']}",
        headers=admin_auth_headers,
    )
    assert get_one.status_code == 200
    assert len(get_one.json()) == 1
    assert get_one.json()[0]["service_code"] == "PRN"

    # Emails invalides -> 422
    for bad_email in ("not-an-email", "a@b", "a@.com", "a@b.", "a b@c.com"):
        bad_resp = await api_client.put(
            f"/api/v1/admin/transport/config/{ctx['s1']}",
            headers=admin_auth_headers,
            json={"email_transporteur": bad_email, "actif": True},
        )
        assert bad_resp.status_code == 422, bad_email

    bad_internal = await api_client.put(
        f"/api/v1/admin/transport/config/{ctx['s1']}",
        headers=admin_auth_headers,
        json={"email_interne": "invalid", "actif": True},
    )
    assert bad_internal.status_code == 422

    # Service inexistant -> 404
    missing_svc = await api_client.put(
        "/api/v1/admin/transport/config/99999",
        headers=admin_auth_headers,
        json={"email_transporteur": "ok@bus.nc", "actif": True},
    )
    assert missing_svc.status_code == 404

    # Upsert création (chaîne vide -> None, strip)
    put1 = await api_client.put(
        f"/api/v1/admin/transport/config/{ctx['s1']}",
        headers=admin_auth_headers,
        json={
            "email_transporteur": " navette@transport.nc ",
            "email_interne": "   ",
            "actif": True,
        },
    )
    assert put1.status_code == 200
    assert put1.json()["email_transporteur"] == "navette@transport.nc"
    assert put1.json()["email_interne"] is None
    assert put1.json()["actif"] is True

    # Upsert mise à jour idempotente (1 seule ligne en base)
    put2 = await api_client.put(
        f"/api/v1/admin/transport/config/{ctx['s1']}",
        headers=admin_auth_headers,
        json={
            "email_transporteur": "contact@transport.nc",
            "email_interne": "transport@enercal.nc",
            "actif": False,
        },
    )
    assert put2.status_code == 200
    assert put2.json()["email_transporteur"] == "contact@transport.nc"
    assert put2.json()["email_interne"] == "transport@enercal.nc"
    assert put2.json()["actif"] is False

    rows = (await db_session.execute(select(TransportConfig))).scalars().all()
    assert len(rows) == 1


async def test_transport_rbac_401_and_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    endpoints = (
        ("GET", "/api/v1/admin/arrets-navette"),
        ("GET", "/api/v1/admin/trajets"),
        ("GET", "/api/v1/admin/affectations/agent-arret"),
        ("GET", "/api/v1/admin/transport/config"),
    )

    # 401 sans authentification
    for method, path in endpoints:
        resp = await api_client.request(method, path)
        assert resp.status_code == 401

    # 403 pour agent, manager, cadre
    for role in (UserRole.agent, UserRole.manager, UserRole.cadre):
        headers = await _role_headers(
            db_session, f"RBAC_TR_{role.value.upper()}", role
        )
        for method, path in endpoints:
            resp = await api_client.request(method, path, headers=headers)
            assert resp.status_code == 403
            assert resp.json()["code"] == "ADMIN_REQUIRED"


async def test_trajet_hierarchy_travel_times_and_horaires_schedules(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
    """Vérifie arrêts + temps de route, horaires multiples, surcharge manuelle, passage minuit et hiérarchie parent/fille."""
    ctx = await _setup_services_and_users(api_client, admin_auth_headers)

    # Arrêts sur S1 et S2
    a_p1 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "P1 Moselle", "service_id": ctx["s1"]},
        )
    ).json()
    a_p2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "P2 Gare", "service_id": ctx["s1"]},
        )
    ).json()
    a_f1 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "F1 Quartier Nord", "service_id": ctx["s1"]},
        )
    ).json()
    a_f2 = (
        await api_client.post(
            "/api/v1/admin/arrets-navette",
            headers=admin_auth_headers,
            json={"nom": "F2 Dumbéa", "service_id": ctx["s1"]},
        )
    ).json()

    # 1. Parent "vers_centrale" : P1 (0m) -> P2 (+15m) -> Service (+30m) => total 45m
    # Horaires : 00:15 (passage minuit -> départ 23:30), 07:00 (auto -> 06:15), 19:00 (manuel 18:00)
    r_parent = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Parent Aller",
            "direction": "vers_centrale",
            "service_id": ctx["s1"],
            "temps_vers_service_minutes": 30,
            "arrets": [
                {"arret_navette_id": a_p1["id"], "ordre": 1, "temps_precedent_minutes": 99},
                {"arret_navette_id": a_p2["id"], "ordre": 2, "temps_precedent_minutes": 15},
            ],
            "horaires": [
                {"heure_sur_site": "00:15:00"},
                {"heure_sur_site": "07:00:00"},
                {"heure_sur_site": "19:00:00", "heure_depart_theorique": "18:00:00"},
            ],
        },
    )
    assert r_parent.status_code == 201, r_parent.text
    parent = r_parent.json()
    assert parent["duree_totale_minutes"] == 45
    assert parent["arrets_details"][0]["temps_precedent_minutes"] == 0
    assert parent["arrets_details"][1]["temps_precedent_minutes"] == 15

    eff = {h["heure_sur_site"][:5]: h for h in parent["horaires_effectifs"]}
    assert eff["00:15"]["heure_depart_calculee"][:5] == "23:30"
    assert eff["00:15"]["heure_depart_effective"][:5] == "23:30"
    assert [p["heure_passage"][:5] for p in eff["00:15"]["passages_arrets"]] == ["23:30", "23:45"]
    assert eff["07:00"]["heure_depart_calculee"][:5] == "06:15"
    assert eff["07:00"]["is_manual_override"] is False
    assert [p["heure_passage"][:5] for p in eff["07:00"]["passages_arrets"]] == ["06:15", "06:30"]
    assert eff["19:00"]["heure_depart_calculee"][:5] == "18:15"
    assert eff["19:00"]["heure_depart_effective"][:5] == "18:00"
    assert eff["19:00"]["is_manual_override"] is True
    assert [p["heure_passage"][:5] for p in eff["19:00"]["passages_arrets"]] == ["18:00", "18:15"]

    # 2. Fille "vers_centrale" héritant des horaires du parent : F1 (0m) -> F2 (+10m) -> Relais (+20m) => total 30m
    r_child = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Fille Aller",
            "direction": "vers_centrale",
            "service_id": ctx["s1"],
            "parent_trajet_id": parent["id"],
            "temps_vers_service_minutes": 20,
            "arrets": [
                {"arret_navette_id": a_f1["id"], "ordre": 1, "temps_precedent_minutes": 0},
                {"arret_navette_id": a_f2["id"], "ordre": 2, "temps_precedent_minutes": 10},
            ],
            "horaires": [],
        },
    )
    assert r_child.status_code == 201, r_child.text
    child = r_child.json()
    assert child["parent_trajet_id"] == parent["id"]
    assert child["parent_trajet_nom"] == "Parent Aller"
    assert child["duree_totale_minutes"] == 30
    assert child["horaires"] == []
    c_eff = {h["heure_sur_site"][:5]: h for h in child["horaires_effectifs"]}
    assert c_eff["07:00"]["inherited_from_parent"] is True
    assert c_eff["07:00"]["heure_correspondance"][:5] == "06:15"
    assert c_eff["07:00"]["heure_depart_effective"][:5] == "05:45"
    assert [p["heure_passage"][:5] for p in c_eff["07:00"]["passages_arrets"]] == ["05:45", "05:55"]
    # Sur 19:00, le parent a une surcharge à 18:00 -> la fille s'y ancre (18:00 - 30m = 17:30)
    assert c_eff["19:00"]["heure_correspondance"][:5] == "18:00"
    assert c_eff["19:00"]["heure_depart_effective"][:5] == "17:30"

    # 3. Propagation dynamique : modifier temps_vers_service du parent (30 -> 20)
    r_upd_parent = await api_client.put(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
        json={
            "temps_vers_service_minutes": 20,
            "arrets": [
                {"arret_navette_id": a_p2["id"], "ordre": 1, "temps_precedent_minutes": 0},
                {"arret_navette_id": a_p1["id"], "ordre": 2, "temps_precedent_minutes": 10},
            ],
            "horaires": [
                {"heure_sur_site": "07:00:00"},
                {"heure_sur_site": "19:00:00"},
            ],
        },
    )
    assert r_upd_parent.status_code == 200, r_upd_parent.text
    assert r_upd_parent.json()["duree_totale_minutes"] == 30
    assert r_upd_parent.json()["arrets_ordonnes"] == [a_p2["id"], a_p1["id"]]

    r_child_reload = await api_client.get(
        f"/api/v1/admin/trajets/{child['id']}",
        headers=admin_auth_headers,
    )
    assert r_child_reload.status_code == 200
    c_eff2 = {h["heure_sur_site"][:5]: h for h in r_child_reload.json()["horaires_effectifs"]}
    assert set(c_eff2.keys()) == {"07:00", "19:00"}
    assert c_eff2["07:00"]["heure_correspondance"][:5] == "06:30"
    assert c_eff2["07:00"]["heure_depart_effective"][:5] == "06:00"

    # 4. Surcharge manuelle sur trajet fille
    r_child_override = await api_client.put(
        f"/api/v1/admin/trajets/{child['id']}",
        headers=admin_auth_headers,
        json={
            "horaires": [
                {"heure_sur_site": "07:00:00", "heure_depart_theorique": "05:50:00"},
            ],
        },
    )
    assert r_child_override.status_code == 200
    co_eff = r_child_override.json()["horaires_effectifs"]
    assert len(co_eff) == 1
    assert co_eff[0]["inherited_from_parent"] is False
    assert co_eff[0]["is_manual_override"] is True
    assert co_eff[0]["heure_depart_calculee"][:5] == "06:00"
    assert co_eff[0]["heure_depart_effective"][:5] == "05:50"

    # 5. Sens "vers_domicile" (parent + fille)
    r_ret_parent = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Parent Retour",
            "direction": "vers_domicile",
            "service_id": ctx["s1"],
            "temps_vers_service_minutes": 25,
            "arrets": [
                {"arret_navette_id": a_p1["id"], "ordre": 1, "temps_precedent_minutes": 0},
                {"arret_navette_id": a_p2["id"], "ordre": 2, "temps_precedent_minutes": 15},
            ],
            "horaires": [{"heure_sur_site": "19:00:00"}],
        },
    )
    assert r_ret_parent.status_code == 201
    rp = r_ret_parent.json()
    assert rp["horaires_effectifs"][0]["heure_depart_effective"][:5] == "19:00"
    assert [p["heure_passage"][:5] for p in rp["horaires_effectifs"][0]["passages_arrets"]] == [
        "19:25",
        "19:40",
    ]

    r_ret_child = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Fille Retour",
            "direction": "vers_domicile",
            "service_id": ctx["s1"],
            "parent_trajet_id": rp["id"],
            "temps_vers_service_minutes": 10,
            "arrets": [
                {"arret_navette_id": a_f1["id"], "ordre": 1, "temps_precedent_minutes": 0},
                {"arret_navette_id": a_f2["id"], "ordre": 2, "temps_precedent_minutes": 20},
            ],
        },
    )
    assert r_ret_child.status_code == 201
    rc = r_ret_child.json()["horaires_effectifs"][0]
    assert rc["inherited_from_parent"] is True
    assert rc["heure_correspondance"][:5] == "19:40"
    assert [p["heure_passage"][:5] for p in rc["passages_arrets"]] == ["19:50", "20:10"]

    # 6. Validations d'erreurs parent/fille & blocage suppression parent
    # Auto-parent -> 422 TRAJET_PARENT_CYCLE
    r_cycle = await api_client.put(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
        json={"parent_trajet_id": parent["id"]},
    )
    assert r_cycle.status_code == 422
    assert r_cycle.json()["code"] == "TRAJET_PARENT_CYCLE"

    # Profondeur > 1 (fille de fille) -> 422 TRAJET_PARENT_DEPTH_EXCEEDED
    r_depth = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Petite-fille",
            "direction": "vers_centrale",
            "service_id": ctx["s1"],
            "parent_trajet_id": child["id"],
        },
    )
    assert r_depth.status_code == 422
    assert r_depth.json()["code"] == "TRAJET_PARENT_DEPTH_EXCEEDED"

    # Parent qui a déjà des enfants ne peut devenir fille -> 422 TRAJET_PARENT_HAS_CHILDREN
    r_other_parent = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={"nom": "Autre Parent", "direction": "vers_centrale", "service_id": ctx["s1"]},
    )
    other_parent_id = r_other_parent.json()["id"]
    r_has_children = await api_client.put(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
        json={"parent_trajet_id": other_parent_id},
    )
    assert r_has_children.status_code == 422
    assert r_has_children.json()["code"] == "TRAJET_PARENT_HAS_CHILDREN"

    # Service différent -> 422 TRAJET_PARENT_SERVICE_MISMATCH
    r_svc_mismatch = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Fille Autre Service",
            "direction": "vers_centrale",
            "service_id": ctx["s2"],
            "parent_trajet_id": parent["id"],
        },
    )
    assert r_svc_mismatch.status_code == 422
    assert r_svc_mismatch.json()["code"] == "TRAJET_PARENT_SERVICE_MISMATCH"

    # Direction différente -> 422 TRAJET_PARENT_DIRECTION_MISMATCH
    r_dir_mismatch = await api_client.post(
        "/api/v1/admin/trajets",
        headers=admin_auth_headers,
        json={
            "nom": "Fille Autre Direction",
            "direction": "vers_domicile",
            "service_id": ctx["s1"],
            "parent_trajet_id": parent["id"],
        },
    )
    assert r_dir_mismatch.status_code == 422
    assert r_dir_mismatch.json()["code"] == "TRAJET_PARENT_DIRECTION_MISMATCH"

    # Modification service/direction d'un parent avec enfants -> 422 TRAJET_PARENT_MODIFICATION_BLOCKED
    r_block_dir = await api_client.put(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
        json={"direction": "vers_domicile"},
    )
    assert r_block_dir.status_code == 422
    assert r_block_dir.json()["code"] == "TRAJET_PARENT_MODIFICATION_BLOCKED"

    # DELETE parent bloqué en 409 CONFLICT_IN_USE (trajets_filles)
    r_del_parent_blocked = await api_client.delete(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
    )
    assert r_del_parent_blocked.status_code == 409
    assert r_del_parent_blocked.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "trajets_filles"
        for grp in r_del_parent_blocked.json()["context"]["links"]
    )

    # DELETE fille puis DELETE parent -> 204
    r_del_child = await api_client.delete(
        f"/api/v1/admin/trajets/{child['id']}",
        headers=admin_auth_headers,
    )
    assert r_del_child.status_code == 204
    r_del_parent_ok = await api_client.delete(
        f"/api/v1/admin/trajets/{parent['id']}",
        headers=admin_auth_headers,
    )
    assert r_del_parent_ok.status_code == 204
