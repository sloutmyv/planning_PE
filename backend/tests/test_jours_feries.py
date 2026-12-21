"""Tests CRUD, association aux postes d'équipe et verrouillage suppression pour Jours fériés (Bloc 2.7)."""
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


async def test_jours_feries_crud_filters_and_include_global(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
) -> None:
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
            json={"code": "PRO", "nom": "Prony"},
        )
    ).json()

    # service_id inexistant -> 404
    bad_svc = await api_client.post(
        "/api/v1/admin/jours-feries",
        headers=admin_auth_headers,
        json={
            "nom": "Férié inconnu",
            "date": "2026-01-01",
            "type": "date_annuel",
            "service_id": 999999,
        },
    )
    assert bad_svc.status_code == 404

    jf_global = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Noël",
                "date": "2026-12-25",
                "type": "date_annuel",
                "service_id": None,
            },
        )
    ).json()
    assert jf_global["service_id"] is None
    assert jf_global["service_nom"] is None

    jf_s1 = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Fermeture Doniambo",
                "date": "2026-05-02",
                "type": "chome_specifique",
                "service_id": s1["id"],
            },
        )
    ).json()
    assert jf_s1["service_nom"] == "Doniambo"

    jf_s2 = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Fermeture Prony",
                "date": "2026-07-15",
                "type": "chome_specifique",
                "service_id": s2["id"],
            },
        )
    ).json()

    # service_id=s1 + include_global=true (défaut) -> jf_s1 + jf_global triés par date ASC
    with_global = await api_client.get(
        f"/api/v1/admin/jours-feries?service_id={s1['id']}",
        headers=admin_auth_headers,
    )
    assert with_global.status_code == 200
    assert [i["id"] for i in with_global.json()["items"]] == [
        jf_s1["id"],
        jf_global["id"],
    ]

    # include_global=false -> uniquement jf_s1
    without_global = await api_client.get(
        f"/api/v1/admin/jours-feries?service_id={s1['id']}&include_global=false",
        headers=admin_auth_headers,
    )
    assert without_global.status_code == 200
    assert [i["id"] for i in without_global.json()["items"]] == [jf_s1["id"]]

    # Filtre type + search
    by_type = await api_client.get(
        "/api/v1/admin/jours-feries?type=chome_specifique&search=prony",
        headers=admin_auth_headers,
    )
    assert by_type.status_code == 200
    assert [i["id"] for i in by_type.json()["items"]] == [jf_s2["id"]]

    # PUT update + rejet null sur champ requis
    null_upd = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_global['id']}",
        headers=admin_auth_headers,
        json={"nom": None},
    )
    assert null_upd.status_code == 422

    upd = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_global['id']}",
        headers=admin_auth_headers,
        json={"nom": "Jour de Noël"},
    )
    assert upd.status_code == 200
    assert upd.json()["nom"] == "Jour de Noël"


async def test_jours_feries_equipe_poste_links_and_deletion_guard(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    s1 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_JF1", "nom": "Service JF 1"},
        )
    ).json()
    s2 = (
        await api_client.post(
            "/api/v1/admin/services",
            headers=admin_auth_headers,
            json={"code": "S_JF2", "nom": "Service JF 2"},
        )
    ).json()
    d1 = (
        await api_client.post(
            "/api/v1/admin/departements",
            headers=admin_auth_headers,
            json={"code": "D1", "nom": "Dept 1", "service_id": s1["id"]},
        )
    ).json()
    t1 = (
        await api_client.post(
            "/api/v1/admin/equipes",
            headers=admin_auth_headers,
            json={"code": "E1", "nom": "Équipe 1", "departement_id": d1["id"]},
        )
    ).json()
    poste = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"code": "RON", "nom": "Rondier"},
        )
    ).json()
    await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"]},
    )

    jf_global = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={"nom": "1er Janvier", "date": "2026-01-01", "type": "date_annuel"},
        )
    ).json()
    jf_s1 = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Spécifique S1",
                "date": "2026-03-10",
                "type": "chome_specifique",
                "service_id": s1["id"],
            },
        )
    ).json()
    jf_s2 = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Spécifique S2",
                "date": "2026-04-10",
                "type": "chome_specifique",
                "service_id": s2["id"],
            },
        )
    ).json()

    # Service mismatch -> 422 JOUR_FERIE_SERVICE_MISMATCH
    mismatch = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
        headers=admin_auth_headers,
        json={"jour_ferie_id": jf_s2["id"]},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "JOUR_FERIE_SERVICE_MISMATCH"

    # Association valide (global + service s1), doublon -> 409
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
            headers=admin_auth_headers,
            json={"jour_ferie_id": jf_s1["id"]},
        )
    ).status_code == 201
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
            headers=admin_auth_headers,
            json={"jour_ferie_id": jf_global["id"]},
        )
    ).status_code == 201
    dup = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
        headers=admin_auth_headers,
        json={"jour_ferie_id": jf_global["id"]},
    )
    assert dup.status_code == 409

    # Présence triée par date ASC dans GET composition
    comp = (
        await api_client.get(
            f"/api/v1/admin/equipes/{t1['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    assert [jf["id"] for jf in comp["postes"][0]["jours_feries"]] == [
        jf_global["id"],
        jf_s1["id"],
    ]

    # Suppression jour férié lié bloquée -> 409 CONFLICT_IN_USE
    del_jf_blocked = await api_client.delete(
        f"/api/v1/admin/jours-feries/{jf_s1['id']}",
        headers=admin_auth_headers,
    )
    assert del_jf_blocked.status_code == 409
    assert del_jf_blocked.json()["code"] == "CONFLICT_IN_USE"

    # detach-links puis DELETE jour férié -> 204
    detach_jf = await api_client.post(
        f"/api/v1/admin/jours-feries/{jf_s1['id']}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_jf.status_code == 200
    assert detach_jf.json()["detached"] == {"equipe_poste_jours_feries": 1}
    assert (
        await api_client.delete(
            f"/api/v1/admin/jours-feries/{jf_s1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # Dissociation directe depuis équipe/poste -> 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries/{jf_global['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    # RBAC non-admin -> 403
    user_headers = await _user_headers(db_session, "U_RBAC_JF")
    assert (
        await api_client.get("/api/v1/admin/jours-feries", headers=user_headers)
    ).status_code == 403
