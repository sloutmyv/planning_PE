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
