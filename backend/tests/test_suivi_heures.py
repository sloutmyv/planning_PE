"""Tests unitaires et d'intégration pour les compteurs d'heures (Bloc 5.1)."""
import calendar
from datetime import date, datetime, time, timedelta
import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentPoste,
    AffectationPlanPoste,
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    EquipePoste,
    EquipePosteJourFerie,
    JourFerie,
    PlanRoulement,
    PlanRoulementJournalier,
    Poste,
    Service,
    ShiftType,
    Team,
    TypeJourFerie,
    User,
    UserRole,
)
from app.services.time_utils import slice_interval_to_half_days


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

    assert "seuil_hebdo_heures" not in data
    assert len(data["agents"]) == 1
    ag = data["agents"][0]
    assert ag["user_id"] == agent.id
    assert ag["heures_travaillees"] == 23.0
    assert ag["heures_repos"] == 11.0
    assert ag["total_heures"] == 34.0
    assert ag["jours_travailles"] == 2
    assert "hs" not in ag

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
async def test_suivi_hs_in_compteurs_without_weekly_threshold(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie que HS apparaît directement dans compteurs et par_type_horaire sans seuil hebdo."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]

    # Semaine avec 48h JT (4x12h) + 2h HS : pas de calcul de dépassement hebdo,
    # HS est compté directement comme un type horaire travaillé classique.
    rows = [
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
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 4, 24),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_hs"].id,
            heure_debut=time(7, 0),
            heure_fin=time(9, 0),
        ),
    ]
    db_session.add_all(rows)
    await db_session.commit()

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-04-01", "end_date": "2026-04-30"},
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    payload = resp.json()

    assert "seuil_hebdo_heures" not in payload
    assert payload["totaux"] == {
        "nb_agents": 1,
        "heures_travaillees": 50.0,
        "heures_repos": 0.0,
        "heures_astreinte": 0.0,
        "total_heures": 50.0,
    }
    assert "hs_total" not in payload["par_equipe"][0]

    ag = payload["agents"][0]
    assert "hs" not in ag
    assert ag["heures_travaillees"] == 50.0
    assert ag["jours_travailles"] == 5

    ag_compteurs = {c["type_horaire_code"]: c for c in ag["compteurs"]}
    assert ag_compteurs["HS"]["heures"] == 2.0
    assert ag_compteurs["HS"]["minutes"] == 120
    assert ag_compteurs["HS"]["jours"] == 1
    assert ag_compteurs["HS"]["creneaux"] == 1
    assert ag_compteurs["HS"]["est_heure_repos"] is False
    assert ag_compteurs["JT"]["heures"] == 48.0
    assert ag_compteurs["JT"]["creneaux"] == 4

    global_types = {t["type_horaire_code"]: t for t in payload["par_type_horaire"]}
    assert global_types["HS"]["heures"] == 2.0
    assert global_types["HS"]["creneaux"] == 1
    assert global_types["JT"]["heures"] == 48.0
    assert global_types["JT"]["creneaux"] == 4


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

    # Agent : accès interdit (403 SUIVI_ACCESS_DENIED)
    r_ag = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["agent_a1"]),
    )
    assert r_ag.status_code == 403
    assert r_ag.json()["code"] == "SUIVI_ACCESS_DENIED"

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
    """Vérifie les erreurs 422 de validation (dates inversées, > 366j)."""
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


@pytest.mark.asyncio
async def test_suivi_custom_rest_intersects_expected_plan_pe01(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Congé CP continu du 21 au 24 déc. (7 tranches = 84h brutes) avec PE01 les 21-22 et OFF les 23-24 -> 20h, 2 cr., 2 j."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]
    team = env["t1_a"]
    svc = env["s1"]

    poste = Poste(nom="Chef de quart")
    pj_pe01 = PlanRoulementJournalier(
        nom="PE01",
        type_horaire_id=env["st_jt"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(14, 0),
        service_id=svc.id,
    )
    db_session.add_all([poste, pj_pe01])
    await db_session.flush()

    ep = EquipePoste(equipe_id=team.id, poste_id=poste.id, ordre=1)
    plan = PlanRoulement(
        nom="Plan PE01 2j ON 5j OFF",
        service_id=svc.id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj_pe01.id]},
                    {"jour": 2, "plan_journalier_ids": [pj_pe01.id]},
                ],
            }
        ],
    )
    db_session.add_all([ep, plan])
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=agent.id,
                equipe_poste_id=ep.id,
                equipe_id=team.id,
                poste_id=poste.id,
                date_debut=date(2026, 12, 1),
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan.id,
                equipe_poste_id=ep.id,
                equipe_id=team.id,
                poste_id=poste.id,
                date_debut=date(2026, 12, 21),
            ),
        ]
    )

    group_id = str(uuid.uuid4())
    slices = slice_interval_to_half_days(
        datetime(2026, 12, 21, 7, 0),
        datetime(2026, 12, 24, 19, 0),
    )
    assert len(slices) == 7
    for s_date, s_dj, s_start, s_end in slices:
        db_session.add(
            Assignment(
                user_id=agent.id,
                equipe_id=team.id,
                poste_id=poste.id,
                date=s_date,
                demi_journee=s_dj,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=None,
                custom_group_id=group_id,
                heure_debut=s_start,
                heure_fin=s_end,
                statut=AssignmentStatut.confirme,
            )
        )
    await db_session.commit()

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()

    assert len(data["agents"]) == 1
    ag = data["agents"][0]
    assert ag["heures_travaillees"] == 0.0
    assert ag["heures_repos"] == 20.0
    assert ag["total_heures"] == 20.0
    assert ag["jours_travailles"] == 0

    cp = ag["compteurs"][0]
    assert cp["type_horaire_code"] == "CP"
    assert cp["heures"] == 20.0
    assert cp["minutes"] == 1200
    assert cp["jours"] == 2
    assert cp["creneaux"] == 2

    assert len(data["par_type_horaire"]) == 1
    g_cp = data["par_type_horaire"][0]
    assert g_cp["type_horaire_code"] == "CP"
    assert g_cp["heures"] == 20.0
    assert g_cp["jours"] == 2
    assert g_cp["creneaux"] == 2


@pytest.mark.asyncio
async def test_suivi_custom_rest_night_shift_holiday_partial_and_off_only(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie quart de nuit avec pause, exclusion JF du poste, chevauchement partiel et congé 100% OFF."""
    env = await _seed_suivi_env(db_session)
    agent_a = env["agent_a1"]
    agent_b = env["agent_b1"]
    svc = env["s1"]

    poste_a = Poste(nom="Poste Nuit/Jour")
    poste_b = Poste(nom="Poste OFF")
    pj_jour = PlanRoulementJournalier(
        nom="PE_JOUR",
        type_horaire_id=env["st_jt"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(14, 0),
        service_id=svc.id,
    )
    pj_nuit = PlanRoulementJournalier(
        nom="PE_NUIT",
        type_horaire_id=env["st_jt"].id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        pause_debut=time(0, 0),
        pause_fin=time(2, 0),
        service_id=svc.id,
    )
    jf_noel = JourFerie(
        nom="Noël",
        jour=25,
        mois=12,
        type=TypeJourFerie.date_annuel,
        service_id=svc.id,
    )
    db_session.add_all([poste_a, poste_b, pj_jour, pj_nuit, jf_noel])
    await db_session.flush()

    ep_a = EquipePoste(
        equipe_id=env["t1_a"].id,
        poste_id=poste_a.id,
        ordre=1,
        appliquer_jours_feries=True,
    )
    ep_b = EquipePoste(
        equipe_id=env["t1_b"].id,
        poste_id=poste_b.id,
        ordre=1,
        appliquer_jours_feries=False,
    )
    db_session.add_all([ep_a, ep_b])
    await db_session.flush()

    # Plan A (semaine du lun 2026-12-21) :
    # - Lun 21 : Nuit (19:00-07:00, pause 00:00-02:00 -> 10h)
    # - Mar 22 : OFF
    # - Mer 23 : Jour (07:00-19:00, pause 12:00-14:00 -> 10h)
    # - Ven 25 : Jour (07:00-19:00, mais férié sur poste A -> 0h attendu)
    plan_a = PlanRoulement(
        nom="Plan A Mixte",
        service_id=svc.id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj_nuit.id]},
                    {"jour": 3, "plan_journalier_ids": [pj_jour.id]},
                    {"jour": 5, "plan_journalier_ids": [pj_jour.id]},
                ],
            }
        ],
    )
    # Plan B : travaille uniquement le lundi (21 déc), OFF le 22 et le 23
    plan_b = PlanRoulement(
        nom="Plan B Lundi",
        service_id=svc.id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj_jour.id]},
                ],
            }
        ],
    )
    db_session.add_all([plan_a, plan_b])
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=agent_a.id,
                equipe_poste_id=ep_a.id,
                equipe_id=env["t1_a"].id,
                poste_id=poste_a.id,
                date_debut=date(2026, 12, 1),
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_a.id,
                equipe_poste_id=ep_a.id,
                equipe_id=env["t1_a"].id,
                poste_id=poste_a.id,
                date_debut=date(2026, 12, 21),
            ),
            AffectationAgentPoste(
                user_id=agent_b.id,
                equipe_poste_id=ep_b.id,
                equipe_id=env["t1_b"].id,
                poste_id=poste_b.id,
                date_debut=date(2026, 12, 1),
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_b.id,
                equipe_poste_id=ep_b.id,
                equipe_id=env["t1_b"].id,
                poste_id=poste_b.id,
                date_debut=date(2026, 12, 21),
            ),
        ]
    )

    # Agent A :
    # 1) CP couvrant lun 21 07:00 -> mar 22 19:00 (3 tranches 12h, à cheval sur nuit du 21-22) => 10h, 1 cr, 1 j
    grp_nuit = str(uuid.uuid4())
    for s_date, s_dj, s_start, s_end in slice_interval_to_half_days(
        datetime(2026, 12, 21, 7, 0), datetime(2026, 12, 22, 19, 0)
    ):
        db_session.add(
            Assignment(
                user_id=agent_a.id,
                equipe_id=env["t1_a"].id,
                poste_id=poste_a.id,
                date=s_date,
                demi_journee=s_dj,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=None,
                custom_group_id=grp_nuit,
                heure_debut=s_start,
                heure_fin=s_end,
            )
        )

    # 2) CP partiel mer 23 12:00 -> 19:00 (pause 12:00-14:00 -> 5h nettes, 1 cr, 1 j)
    db_session.add(
        Assignment(
            user_id=agent_a.id,
            equipe_id=env["t1_a"].id,
            poste_id=poste_a.id,
            date=date(2026, 12, 23),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_cp"].id,
            plan_journalier_id=None,
            heure_debut=time(12, 0),
            heure_fin=time(19, 0),
        )
    )

    # 3) CP le ven 25 (jour férié du poste) -> 0h, 0 cr
    db_session.add(
        Assignment(
            user_id=agent_a.id,
            equipe_id=env["t1_a"].id,
            poste_id=poste_a.id,
            date=date(2026, 12, 25),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_cp"].id,
            plan_journalier_id=None,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        )
    )

    # Agent B : CP uniquement sur mar 22 et mer 23 (jours OFF) -> 0h, totalement exclu
    grp_off = str(uuid.uuid4())
    for s_date, s_dj, s_start, s_end in slice_interval_to_half_days(
        datetime(2026, 12, 22, 7, 0), datetime(2026, 12, 23, 19, 0)
    ):
        db_session.add(
            Assignment(
                user_id=agent_b.id,
                equipe_id=env["t1_b"].id,
                poste_id=poste_b.id,
                date=s_date,
                demi_journee=s_dj,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=None,
                custom_group_id=grp_off,
                heure_debut=s_start,
                heure_fin=s_end,
            )
        )

    await db_session.commit()

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()

    # Seul agent_a apparaît (agent_b a 0h -> exclu)
    assert [a["user_id"] for a in data["agents"]] == [agent_a.id]
    ag = data["agents"][0]
    assert ag["heures_repos"] == 15.0  # 10h nuit + 5h partiel + 0h férié
    assert ag["compteurs"][0]["creneaux"] == 2
    assert ag["compteurs"][0]["jours"] == 2

    # Vérifier le cas où aucun agent n'a de tranche non-nulle -> réponse vide propre
    resp_b = await api_client.get(
        "/api/v1/suivi/heures",
        params={
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
            "user_id": agent_b.id,
        },
        headers=_auth_headers(env["admin"]),
    )
    assert resp_b.status_code == 200
    assert resp_b.json()["agents"] == []
    assert resp_b.json()["par_type_horaire"] == []
    assert resp_b.json()["totaux"]["nb_agents"] == 0


@pytest.mark.asyncio
async def test_suivi_custom_rest_fallback_without_active_plan(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Sans plan de roulement actif à la date, un repos sur mesure retombe sur sa durée brute."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]

    db_session.add(
        Assignment(
            user_id=agent.id,
            equipe_id=env["t1_a"].id,
            date=date(2026, 12, 21),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_cp"].id,
            plan_journalier_id=None,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
            statut=AssignmentStatut.confirme,
        )
    )
    await db_session.commit()

    resp = await api_client.get(
        "/api/v1/suivi/heures",
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()

    assert len(data["agents"]) == 1
    ag = data["agents"][0]
    assert ag["heures_repos"] == 12.0
    assert ag["compteurs"][0]["heures"] == 12.0
    assert ag["compteurs"][0]["jours"] == 1
    assert ag["compteurs"][0]["creneaux"] == 1


@pytest.mark.asyncio
async def test_suivi_multi_agents_filter_rbac_and_pdf(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le filtre multi-agents user_ids (suivi, déduplication, RBAC, export PDF)."""
    env = await _seed_suivi_env(db_session)
    db_session.add_all(
        [
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 12, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=env["agent_b1"].id,
                equipe_id=env["t1_b"].id,
                date=date(2026, 12, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=env["agent_c1"].id,
                equipe_id=env["t1_c"].id,
                date=date(2026, 12, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_hs"].id,
                heure_debut=time(19, 0),
                heure_fin=time(21, 0),
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=env["agent_s2"].id,
                equipe_id=env["t2"].id,
                date=date(2026, 12, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
        ]
    )
    await db_session.commit()

    base_params = [("start_date", "2026-12-01"), ("end_date", "2026-12-31")]

    # 1. Admin : user_ids=[agent_a1, agent_c1] filtre exactement ces 2 agents
    r_multi = await api_client.get(
        "/api/v1/suivi/heures",
        params=[
            *base_params,
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_c1"].id)),
        ],
        headers=_auth_headers(env["admin"]),
    )
    assert r_multi.status_code == 200
    body = r_multi.json()
    assert {a["user_id"] for a in body["agents"]} == {
        env["agent_a1"].id,
        env["agent_c1"].id,
    }
    assert {e["equipe_id"] for e in body["par_equipe"]} == {
        env["t1_a"].id,
        env["t1_c"].id,
    }
    assert {t["type_horaire_code"] for t in body["par_type_horaire"]} == {"HS", "JT"}
    assert body["totaux"]["nb_agents"] == 2
    assert body["totaux"]["heures_travaillees"] == 14.0

    # 2. Combinaison user_id + user_ids avec doublon -> déduplication propre
    r_combined = await api_client.get(
        "/api/v1/suivi/heures",
        params=[
            *base_params,
            ("user_id", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_b1"].id)),
        ],
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_combined.status_code == 200
    assert {a["user_id"] for a in r_combined.json()["agents"]} == {
        env["agent_a1"].id,
        env["agent_b1"].id,
    }
    assert r_combined.json()["totaux"]["nb_agents"] == 2

    # 3. RBAC strict : manager hors équipe -> 403 ACCESS_DENIED
    r_mgr_denied = await api_client.get(
        "/api/v1/suivi/heures",
        params=[
            *base_params,
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_c1"].id)),
        ],
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_mgr_denied.status_code == 403
    assert r_mgr_denied.json()["code"] == "ACCESS_DENIED"

    # 4. RBAC strict : cadre hors service -> 403 SERVICE_ACCESS_DENIED
    r_cadre_denied = await api_client.get(
        "/api/v1/suivi/heures",
        params=[
            *base_params,
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_s2"].id)),
        ],
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cadre_denied.status_code == 403
    assert r_cadre_denied.json()["code"] == "SERVICE_ACCESS_DENIED"

    # 5. Export PDF suivi avec user_ids : 200 dans le périmètre, 403 hors périmètre
    r_pdf_ok = await api_client.get(
        "/api/v1/export/pdf",
        params=[
            ("type", "suivi"),
            *base_params,
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_b1"].id)),
        ],
        headers=_auth_headers(env["mgr_a"]),
    )
    assert r_pdf_ok.status_code == 200
    assert r_pdf_ok.headers["content-type"] == "application/pdf"
    assert r_pdf_ok.content.startswith(b"%PDF")

    r_pdf_denied = await api_client.get(
        "/api/v1/export/pdf",
        params=[
            ("type", "suivi"),
            *base_params,
            ("user_ids", str(env["agent_a1"].id)),
            ("user_ids", str(env["agent_s2"].id)),
        ],
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_pdf_denied.status_code == 403
    assert r_pdf_denied.json()["code"] == "SERVICE_ACCESS_DENIED"


@pytest.mark.asyncio
async def test_suivi_categorie_astreinte_ad_as_and_filter(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Sépare AD/AS dans la catégorie astreinte (hors travail et hors repos, sans intersection repos)."""
    env = await _seed_suivi_env(db_session)
    agent = env["agent_a1"]

    poste = Poste(nom="Poste Astreinte")
    st_ad = ShiftType(
        code="AD",
        nom="Astreinte à domicile",
        couleur="#FBBF24",
        utilisable_dans_roulement=True,
        categorie="astreinte",
    )
    st_as = ShiftType(
        code="AS",
        nom="Astreinte sur site",
        couleur="#F5EC00",
        utilisable_dans_roulement=True,
        categorie="astreinte",
    )
    db_session.add_all([poste, st_ad, st_as])
    await db_session.flush()
    assert st_ad.est_heure_repos is False
    assert st_as.est_heure_repos is False

    ep = EquipePoste(equipe_id=env["t1_a"].id, poste_id=poste.id, ordre=10)
    db_session.add(ep)
    await db_session.flush()

    pj_as = PlanRoulementJournalier(
        nom="AS01",
        type_horaire_id=st_as.id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        service_id=env["s1"].id,
    )
    plan_travail = PlanRoulement(
        nom="Cycle JT",
        duree_semaines=1,
        service_id=env["s1"].id,
        sequence=[
            {
                "semaine": 1,
                "jours": [{"jour": 1, "plan_journalier_ids": [env["plan_pause"].id]}],
            }
        ],
    )
    db_session.add_all([pj_as, plan_travail])
    await db_session.flush()

    # L'agent a un plan actif le lundi 2026-12-07 seulement :
    # - un AD manuel sans plan_journalier_id le mardi 2026-12-08 (hors plan attendu)
    #   ne doit PAS être annulé par la règle d'intersection des repos sur mesure !
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=agent.id,
                equipe_poste_id=ep.id,
                equipe_id=env["t1_a"].id,
                poste_id=poste.id,
                date_debut=date(2026, 12, 1),
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_travail.id,
                equipe_poste_id=ep.id,
                equipe_id=env["t1_a"].id,
                poste_id=poste.id,
                date_debut=date(2026, 12, 7),
            ),
            # JT avec pause 1h -> 11h travail
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 12, 7),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                plan_journalier_id=env["plan_pause"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
            # AS de nuit liée à pj_as -> 12h astreinte
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 12, 7),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=st_as.id,
                plan_journalier_id=pj_as.id,
                heure_debut=time(19, 0),
                heure_fin=time(7, 0),
                statut=AssignmentStatut.confirme,
            ),
            # AD manuelle sans plan_journalier_id le mardi (jour OFF) -> 10h astreinte conservée
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 12, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_ad.id,
                plan_journalier_id=None,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
                statut=AssignmentStatut.confirme,
            ),
            # CP 12h le lundi 2026-12-14 (jour travaillé avec pause 1h) -> 11h repos après intersection
            Assignment(
                user_id=agent.id,
                equipe_id=env["t1_a"].id,
                date=date(2026, 12, 14),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=None,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
        ]
    )
    await db_session.commit()

    base_params = {"start_date": "2026-12-01", "end_date": "2026-12-31"}
    r_all = await api_client.get(
        "/api/v1/suivi/heures",
        params=base_params,
        headers=_auth_headers(env["admin"]),
    )
    assert r_all.status_code == 200
    data = r_all.json()

    assert len(data["agents"]) == 1
    ag = data["agents"][0]
    assert ag["heures_travaillees"] == 11.0
    assert ag["heures_repos"] == 11.0
    assert ag["heures_astreinte"] == 22.0
    assert ag["total_heures"] == 44.0
    assert ag["jours_travailles"] == 1

    eq = data["par_equipe"][0]
    assert eq["heures_travaillees"] == 11.0
    assert eq["heures_repos"] == 11.0
    assert eq["heures_astreinte"] == 22.0
    assert eq["total_heures"] == 44.0

    assert data["totaux"] == {
        "nb_agents": 1,
        "heures_travaillees": 11.0,
        "heures_repos": 11.0,
        "heures_astreinte": 22.0,
        "total_heures": 44.0,
    }

    by_code = {t["type_horaire_code"]: t for t in data["par_type_horaire"]}
    assert by_code["AD"]["categorie"] == "astreinte"
    assert by_code["AD"]["heures"] == 10.0
    assert by_code["AS"]["categorie"] == "astreinte"
    assert by_code["AS"]["heures"] == 12.0
    assert by_code["CP"]["categorie"] == "repos"
    assert by_code["JT"]["categorie"] == "travail"

    # Filtre categorie=astreinte sur /suivi/heures
    r_ast = await api_client.get(
        "/api/v1/suivi/heures",
        params={**base_params, "categorie": "astreinte"},
        headers=_auth_headers(env["admin"]),
    )
    assert r_ast.status_code == 200
    ast_data = r_ast.json()
    assert ast_data["totaux"]["heures_travaillees"] == 0.0
    assert ast_data["totaux"]["heures_repos"] == 0.0
    assert ast_data["totaux"]["heures_astreinte"] == 22.0
    assert ast_data["totaux"]["total_heures"] == 22.0
    assert [t["type_horaire_code"] for t in ast_data["par_type_horaire"]] == ["AD", "AS"]

    # Export PDF suivi filtré sur categorie=astreinte
    r_pdf = await api_client.get(
        "/api/v1/export/pdf",
        params={"type": "suivi", **base_params, "categorie": "astreinte"},
        headers=_auth_headers(env["admin"]),
    )
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF")
