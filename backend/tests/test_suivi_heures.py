"""Tests unitaires et d'intégration pour les compteurs d'heures (Bloc 5.1)."""
import calendar
from datetime import date, time, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    PlanRoulementJournalier,
    Service,
    ShiftType,
    Team,
    User,
    UserRole,
)


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_suivi_env(db_session: AsyncSession) -> dict:
    """Construit un environnement multi-services / multi-équipes pour les tests de suivi."""
    s1 = Service(code="S_A", nom="Centrale Alpha")
    s2 = Service(code="S_B", nom="Réseau Beta")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="D1", nom="Conduite", service_id=s1.id, ordre=10)
    d1_alt = Departement(code="D1B", nom="Maintenance", service_id=s1.id, ordre=20)
    d2 = Departement(code="D2", nom="Distribution", service_id=s2.id, ordre=10)
    db_session.add_all([d1, d1_alt, d2])
    await db_session.flush()

    mgr_a = User(
        matricule="MGR_A",
        nom="Manager",
        prenom="Alpha",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_b = User(
        matricule="MGR_B",
        nom="Manager",
        prenom="Beta",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_orphan = User(
        matricule="MGR_0",
        nom="Manager",
        prenom="SansEquipe",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
    )
    db_session.add_all([mgr_a, mgr_b, mgr_orphan])
    await db_session.flush()

    t1_a = Team(nom="Quart A", departement_id=d1.id, ordre=1, couleur="#3B82F6")
    t1_b = Team(
        nom="Quart B",
        departement_id=d1.id,
        ordre=2,
        couleur="#10B981",
        manager_id=mgr_a.id,
    )
    t1_c = Team(
        nom="Atelier",
        departement_id=d1_alt.id,
        ordre=1,
        couleur="#F59E0B",
        manager_id=mgr_b.id,
    )
    t2 = Team(nom="Équipe Sud", departement_id=d2.id, ordre=1, couleur="#EF4444")
    db_session.add_all([t1_a, t1_b, t1_c, t2])
    await db_session.flush()

    mgr_a.equipe_id = t1_a.id
    mgr_b.equipe_id = t1_c.id

    admin = User(matricule="ADM1", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="CAD1",
        nom="Cadre",
        prenom="Alpha",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    cadre_nosvc = User(
        matricule="CAD0",
        nom="Cadre",
        prenom="Orphelin",
        role=UserRole.cadre,
        service_id=None,
    )
    agent_a1 = User(
        matricule="AG_A1",
        nom="Dupont",
        prenom="Alice",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_a.id,
    )
    agent_b1 = User(
        matricule="AG_B1",
        nom="Martin",
        prenom="Bob",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_b.id,
    )
    agent_c1 = User(
        matricule="AG_C1",
        nom="Durand",
        prenom="Claire",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_alt.id,
        equipe_id=t1_c.id,
    )
    agent_s2 = User(
        matricule="AG_S2",
        nom="Hugo",
        prenom="Victor",
        role=UserRole.agent,
        service_id=s2.id,
        departement_id=d2.id,
        equipe_id=t2.id,
    )
    agent_no_team = User(
        matricule="AG_NT",
        nom="Zed",
        prenom="NoTeam",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=None,
        equipe_id=None,
    )
    db_session.add_all(
        [
            admin,
            cadre_s1,
            cadre_nosvc,
            agent_a1,
            agent_b1,
            agent_c1,
            agent_s2,
            agent_no_team,
        ]
    )
    await db_session.flush()

    vacant = await seed_vacant_agent(db_session)

    st_jt = ShiftType(
        code="JT",
        nom="Jour travaillé",
        couleur="#2563EB",
        utilisable_dans_roulement=True,
        est_heure_repos=False,
    )
    st_hs = ShiftType(
        code="HS",
        nom="Heures supplémentaires",
        couleur="#F97316",
        utilisable_dans_roulement=False,
        est_heure_repos=False,
    )
    st_cp = ShiftType(
        code="CP",
        nom="Congé payé",
        couleur="#22C55E",
        utilisable_dans_roulement=False,
        est_heure_repos=True,
    )
    db_session.add_all([st_jt, st_hs, st_cp])
    await db_session.flush()

    plan_pause = PlanRoulementJournalier(
        nom="Plan Jour Pause",
        type_horaire_id=st_jt.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(13, 0),
        service_id=s1.id,
    )
    db_session.add(plan_pause)
    await db_session.flush()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d1_alt": d1_alt,
        "d2": d2,
        "t1_a": t1_a,
        "t1_b": t1_b,
        "t1_c": t1_c,
        "t2": t2,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "cadre_nosvc": cadre_nosvc,
        "mgr_a": mgr_a,
        "mgr_b": mgr_b,
        "mgr_orphan": mgr_orphan,
        "agent_a1": agent_a1,
        "agent_b1": agent_b1,
        "agent_c1": agent_c1,
        "agent_s2": agent_s2,
        "agent_no_team": agent_no_team,
        "vacant": vacant,
        "st_jt": st_jt,
        "st_hs": st_hs,
        "st_cp": st_cp,
        "plan_pause": plan_pause,
    }


@pytest.mark.asyncio
async def test_suivi_pause_and_rest_hours(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie la déduction de pause du plan journalier et l'isolation des heures de repos."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]
    plan_pause = env["plan_pause"]

    # Jour 1 : 07:00-19:00 avec pause 12:00-13:00 -> 11h effectives (660 min)
    # Jour 2 : 07:00-19:00 sans plan -> 12h effectives (720 min)
    # Jour 3 : CP (est_heure_repos=True) avec plan_pause -> 11h repos (660 min), 0h travaillées
    db_session.add_all(
        [
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 4, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                plan_journalier_id=plan_pause.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.realise,
            ),
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 4, 7),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 4, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=plan_pause.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-01", "end_date": "2026-04-30"},
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["seuil_hebdo_heures"] == 39.0
    assert len(data["agents"]) == 1
    ag = data["agents"][0]
    assert ag["user_id"] == agent.id
    assert ag["heures_travaillees"] == 23.0
    assert ag["heures_repos"] == 11.0
    assert ag["total_heures"] == 34.0
    assert ag["jours_travailles"] == 2
    assert ag["hs"] == {"saisies": 0.0, "depassement_hebdo": 0.0, "total": 0.0}

    compteurs = {c["type_horaire_code"]: c for c in ag["compteurs"]}
    assert set(compteurs.keys()) == {"JT", "CP"}
    assert compteurs["JT"]["minutes"] == 1380
    assert compteurs["JT"]["heures"] == 23.0
    assert compteurs["JT"]["jours"] == 2
    assert compteurs["JT"]["creneaux"] == 2
    assert compteurs["JT"]["est_heure_repos"] is False

    assert compteurs["CP"]["minutes"] == 660
    assert compteurs["CP"]["heures"] == 11.0
    assert compteurs["CP"]["jours"] == 1
    assert compteurs["CP"]["creneaux"] == 1
    assert compteurs["CP"]["est_heure_repos"] is True


@pytest.mark.asyncio
async def test_suivi_hs_additive_no_double_counting(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie la formule HS additive sans double comptage sur 3 semaines ISO distinctes."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]

    # Semaine 1 (2026-04-06 .. 2026-04-12) : 30h JT + 2h HS => saisies=2, dep=0, total=2
    # Semaine 2 (2026-04-13 .. 2026-04-19) : 40h JT + 2h HS => saisies=2, dep=1, total=3
    # Semaine 3 (2026-04-20 .. 2026-04-26) : 48h JT + 0h HS => saisies=0, dep=9, total=9
    rows = [
        # S1 : 30h JT (3x10h) + 2h HS
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 6),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 7),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 8),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 9),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_hs"].id,
            heure_debut=time(7, 0),
            heure_fin=time(9, 0),
        ),
        # S2 : 40h JT (4x10h) + 2h HS
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 13),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 14),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 15),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 16),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(17, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 17),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_hs"].id,
            heure_debut=time(7, 0),
            heure_fin=time(9, 0),
        ),
        # S3 : 48h JT (4x12h)
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 20),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 21),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 22),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 23),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
    ]
    db_session.add_all(rows)
    await db_session.commit()

    headers = _auth_headers(env["admin"])

    # Vérifie chaque semaine individuellement
    r_s1 = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-06", "end_date": "2026-04-12"},
        headers=headers,
    )
    assert r_s1.status_code == 200
    assert r_s1.json()["agents"][0]["hs"] == {
        "saisies": 2.0,
        "depassement_hebdo": 0.0,
        "total": 2.0,
    }

    r_s2 = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-13", "end_date": "2026-04-19"},
        headers=headers,
    )
    assert r_s2.status_code == 200
    assert r_s2.json()["agents"][0]["hs"] == {
        "saisies": 2.0,
        "depassement_hebdo": 1.0,
        "total": 3.0,
    }

    r_s3 = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-20", "end_date": "2026-04-26"},
        headers=headers,
    )
    assert r_s3.status_code == 200
    assert r_s3.json()["agents"][0]["hs"] == {
        "saisies": 0.0,
        "depassement_hebdo": 9.0,
        "total": 9.0,
    }

    # Vérifie la somme sur le mois complet (2+2=4 saisies, 0+1+9=10 dep, total=14)
    r_all = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-01", "end_date": "2026-04-30"},
        headers=headers,
    )
    assert r_all.status_code == 200
    payload = r_all.json()
    assert payload["agents"][0]["heures_travaillees"] == 122.0
    assert payload["agents"][0]["hs"] == {
        "saisies": 4.0,
        "depassement_hebdo": 10.0,
        "total": 14.0,
    }
    assert payload["totaux"]["hs_saisies"] == 4.0
    assert payload["totaux"]["hs_depassement_hebdo"] == 10.0
    assert payload["totaux"]["hs_total"] == 14.0


@pytest.mark.asyncio
async def test_suivi_exclusions_filters_and_aggregations(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie l'exclusion POSTE_VACANT / annule / absent, les filtres et les agrégations."""
    env = await _seed_suivi_env(db_session)

    db_session.add_all(
        [
            # agent_a1 : 10h JT (inclus) + 12h annule (exclu) + 12h absent (exclu)
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 5, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
                statut=AssignmentStatut.realise,
            ),
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 5, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.annule,
            ),
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 5, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.absent,
            ),
            # agent_b1 : 10h JT + 2h HS
            Assignment(
                user_id=env["agent_b1"].id,
                equipe_id=env["t1_b"].id,
                date=date(2026, 5, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
            ),
            Assignment(
                user_id=env["agent_b1"].id,
                equipe_id=env["t1_b"].id,
                date=date(2026, 5, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_hs"].id,
                heure_debut=time(7, 0),
                heure_fin=time(9, 0),
            ),
            # agent_no_team : 8h JT -> regroupé sous "Sans équipe"
            Assignment(
                user_id=env["agent_no_team"].id,
                equipe_id=None,
                date=date(2026, 5, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(16, 0),
            ),
            # vacant : 12h JT (exclu)
            Assignment(
                user_id=env["vacant"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 5, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            ),
        ]
    )
    await db_session.commit()

    headers = _auth_headers(env["admin"])

    # Sans filtre : 3 agents (vacant exclu, annule/absent exclus)
    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-05-01", "end_date": "2026-05-31"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert [a["matricule"] for a in data["agents"]] == ["AG_A1", "AG_B1", "AG_NT"]
    assert data["totaux"]["nb_agents"] == 3
    assert data["totaux"]["heures_travaillees"] == 30.0
    assert data["totaux"]["hs_total"] == 2.0

    # par_equipe trié par equipe_nom.lower() ("Quart A", "Quart B", "Sans équipe")
    assert [e["equipe_nom"] for e in data["par_equipe"]] == [
        "Quart A",
        "Quart B",
        "Sans équipe",
    ]
    # par_type_horaire trié par code.lower() ("HS", "JT") avec jours = distinct (user_id, date)
    by_code = {t["type_horaire_code"]: t for t in data["par_type_horaire"]}
    assert [t["type_horaire_code"] for t in data["par_type_horaire"]] == ["HS", "JT"]
    assert by_code["JT"]["jours"] == 3
    assert by_code["JT"]["heures"] == 28.0
    assert by_code["HS"]["heures"] == 2.0

    # Filtre equipe_id
    r_eq = await api_client.get(
        "/api/v1/suivi/heures",
        params={
            "start_date": "2026-05-01",
            "end_date": "2026-05-31",
            "equipe_id": env["t1_b"].id,
        },
        headers=headers,
    )
    assert r_eq.status_code == 200
    assert [a["user_id"] for a in r_eq.json()["agents"]] == [env["agent_b1"].id]

    # Filtre user_id
    r_usr = await api_client.get(
        "/api/v1/suivi/heures",
        params={
            "start_date": "2026-05-01",
            "end_date": "2026-05-31",
            "user_id": env["agent_a1"].id,
        },
        headers=headers,
    )
    assert r_usr.status_code == 200
    assert [a["user_id"] for a in r_usr.json()["agents"]] == [env["agent_a1"].id]

    # Filtre type_horaire_id
    r_type = await api_client.get(
        "/api/v1/suivi/heures",
        params={
            "start_date": "2026-05-01",
            "end_date": "2026-05-31",
            "type_horaire_id": env["st_hs"].id,
        },
        headers=headers,
    )
    assert r_type.status_code == 200
    assert [a["user_id"] for a in r_type.json()["agents"]] == [env["agent_b1"].id]
    assert r_type.json()["totaux"]["heures_travaillees"] == 2.0

    # Filtre seuil_hebdo_heures personnalisé (ex: 6h -> agent_a1 10h => 4h depassement)
    r_seuil = await api_client.get(
        "/api/v1/suivi/heures",
        params={
            "start_date": "2026-05-01",
            "end_date": "2026-05-31",
            "user_id": env["agent_a1"].id,
            "seuil_hebdo_heures": 6.0,
        },
        headers=headers,
    )
    assert r_seuil.status_code == 200
    assert r_seuil.json()["seuil_hebdo_heures"] == 6.0
    assert r_seuil.json()["agents"][0]["hs"] == {
        "saisies": 0.0,
        "depassement_hebdo": 4.0,
        "total": 4.0,
    }


@pytest.mark.asyncio
async def test_suivi_default_current_month_dates(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie les bornes par défaut (1er et dernier jour du mois courant)."""
    env = await _seed_suivi_env(db_session)
    today = date.today()
    expected_start = today.replace(day=1)
    expected_end = date(
        today.year, today.month, calendar.monthrange(today.year, today.month)[1]
    )

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    assert resp.json()["periode"] == {
        "start": expected_start.isoformat(),
        "end": expected_end.isoformat(),
    }


@pytest.mark.asyncio
async def test_suivi_rbac(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le cloisonnement RBAC strict pour agent, manager, cadre et admin."""
    env = await _seed_suivi_env(db_session)

    db_session.add_all(
        [
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 6, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
            ),
            Assignment(
                user_id=env["agent_b1"].id,
                equipe_id=env["t1_b"].id,
                date=date(2026, 6, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
            ),
            Assignment(
                user_id=env["agent_c1"].id,
                equipe_id=env["t1_c"].id,
                date=date(2026, 6, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
            ),
            Assignment(
                user_id=env["agent_s2"].id,
                equipe_id=env["t2"].id,
                date=date(2026, 6, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
            ),
        ]
    )
    await db_session.commit()
    base_params = {"start_date": "2026-06-01", "end_date": "2026-06-30"}

    # 401 sans authentification
    r_unauth = await api_client.get("/api/v1/suivi/heures", params=base_params)
    assert r_unauth.status_code == 401

    # Agent : voit uniquement lui-même, 403 si autre user/équipe/service
    r_ag = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["agent_a1"]),
    )
    assert r_ag.status_code == 200
    assert [a["user_id"] for a in r_ag.json()["agents"]] == [env["agent_a1"].id]

    r_ag_403 = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "user_id": env["agent_b1"].id},
        headers=_auth_headers(env["agent_a1"]),
    )
    assert r_ag_403.status_code == 403

    r_ag_team_403 = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "equipe_id": env["t1_b"].id},
        headers=_auth_headers(env["agent_a1"]),
    )
    assert r_ag_team_403.status_code == 403

    # Manager : mgr_a gère t1_a (equipe_id) et t1_b (manager_id), pas t1_c ni t2
    r_mgr = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_mgr.status_code == 200
    assert {a["user_id"] for a in r_mgr.json()["agents"]} == {
        env["agent_a1"].id,
        env["agent_b1"].id,
    }

    r_mgr_403_team = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "equipe_id": env["t1_c"].id},
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_mgr_403_team.status_code == 403

    r_mgr_403_user = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "user_id": env["agent_c1"].id},
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_mgr_403_user.status_code == 403

    r_mgr_orphan = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["mgr_orphan"]),
    )
    assert r_mgr_orphan.status_code == 200
    assert r_mgr_orphan.json()["agents"] == []

    # Cadre : cadre_s1 voit tout S1 (a1, b1, c1), pas S2
    r_cad = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cad.status_code == 200
    assert {a["user_id"] for a in r_cad.json()["agents"]} == {
        env["agent_a1"].id,
        env["agent_b1"].id,
        env["agent_c1"].id,
    }

    r_cad_403_svc = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "service_id": env["s2"].id},
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cad_403_svc.status_code == 403

    r_cad_403_user = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "user_id": env["agent_s2"].id},
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cad_403_user.status_code == 403

    r_cad_nosvc = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["cadre_nosvc"]),
    )
    assert r_cad_nosvc.status_code == 200
    assert r_cad_nosvc.json()["agents"] == []

    # Admin : voit tous les services
    r_adm = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["admin"]),
    )
    assert r_adm.status_code == 200
    assert {a["user_id"] for a in r_adm.json()["agents"]} == {
        env["agent_a1"].id,
        env["agent_b1"].id,
        env["agent_c1"].id,
        env["agent_s2"].id,
    }


@pytest.mark.asyncio
async def test_suivi_validation_422(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie les erreurs 422 de validation (dates inversées, > 366j, seuil invalide)."""
    env = await _seed_suivi_env(db_session)
    await db_session.commit()
    headers = _auth_headers(env["admin"])

    # end_date < start_date
    r_inv_dates = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-10", "end_date": "2026-04-01"},
        headers=headers,
    )
    assert r_inv_dates.status_code == 422
    assert r_inv_dates.json()["code"] == "VALIDATION_ERROR"

    # > 366 jours
    start = date(2026, 1, 1)
    end_too_far = start + timedelta(days=367)
    r_too_long = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": start.isoformat(), "end_date": end_too_far.isoformat()},
        headers=headers,
    )
    assert r_too_long.status_code == 422
    assert r_too_long.json()["code"] == "VALIDATION_ERROR"

    # seuil <= 0 et > 80
    for bad_seuil in [0, -5, 80.5]:
        r_bad_seuil = await api_client.get(
            "/api/v1/suivi/heures",
            params={
                "start_date": "2026-04-01",
                "end_date": "2026-04-30",
                "seuil_hebdo_heures": bad_seuil,
            },
            headers=headers,
        )
        assert r_bad_seuil.status_code == 422
        assert r_bad_seuil.json()["code"] == "VALIDATION_ERROR"
