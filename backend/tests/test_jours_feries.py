"""Tests CRUD, validation par catégorie, association aux postes d'équipe, tri et seed NC pour Jours fériés (Bloc 2.7, 2.8 & 2.10)."""
from datetime import date, time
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
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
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

    attach_ep = (
        await api_client.post(
            f"/api/v1/admin/equipes/{t1['id']}/postes",
            headers=admin_auth_headers,
            json={"poste_id": poste["id"], "appliquer_jours_feries": True},
        )
    ).json()
    ep_id = attach_ep["id"]

    # Doublon du même poste dans la même équipe désormais autorisé
    attach_ep_dup = await api_client.post(
        f"/api/v1/admin/equipes/{t1['id']}/postes",
        headers=admin_auth_headers,
        json={"poste_id": poste["id"], "ordre": 20, "appliquer_jours_feries": False},
    )
    assert attach_ep_dup.status_code == 201
    ep_dup_id = attach_ep_dup.json()["id"]
    assert ep_dup_id != ep_id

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

    # Vérifier le flag appliquer_jours_feries par instance dans GET composition
    comp = (
        await api_client.get(
            f"/api/v1/admin/equipes/{t1['id']}/composition",
            headers=admin_auth_headers,
        )
    ).json()
    by_ep_id = {p["id"]: p for p in comp["postes"]}
    assert by_ep_id[ep_id]["appliquer_jours_feries"] is True
    assert by_ep_id[ep_dup_id]["appliquer_jours_feries"] is False

    # Bascule appliquer_jours_feries via /equipe-postes/{id}
    upd_flag = await api_client.put(
        f"/api/v1/admin/equipes/{t1['id']}/equipe-postes/{ep_dup_id}",
        headers=admin_auth_headers,
        json={"appliquer_jours_feries": True},
    )
    assert upd_flag.status_code == 200
    assert upd_flag.json()["appliquer_jours_feries"] is True

    # Suppression directe d'un jour férié (sans blocage CONFLICT_IN_USE) -> 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/jours-feries/{jf_s1['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/jours-feries/{jf_s2['id']}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/jours-feries/{jf_global['id']}",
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


async def test_immediate_holiday_sync_on_crud_and_checkbox_toggle(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Créer/modifier/supprimer un jour férié ou basculer la case synchronise immédiatement le planning."""
    s1 = Service(code="SYNC_S1", nom="Service Sync")
    db_session.add(s1)
    await db_session.flush()
    d1 = Departement(code="SYNC_D1", nom="Dept Sync", service_id=s1.id, ordre=10)
    db_session.add(d1)
    await db_session.flush()
    t1 = Team(nom="Equipe Sync", departement_id=d1.id, ordre=10)
    p1 = Poste(nom="Poste Sync")
    st_jt = ShiftType(
        code="S_JT",
        nom="Jour Sync",
        couleur="#2563EB",
        utilisable_dans_roulement=True,
        est_heure_repos=False,
    )
    st_repos = ShiftType(
        code="REPOS",
        nom="Repos",
        couleur="#94A3B8",
        utilisable_dans_roulement=True,
        est_heure_repos=True,
    )
    db_session.add_all([t1, p1, st_jt, st_repos])
    await db_session.flush()

    pj_jt = PlanRoulementJournalier(
        nom="PJ Jour Sync",
        type_horaire_id=st_jt.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        service_id=s1.id,
    )
    ep_on = EquipePoste(
        equipe_id=t1.id, poste_id=p1.id, ordre=10, appliquer_jours_feries=True
    )
    ep_off = EquipePoste(
        equipe_id=t1.id, poste_id=p1.id, ordre=20, appliquer_jours_feries=False
    )
    ag_on = User(matricule="SY_ON", nom="On", prenom="Agent", role=UserRole.agent, service_id=s1.id)
    ag_off = User(matricule="SY_OFF", nom="Off", prenom="Agent", role=UserRole.agent, service_id=s1.id)
    ag_manual = User(matricule="SY_MAN", nom="Man", prenom="Agent", role=UserRole.agent, service_id=s1.id)
    vacant = User(
        matricule="POSTE_VACANT",
        nom="Vacant",
        prenom="Poste",
        role=UserRole.agent,
        is_vacant_placeholder=True,
    )
    db_session.add_all([pj_jt, ep_on, ep_off, ag_on, ag_off, ag_manual, vacant])
    await db_session.flush()

    d_jf1 = date(2026, 8, 10)
    d_jf2 = date(2026, 8, 11)

    # Auto-generated worked slot on checked poste -> SHOULD sync to FERIE
    a_on_1 = Assignment(
        user_id=ag_on.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_on.id,
        poste_id=p1.id,
        date=d_jf1,
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    a_on_2 = Assignment(
        user_id=ag_on.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_on.id,
        poste_id=p1.id,
        date=d_jf2,
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    # REPOS slot on checked poste -> MUST stay REPOS
    a_repos = Assignment(
        user_id=ag_on.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_on.id,
        poste_id=p1.id,
        date=d_jf1,
        demi_journee=DemiJournee.nuit,
        type_horaire_id=st_repos.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    # Unchecked poste -> MUST stay S_JT
    a_off = Assignment(
        user_id=ag_off.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_off.id,
        poste_id=p1.id,
        date=d_jf1,
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    # Manual slot on checked poste -> MUST stay S_JT
    a_manual = Assignment(
        user_id=ag_manual.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_on.id,
        poste_id=p1.id,
        date=d_jf1,
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=True,
    )
    # Poste Vacant slot on checked poste -> MUST stay S_JT
    a_vacant = Assignment(
        user_id=vacant.id,
        equipe_id=t1.id,
        equipe_poste_id=ep_on.id,
        poste_id=p1.id,
        date=d_jf1,
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj_jt.id,
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    db_session.add_all([a_on_1, a_on_2, a_repos, a_off, a_manual, a_vacant])
    await db_session.flush()
    s1_id = s1.id
    t1_id = t1.id
    ep_on_id = ep_on.id
    st_jt_id = st_jt.id
    st_repos_id = st_repos.id
    a_on_1_id = a_on_1.id
    a_on_2_id = a_on_2.id
    a_repos_id = a_repos.id
    a_off_id = a_off.id
    a_manual_id = a_manual.id
    a_vacant_id = a_vacant.id
    await db_session.commit()

    # 1. Créer un jour férié le 10/08 -> auto-crée FERIE et ne met à jour que a_on_1
    r_create = await api_client.post(
        "/api/v1/admin/jours-feries",
        headers=admin_auth_headers,
        json={
            "nom": "JF Sync Test",
            "type": "chome_specifique",
            "date": d_jf1.isoformat(),
            "service_id": s1_id,
        },
    )
    assert r_create.status_code == 201
    jf_id = r_create.json()["id"]
    assert r_create.json()["synced_assignments"] == 1

    db_session.expire_all()
    ferie_st = (
        await db_session.execute(select(ShiftType).where(ShiftType.code == "FERIE"))
    ).scalar_one()
    ferie_st_id = ferie_st.id
    assert (await db_session.get(Assignment, a_on_1_id)).type_horaire_id == ferie_st_id
    assert (await db_session.get(Assignment, a_on_2_id)).type_horaire_id == st_jt_id
    assert (await db_session.get(Assignment, a_repos_id)).type_horaire_id == st_repos_id
    assert (await db_session.get(Assignment, a_off_id)).type_horaire_id == st_jt_id
    assert (await db_session.get(Assignment, a_manual_id)).type_horaire_id == st_jt_id
    assert (await db_session.get(Assignment, a_vacant_id)).type_horaire_id == st_jt_id

    # 2. Déplacer le jour férié du 10/08 au 11/08 -> restaure a_on_1 et passe a_on_2 en FERIE
    r_upd = await api_client.put(
        f"/api/v1/admin/jours-feries/{jf_id}",
        headers=admin_auth_headers,
        json={
            "nom": "JF Sync Test Déplacé",
            "type": "chome_specifique",
            "date": d_jf2.isoformat(),
            "service_id": s1_id,
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["synced_assignments"] == 2
    db_session.expire_all()
    assert (await db_session.get(Assignment, a_on_1_id)).type_horaire_id == st_jt_id
    assert (await db_session.get(Assignment, a_on_2_id)).type_horaire_id == ferie_st_id

    # 3. Décocher appliquer_jours_feries sur ep_on -> restaure immédiatement a_on_2
    r_uncheck = await api_client.put(
        f"/api/v1/admin/equipes/{t1_id}/equipe-postes/{ep_on_id}",
        headers=admin_auth_headers,
        json={"appliquer_jours_feries": False},
    )
    assert r_uncheck.status_code == 200
    assert r_uncheck.json()["synced_assignments"] == 1
    db_session.expire_all()
    assert (await db_session.get(Assignment, a_on_2_id)).type_horaire_id == st_jt_id

    # 4. Recocher -> repasse a_on_2 en FERIE, puis supprimer le JF -> restaure a_on_2
    r_recheck = await api_client.put(
        f"/api/v1/admin/equipes/{t1_id}/equipe-postes/{ep_on_id}",
        headers=admin_auth_headers,
        json={"appliquer_jours_feries": True},
    )
    assert r_recheck.status_code == 200
    assert r_recheck.json()["synced_assignments"] == 1
    db_session.expire_all()
    assert (await db_session.get(Assignment, a_on_2_id)).type_horaire_id == ferie_st_id

    r_del = await api_client.delete(
        f"/api/v1/admin/jours-feries/{jf_id}",
        headers=admin_auth_headers,
    )
    assert r_del.status_code == 204
    db_session.expire_all()
    assert (await db_session.get(Assignment, a_on_2_id)).type_horaire_id == st_jt_id
