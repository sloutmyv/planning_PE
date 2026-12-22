"""Tests CRUD, validation par catégorie, association aux postes d'équipe, tri et seed NC pour Jours fériés (Bloc 2.7, 2.8 & 2.10)."""
from datetime import date
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import main
from app.core.security import create_access_token
from app.core.seed import (
    easter_sunday,
    nc_movable_jours_feries,
    seed_nc_jours_feries,
)
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.user import User, UserRole


async def _user_headers(db_session: AsyncSession, matricule: str) -> dict[str, str]:
    user = User(matricule=matricule, nom="Agent", prenom="Simple", role=UserRole.agent)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def test_jours_feries_crud_categories_validation_and_sorting(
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
            "jour": 1,
            "mois": 1,
            "type": "date_annuel",
            "service_id": 999999,
        },
    )
    assert bad_svc.status_code == 404

    # Validations métier par catégorie (422)
    for bad_payload in (
        {"nom": "31 février", "type": "date_annuel", "jour": 31, "mois": 2},
        {"nom": "30 février", "type": "date_annuel", "jour": 30, "mois": 2},
        {"nom": "31 avril", "type": "date_annuel", "jour": 31, "mois": 4},
        {
            "nom": "Annuel avec date",
            "type": "date_annuel",
            "jour": 14,
            "mois": 7,
            "date": "2026-07-14",
        },
        {"nom": "Annuel sans mois", "type": "date_annuel", "jour": 14},
        {
            "nom": "Spécifique avec jour/mois",
            "type": "chome_specifique",
            "date": "2026-04-06",
            "jour": 6,
            "mois": 4,
        },
        {"nom": "Spécifique sans date", "type": "chome_specifique"},
    ):
        bad_resp = await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json=bad_payload,
        )
        assert bad_resp.status_code == 422, bad_payload

    # 29/02 accepté pour date_annuel
    bissextile = await api_client.post(
        "/api/v1/admin/jours-feries",
        headers=admin_auth_headers,
        json={"nom": "29 février", "type": "date_annuel", "jour": 29, "mois": 2},
    )
    assert bissextile.status_code == 201
    assert bissextile.json()["jour"] == 29
    assert bissextile.json()["mois"] == 2
    assert bissextile.json()["date"] is None
    assert (
        await api_client.delete(
            f"/api/v1/admin/jours-feries/{bissextile.json()['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204

    jf_global = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Noël",
                "jour": 25,
                "mois": 12,
                "type": "date_annuel",
                "service_id": None,
            },
        )
    ).json()
    assert jf_global["jour"] == 25
    assert jf_global["mois"] == 12
    assert jf_global["date"] is None
    assert jf_global["service_id"] is None
    assert jf_global["service_nom"] is None

    jf_14_juillet = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Fête Nationale",
                "jour": 14,
                "mois": 7,
                "type": "date_annuel",
                "service_id": s1["id"],
            },
        )
    ).json()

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
    assert jf_s1["jour"] is None
    assert jf_s1["mois"] is None
    assert jf_s1["date"] == "2026-05-02"

    jf_s2 = (
        await api_client.post(
            "/api/v1/admin/jours-feries",
            headers=admin_auth_headers,
            json={
                "nom": "Fermeture Prony",
                "date": "2026-04-06",
                "type": "chome_specifique",
                "service_id": s2["id"],
            },
        )
    ).json()

    # service_id=s1 + include_global=true (défaut) -> date_annuel (mois, jour) puis chome_specifique (date)
    with_global = await api_client.get(
        f"/api/v1/admin/jours-feries?service_id={s1['id']}",
        headers=admin_auth_headers,
    )
    assert with_global.status_code == 200
    assert [i["id"] for i in with_global.json()["items"]] == [
        jf_14_juillet["id"],
        jf_global["id"],
        jf_s1["id"],
    ]

    # include_global=false -> uniquement les JF du service s1
    without_global = await api_client.get(
        f"/api/v1/admin/jours-feries?service_id={s1['id']}&include_global=false",
        headers=admin_auth_headers,
    )
    assert without_global.status_code == 200
    assert [i["id"] for i in without_global.json()["items"]] == [
        jf_14_juillet["id"],
        jf_s1["id"],
    ]

    # Filtre type + search
    by_type = await api_client.get(
        "/api/v1/admin/jours-feries?type=chome_specifique&search=prony",
        headers=admin_auth_headers,
    )
    assert by_type.status_code == 200
    assert [i["id"] for i in by_type.json()["items"]] == [jf_s2["id"]]

    # Suppression service s1 bloquée 409 CONFLICT_IN_USE (même avec date_annuel sans date)
    del_s1_blocked = await api_client.delete(
        f"/api/v1/admin/services/{s1['id']}",
        headers=admin_auth_headers,
    )
    assert del_s1_blocked.status_code == 409
    assert del_s1_blocked.json()["code"] == "CONFLICT_IN_USE"

    # PUT update + rejet null sur champ requis + rejet date annuelle invalide
    null_upd = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_global['id']}",
        headers=admin_auth_headers,
        json={"nom": None},
    )
    assert null_upd.status_code == 422

    bad_upd_cal = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_global['id']}",
        headers=admin_auth_headers,
        json={"jour": 31, "mois": 4},
    )
    assert bad_upd_cal.status_code == 422

    upd = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_global['id']}",
        headers=admin_auth_headers,
        json={"nom": "Jour de Noël"},
    )
    assert upd.status_code == 200
    assert upd.json()["nom"] == "Jour de Noël"

    # Bascule de catégorie en PUT : date_annuel -> chome_specifique (efface jour/mois)
    bad_switch = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_14_juillet['id']}",
        headers=admin_auth_headers,
        json={"type": "chome_specifique"},
    )
    assert bad_switch.status_code == 422

    switch_to_spec = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_14_juillet['id']}",
        headers=admin_auth_headers,
        json={"type": "chome_specifique", "date": "2026-07-14"},
    )
    assert switch_to_spec.status_code == 200
    sw1 = switch_to_spec.json()
    assert sw1["type"] == "chome_specifique"
    assert sw1["date"] == "2026-07-14"
    assert sw1["jour"] is None
    assert sw1["mois"] is None

    # Bascule inverse en PUT : chome_specifique -> date_annuel (efface date)
    switch_to_ann = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_14_juillet['id']}",
        headers=admin_auth_headers,
        json={"type": "date_annuel", "jour": 14, "mois": 7},
    )
    assert switch_to_ann.status_code == 200
    sw2 = switch_to_ann.json()
    assert sw2["type"] == "date_annuel"
    assert sw2["jour"] == 14
    assert sw2["mois"] == 7
    assert sw2["date"] is None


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
            json={"nom": "Équipe 1", "departement_id": d1["id"]},
        )
    ).json()
    poste = (
        await api_client.post(
            "/api/v1/admin/postes",
            headers=admin_auth_headers,
            json={"nom": "Rondier"},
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
            json={"nom": "Noël", "jour": 25, "mois": 12, "type": "date_annuel"},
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

    # Association valide (spécifique S1 d'abord, puis annuel global), doublon -> 409
    assert (
        await api_client.post(
            f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
            headers=admin_auth_headers,
            json={"jour_ferie_id": jf_s1["id"]},
        )
    ).status_code == 201
    attach_ann = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
        headers=admin_auth_headers,
        json={"jour_ferie_id": jf_global["id"]},
    )
    assert attach_ann.status_code == 201
    assert attach_ann.json()["jour"] == 25
    assert attach_ann.json()["mois"] == 12
    assert attach_ann.json()["date"] is None

    dup = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes/{poste['id']}/jours-feries",
        headers=admin_auth_headers,
        json={"jour_ferie_id": jf_global["id"]},
    )
    assert dup.status_code == 409

    # Présence triée par catégorie (date_annuel d'abord, même en décembre) dans GET composition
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
    assert comp["postes"][0]["jours_feries"][0]["jour"] == 25
    assert comp["postes"][0]["jours_feries"][0]["mois"] == 12
    assert comp["postes"][0]["jours_feries"][0]["date"] is None
    assert comp["postes"][0]["jours_feries"][1]["date"] == "2026-03-10"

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


def test_easter_sunday_and_nc_movable_jours_feries() -> None:
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)
    assert easter_sunday(2028) == date(2028, 4, 16)
    assert easter_sunday(2029) == date(2029, 4, 1)
    assert easter_sunday(2030) == date(2030, 4, 21)

    assert nc_movable_jours_feries(2026) == [
        ("Lundi de Pâques", date(2026, 4, 6)),
        ("Jeudi de l'Ascension", date(2026, 5, 14)),
        ("Lundi de Pentecôte", date(2026, 5, 25)),
    ]


async def test_seed_nc_jours_feries_idempotent(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ValueError):
        await seed_nc_jours_feries(db_session, start_year=2030, end_year=2026)

    first = await seed_nc_jours_feries(db_session)
    assert first == {
        "fixed_created": 9,
        "specific_created": 15,
        "total_created": 24,
    }

    rows = (
        await db_session.execute(
            select(JourFerie).where(JourFerie.service_id.is_(None))
        )
    ).scalars().all()
    assert len(rows) == 24

    fixed = [jf for jf in rows if jf.type == TypeJourFerie.date_annuel]
    specific = [jf for jf in rows if jf.type == TypeJourFerie.chome_specifique]
    assert len(fixed) == 9
    assert len(specific) == 15
    assert any(
        jf.jour == 24 and jf.mois == 9 and jf.nom == "Fête de la Citoyenneté"
        for jf in fixed
    )

    second = await seed_nc_jours_feries(db_session)
    assert second == {
        "fixed_created": 0,
        "specific_created": 0,
        "total_created": 0,
    }


def test_cli_seed_jours_feries_subcommand(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _fake_run(coro: object) -> dict[str, int]:
        if hasattr(coro, "close"):
            coro.close()
        return {"fixed_created": 9, "specific_created": 15, "total_created": 24}

    with patch("app.cli.asyncio.run", side_effect=_fake_run) as mock_run:
        rc = main(
            ["seed-jours-feries", "--start-year", "2026", "--end-year", "2030"]
        )
    assert rc == 0
    assert mock_run.called
    out = capsys.readouterr().out
    assert "Jours fériés NC créés : 9 fixe(s), 15 spécifique(s) (24 au total)." in out
