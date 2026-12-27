"""Tests unitaires et d'intégration pour les indicateurs de déviation (Bloc 4.4)."""
from datetime import date, time

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models import (
    AffectationAgentPoste,
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    EquipePoste,
    Poste,
    Service,
    ShiftType,
    Team,
    User,
    UserRole,
)
from app.services.planning_rules import compute_deviations_for_users


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_dev_env(db_session: AsyncSession) -> dict:
    """Crée un environnement minimal multi-services pour tester les déviations."""
    s1 = Service(code="DEV_S1", nom="Centrale Alpha")
    s2 = Service(code="DEV_S2", nom="Centrale Beta")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="DEV_D1", nom="Conduite", service_id=s1.id, ordre=1)
    d2 = Departement(code="DEV_D2", nom="Réseau", service_id=s2.id, ordre=1)
    db_session.add_all([d1, d2])
    await db_session.flush()

    t1 = Team(nom="Quart A", departement_id=d1.id, ordre=1)
    t2 = Team(nom="Quart B", departement_id=d2.id, ordre=1)
    db_session.add_all([t1, t2])
    await db_session.flush()

    p1 = Poste(nom="Chef de Bloc")
    db_session.add(p1)
    await db_session.flush()

    st_jt = ShiftType(
        code="JT", nom="Jour travaillé", couleur="#2563EB", utilisable_dans_roulement=True
    )
    st_nt = ShiftType(
        code="NT", nom="Nuit travaillée", couleur="#1E293B", utilisable_dans_roulement=True
    )
    st_repos = ShiftType(
        code="REPOS", nom="Repos", couleur="#94A3B8", utilisable_dans_roulement=True
    )
    st_cp = ShiftType(
        code="CP", nom="Congé payé", couleur="#22C55E", utilisable_dans_roulement=False
    )
    st_ferie = ShiftType(
        code="FERIE", nom="Jour férié", couleur="#A855F7", utilisable_dans_roulement=False
    )
    db_session.add_all([st_jt, st_nt, st_repos, st_cp, st_ferie])
    await db_session.flush()

    admin = User(matricule="DEV_ADM", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="DEV_CAD1",
        nom="Cadre",
        prenom="S1",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    agent_s1 = User(
        matricule="DEV_AG1",
        nom="Zola",
        prenom="Emile",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_s1_bis = User(
        matricule="DEV_AG1B",
        nom="Hugo",
        prenom="Victor",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_s2 = User(
        matricule="DEV_AG2",
        nom="Camus",
        prenom="Albert",
        role=UserRole.agent,
        service_id=s2.id,
        departement_id=d2.id,
        equipe_id=t2.id,
    )
    agent_no_svc = User(
        matricule="DEV_NOSVC",
        nom="Sans",
        prenom="Service",
        role=UserRole.agent,
        service_id=None,
    )
    db_session.add_all(
        [admin, cadre_s1, agent_s1, agent_s1_bis, agent_s2, agent_no_svc]
    )
    await db_session.flush()

    ep1 = EquipePoste(equipe_id=t1.id, poste_id=p1.id, ordre=10)
    ep2 = EquipePoste(equipe_id=t2.id, poste_id=p1.id, ordre=10)
    db_session.add_all([ep1, ep2])
    await db_session.flush()

    aff1 = AffectationAgentPoste(
        user_id=agent_s1.id,
        equipe_poste_id=ep1.id,
        poste_id=p1.id,
        equipe_id=t1.id,
        date_debut=date(2026, 1, 1),
        date_fin=None,
    )
    aff2 = AffectationAgentPoste(
        user_id=agent_s2.id,
        equipe_poste_id=ep2.id,
        poste_id=p1.id,
        equipe_id=t2.id,
        date_debut=date(2026, 1, 1),
        date_fin=None,
    )
    db_session.add_all([aff1, aff2])
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d2": d2,
        "t1": t1,
        "t2": t2,
        "p1": p1,
        "st_jt": st_jt,
        "st_nt": st_nt,
        "st_repos": st_repos,
        "st_cp": st_cp,
        "st_ferie": st_ferie,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "agent_s1": agent_s1,
        "agent_s1_bis": agent_s1_bis,
        "agent_s2": agent_s2,
        "agent_no_svc": agent_no_svc,
    }


@pytest.mark.asyncio
async def test_deviation_duree_jour_max(db_session: AsyncSession) -> None:
    """Seuil 1 (DUREE_JOUR_MAX) : 12h00 OK vs 12h30 KO."""
    env = await _seed_dev_env(db_session)
    uid_ok = env["agent_s1"].id
    uid_ko = env["agent_s1_bis"].id

    db_session.add_all(
        [
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 3),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            ),
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 3),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 30),
            ),
        ]
    )
    await db_session.commit()

    assert await compute_deviations_for_users(db_session, [], date(2026, 6, 1), date(2026, 6, 30)) == []

    devs = await compute_deviations_for_users(
        db_session, [uid_ok, uid_ko, uid_ko], date(2026, 6, 1), date(2026, 6, 30)
    )
    assert len(devs) == 1
    dev = devs[0]
    assert dev["user_id"] == uid_ko
    assert dev["date"] == date(2026, 6, 3)
    assert dev["regle"] == "DUREE_JOUR_MAX"
    assert dev["libelle"] == "Durée max/jour (12h)"
    assert "12h30" in dev["detail"]
    assert dev["scope"] == "jour"
    assert dev["week_start"] is None
    assert dev["week_end"] is None


@pytest.mark.asyncio
async def test_deviation_repos_min(db_session: AsyncSession) -> None:
    """Seuil 2 (REPOS_MIN) : 10h00 OK vs 9h30 KO (rattaché à la date du second shift)."""
    env = await _seed_dev_env(db_session)
    uid_ok = env["agent_s1"].id
    uid_ko = env["agent_s1_bis"].id

    # Agent OK : nuit 08/06 19:00 -> 09/06 07:00, puis shift 09/06 17:00 -> 23:00 (10h de repos)
    # Agent KO : nuit 08/06 19:00 -> 09/06 07:00, puis shift 09/06 16:30 -> 22:30 (9h30 de repos)
    db_session.add_all(
        [
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 8),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nt"].id,
                heure_debut=time(19, 0),
                heure_fin=time(7, 0),
            ),
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 9),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(17, 0),
                heure_fin=time(23, 0),
            ),
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 8),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nt"].id,
                heure_debut=time(19, 0),
                heure_fin=time(7, 0),
            ),
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 9),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(16, 30),
                heure_fin=time(22, 30),
            ),
        ]
    )
    await db_session.commit()

    devs = await compute_deviations_for_users(
        db_session, [uid_ok, uid_ko], date(2026, 6, 1), date(2026, 6, 30)
    )
    assert len(devs) == 1
    dev = devs[0]
    assert dev["user_id"] == uid_ko
    assert dev["date"] == date(2026, 6, 9)
    assert dev["regle"] == "REPOS_MIN"
    assert dev["libelle"] == "Repos journalier min (10h)"
    assert "9h30" in dev["detail"]
    assert dev["scope"] == "jour"
    assert dev["week_start"] is None
    assert dev["week_end"] is None


@pytest.mark.asyncio
async def test_deviation_duree_semaine_max(db_session: AsyncSession) -> None:
    """Seuil 3 (DUREE_SEMAINE_MAX) : 48h/sem OK vs 49h/sem KO (scope=semaine)."""
    env = await _seed_dev_env(db_session)
    uid_ok = env["agent_s1"].id
    uid_ko = env["agent_s1_bis"].id

    # Semaine ISO 2026-06-08 (lundi) .. 2026-06-14 (dimanche)
    for offset in range(4):
        d = date(2026, 6, 8 + offset)
        db_session.add(
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=d,
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            )
        )
        db_session.add(
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=d,
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            )
        )
    # 1h de plus le vendredi pour uid_ko -> 49h
    db_session.add(
        Assignment(
            user_id=uid_ko,
            equipe_id=env["t1"].id,
            date=date(2026, 6, 12),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(7, 0),
            heure_fin=time(8, 0),
        )
    )
    await db_session.commit()

    # Vérifie aussi avec une fenêtre partielle recouvrant la semaine (10/06..12/06)
    devs = await compute_deviations_for_users(
        db_session, [uid_ok, uid_ko], date(2026, 6, 10), date(2026, 6, 12)
    )
    assert len(devs) == 1
    dev = devs[0]
    assert dev["user_id"] == uid_ko
    assert dev["date"] == date(2026, 6, 8)
    assert dev["regle"] == "DUREE_SEMAINE_MAX"
    assert dev["libelle"] == "Durée max/semaine (48h)"
    assert "49h00" in dev["detail"]
    assert dev["scope"] == "semaine"
    assert dev["week_start"] == date(2026, 6, 8)
    assert dev["week_end"] == date(2026, 6, 14)


@pytest.mark.asyncio
async def test_deviation_jours_consecutifs_max_cross_month(
    db_session: AsyncSession,
) -> None:
    """Seuil 4 (JOURS_CONSECUTIFS_MAX) : 6j OK vs 7j KO à cheval fin de mois -> début de mois."""
    env = await _seed_dev_env(db_session)
    uid_ok = env["agent_s1"].id
    uid_ko = env["agent_s1_bis"].id

    # 6 jours en fin de mai (26..31 mai, shifts de 7h)
    for day_num in range(26, 32):
        d = date(2026, 5, day_num)
        db_session.add(
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=d,
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(15, 0),
            )
        )
        db_session.add(
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=d,
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(15, 0),
            )
        )

    # uid_ok se repose le 01/06 puis travaille du 02/06 au 07/06 (6 jours -> OK)
    for day_num in range(2, 8):
        db_session.add(
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, day_num),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(15, 0),
            )
        )

    # uid_ko travaille les 01/06 (7e jour) et 02/06 (8e jour)
    for day_num in (1, 2):
        db_session.add(
            Assignment(
                user_id=uid_ko,
                equipe_id=env["t1"].id,
                date=date(2026, 6, day_num),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(15, 0),
            )
        )
    await db_session.commit()

    devs = await compute_deviations_for_users(
        db_session, [uid_ok, uid_ko], date(2026, 6, 1), date(2026, 6, 30)
    )
    assert [(d["user_id"], d["date"], d["regle"], d["scope"]) for d in devs] == [
        (uid_ko, date(2026, 6, 1), "JOURS_CONSECUTIFS_MAX", "jour"),
        (uid_ko, date(2026, 6, 2), "JOURS_CONSECUTIFS_MAX", "jour"),
    ]
    assert devs[0]["libelle"] == "Jours consécutifs max (6j)"
    assert "7 jours" in devs[0]["detail"]
    assert "8 jours" in devs[1]["detail"]


@pytest.mark.asyncio
async def test_deviation_repos_hebdo_min(db_session: AsyncSession) -> None:
    """Seuil 5 (REPOS_HEBDO_MIN) : 24h continu OK vs < 24h KO (dont nuit chevauchant lundi)."""
    env = await _seed_dev_env(db_session)
    uid_ok = env["agent_s1"].id
    uid_ko_sun = env["agent_s1_bis"].id
    uid_ko_overlap = env["agent_s2"].id

    # Semaine ISO 2026-06-15 .. 2026-06-21 :
    # 1. uid_ok : lun..ven 08:00-14:00 (30h), sam 08:00-16:00 (8h), dim 16:00-23:59 -> trou 24h00 (sam 16:00 -> dim 16:00) -> pas de REPOS_HEBDO_MIN
    for day_num in range(15, 20):
        db_session.add(
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, day_num),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(14, 0),
            )
        )
    db_session.add_all(
        [
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 20),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(16, 0),
            ),
            Assignment(
                user_id=uid_ok,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 21),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nt"].id,
                heure_debut=time(16, 0),
                heure_fin=time(0, 0),
            ),
        ]
    )

    # 2. uid_ko_sun : idem mais dim 15:00-23:00 -> plus grand trou 23h00 (< 24h)
    for day_num in range(15, 20):
        db_session.add(
            Assignment(
                user_id=uid_ko_sun,
                equipe_id=env["t1"].id,
                date=date(2026, 6, day_num),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(14, 0),
            )
        )
    db_session.add_all(
        [
            Assignment(
                user_id=uid_ko_sun,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 20),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(8, 0),
                heure_fin=time(16, 0),
            ),
            Assignment(
                user_id=uid_ko_sun,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 21),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nt"].id,
                heure_debut=time(15, 0),
                heure_fin=time(23, 0),
            ),
        ]
    )

    # 3. uid_ko_overlap : nuit du dim précédent (14/06 19:00 -> 15/06 07:00), lundi OFF,
    # mar..sam 06:00-14:00, dim 13:00-21:00 -> max trou = 23h00 (sans 7j consécutifs)
    db_session.add(
        Assignment(
            user_id=uid_ko_overlap,
            equipe_id=env["t2"].id,
            date=date(2026, 6, 14),
            demi_journee=DemiJournee.nuit,
            type_horaire_id=env["st_nt"].id,
            heure_debut=time(19, 0),
            heure_fin=time(7, 0),
        )
    )
    for day_num in range(16, 21):
        db_session.add(
            Assignment(
                user_id=uid_ko_overlap,
                equipe_id=env["t2"].id,
                date=date(2026, 6, day_num),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(6, 0),
                heure_fin=time(14, 0),
            )
        )
    db_session.add(
        Assignment(
            user_id=uid_ko_overlap,
            equipe_id=env["t2"].id,
            date=date(2026, 6, 21),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            heure_debut=time(13, 0),
            heure_fin=time(21, 0),
        )
    )
    await db_session.commit()

    devs = await compute_deviations_for_users(
        db_session,
        [uid_ok, uid_ko_sun, uid_ko_overlap],
        date(2026, 6, 15),
        date(2026, 6, 21),
    )

    hebdo_devs = [d for d in devs if d["regle"] == "REPOS_HEBDO_MIN"]
    assert [(d["user_id"], d["date"], d["week_start"], d["week_end"], d["scope"]) for d in hebdo_devs] == [
        (uid_ko_sun, date(2026, 6, 15), date(2026, 6, 15), date(2026, 6, 21), "semaine"),
        (uid_ko_overlap, date(2026, 6, 15), date(2026, 6, 15), date(2026, 6, 21), "semaine"),
    ]
    assert hebdo_devs[0]["libelle"] == "Repos hebdomadaire min (24h)"
    assert "23h00" in hebdo_devs[0]["detail"]
    assert "23h00" in hebdo_devs[1]["detail"]


@pytest.mark.asyncio
async def test_deviations_ignore_non_worked_and_cancelled_absent(
    db_session: AsyncSession,
) -> None:
    """Ignorance stricte de REPOS, CP, FERIE et statuts annule / absent."""
    env = await _seed_dev_env(db_session)
    uid = env["agent_s1"].id

    # 8 jours consécutifs de REPOS / CP / FERIE
    non_worked_types = [
        env["st_repos"].id,
        env["st_cp"].id,
        env["st_ferie"].id,
        env["st_repos"].id,
        env["st_cp"].id,
        env["st_ferie"].id,
        env["st_repos"].id,
        env["st_cp"].id,
    ]
    for idx, st_id in enumerate(non_worked_types):
        db_session.add(
            Assignment(
                user_id=uid,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 1 + idx),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_id,
                heure_debut=time(7, 0),
                heure_fin=time(22, 0),
            )
        )

    # Créneaux JT de 14h en statut annule et absent sur le même jour
    db_session.add_all(
        [
            Assignment(
                user_id=uid,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(6, 0),
                heure_fin=time(20, 0),
                statut=AssignmentStatut.annule,
            ),
            Assignment(
                user_id=uid,
                equipe_id=env["t1"].id,
                date=date(2026, 6, 10),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nt"].id,
                heure_debut=time(20, 0),
                heure_fin=time(10, 0),
                statut=AssignmentStatut.absent,
            ),
        ]
    )
    await db_session.commit()

    devs = await compute_deviations_for_users(
        db_session, [uid], date(2026, 6, 1), date(2026, 6, 30)
    )
    assert devs == []


@pytest.mark.asyncio
async def test_planning_departement_grid_exposes_deviations(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie que GET /api/v1/planning/departement retourne les déviations des agents de la grille."""
    env = await _seed_dev_env(db_session)

    db_session.add_all(
        [
            Assignment(
                user_id=env["agent_s1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 6, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(20, 0),
            ),
            # Agent d'un autre service avec déviation -> ne doit pas fuiter dans t1
            Assignment(
                user_id=env["agent_s2"].id,
                equipe_id=env["t2"].id,
                poste_id=env["p1"].id,
                date=date(2026, 6, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(21, 0),
            ),
        ]
    )
    await db_session.commit()

    res = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-06-10", "period": "1m", "equipe_id": env["t1"].id},
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert res.status_code == 200
    grid = res.json()
    assert len(grid["deviations"]) == 1
    assert grid["deviations"][0]["user_id"] == env["agent_s1"].id
    assert grid["deviations"][0]["date"] == "2026-06-10"
    assert grid["deviations"][0]["regle"] == "DUREE_JOUR_MAX"
    assert "13h00" in grid["deviations"][0]["detail"]


@pytest.mark.asyncio
async def test_get_deviations_endpoint_crud_and_errors(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie GET /api/v1/planning/deviations : auth, 422, 404, 403 et mise à jour POST/PUT/DELETE."""
    env = await _seed_dev_env(db_session)
    uid = env["agent_s1"].id

    # 1. Non authentifié -> 401
    unauth = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
    )
    assert unauth.status_code == 401

    # 2. date_fin < date_debut -> 422
    bad_dates = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-15", "date_fin": "2026-06-10"},
        headers=_auth_headers(env["admin"]),
    )
    assert bad_dates.status_code == 422
    assert bad_dates.json()["code"] == "VALIDATION_ERROR"
    assert bad_dates.json()["field"] == "date_fin"

    # 3. User absent -> 404
    not_found = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": 999999, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
        headers=_auth_headers(env["admin"]),
    )
    assert not_found.status_code == 404
    assert not_found.json()["code"] == "NOT_FOUND"

    # 4. Cloisonnement inter-services -> 403 SERVICE_ACCESS_DENIED (y compris user sans service_id)
    for requester in (env["cadre_s1"], env["agent_s1"]):
        res_other_svc = await api_client.get(
            "/api/v1/planning/deviations",
            params={
                "user_id": env["agent_s2"].id,
                "date_debut": "2026-06-01",
                "date_fin": "2026-06-30",
            },
            headers=_auth_headers(requester),
        )
        assert res_other_svc.status_code == 403
        assert res_other_svc.json()["code"] == "SERVICE_ACCESS_DENIED"

        res_no_svc = await api_client.get(
            "/api/v1/planning/deviations",
            params={
                "user_id": env["agent_no_svc"].id,
                "date_debut": "2026-06-01",
                "date_fin": "2026-06-30",
            },
            headers=_auth_headers(requester),
        )
        assert res_no_svc.status_code == 403
        assert res_no_svc.json()["code"] == "SERVICE_ACCESS_DENIED"

    # Même service autorisé (cadre et agent) + admin sur autre service
    for requester, target_id in (
        (env["cadre_s1"], uid),
        (env["agent_s1"], uid),
        (env["admin"], env["agent_s2"].id),
    ):
        ok_res = await api_client.get(
            "/api/v1/planning/deviations",
            params={
                "user_id": target_id,
                "date_debut": "2026-06-01",
                "date_fin": "2026-06-30",
            },
            headers=_auth_headers(requester),
        )
        assert ok_res.status_code == 200
        assert ok_res.json() == []

    # 5. Cycle POST -> GET -> PUT -> GET -> DELETE -> GET (découpage strict 07-19 + 19-07)
    cadre_headers = _auth_headers(env["cadre_s1"])

    create_day_res = await api_client.post(
        "/api/v1/assignments",
        json={
            "user_id": uid,
            "date": "2026-06-11",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "equipe_id": env["t1"].id,
            "heure_debut": "07:00:00",
            "heure_fin": "19:00:00",
        },
        headers=cadre_headers,
    )
    assert create_day_res.status_code == 201

    create_night_res = await api_client.post(
        "/api/v1/assignments",
        json={
            "user_id": uid,
            "date": "2026-06-11",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_jt"].id,
            "equipe_id": env["t1"].id,
            "heure_debut": "19:00:00",
            "heure_fin": "20:00:00",
            "override": True,
            "override_reason": "Renfort exceptionnel",
        },
        headers=cadre_headers,
    )
    assert create_night_res.status_code == 201
    night_assign_id = create_night_res.json()["id"]

    dev_after_post = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
        headers=cadre_headers,
    )
    assert dev_after_post.status_code == 200
    assert ("2026-06-11", "DUREE_JOUR_MAX") in {
        (d["date"], d["regle"]) for d in dev_after_post.json()
    }

    # PUT annule le créneau 19-07 -> déviation disparue
    update_res = await api_client.put(
        f"/api/v1/assignments/{night_assign_id}",
        json={"statut": "annule"},
        headers=cadre_headers,
    )
    assert update_res.status_code == 200

    dev_after_put = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
        headers=cadre_headers,
    )
    assert dev_after_put.status_code == 200
    assert dev_after_put.json() == []

    # PUT réactive 19-07 -> déviation réapparaît, puis DELETE -> disparaît
    re_exceed_res = await api_client.put(
        f"/api/v1/assignments/{night_assign_id}",
        json={
            "statut": "planifie",
            "override": True,
            "override_reason": "Prolongation",
        },
        headers=cadre_headers,
    )
    assert re_exceed_res.status_code == 200

    dev_before_delete = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
        headers=cadre_headers,
    )
    assert ("2026-06-11", "DUREE_JOUR_MAX") in {
        (d["date"], d["regle"]) for d in dev_before_delete.json()
    }

    del_res = await api_client.delete(
        f"/api/v1/assignments/{night_assign_id}",
        headers=cadre_headers,
    )
    assert del_res.status_code == 204

    dev_after_delete = await api_client.get(
        "/api/v1/planning/deviations",
        params={"user_id": uid, "date_debut": "2026-06-01", "date_fin": "2026-06-30"},
        headers=cadre_headers,
    )
    assert dev_after_delete.status_code == 200
    assert dev_after_delete.json() == []
