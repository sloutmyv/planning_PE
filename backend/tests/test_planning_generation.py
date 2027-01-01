"""Tests unitaires et d'intégration pour la génération du planning (Bloc 3.2)."""
from datetime import date, time

import httpx
from sqlalchemy import func, select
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
from app.services.planning_generator import (
    compute_cycle_week_and_day,
    is_holiday_for_date,
    map_plan_journalier_to_demi_journee,
)


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_pure_helper_functions() -> None:
    """Vérifie les fonctions pures de demi-journée, calcul de cycle et jours fériés."""
    # 1. map_plan_journalier_to_demi_journee
    assert map_plan_journalier_to_demi_journee(time(7, 0), time(19, 0)) == DemiJournee.jour
    assert map_plan_journalier_to_demi_journee(time(6, 0), time(14, 0)) == DemiJournee.jour
    assert map_plan_journalier_to_demi_journee(time(14, 0), time(22, 0)) == DemiJournee.jour
    assert map_plan_journalier_to_demi_journee(time(19, 0), time(7, 0)) == DemiJournee.nuit
    assert map_plan_journalier_to_demi_journee(time(20, 0), time(4, 0)) == DemiJournee.nuit
    assert map_plan_journalier_to_demi_journee(time(0, 0), time(6, 0)) == DemiJournee.nuit
    assert map_plan_journalier_to_demi_journee(time(17, 0), time(1, 0)) == DemiJournee.nuit

    # 2. compute_cycle_week_and_day : ancre lundi, décalage 1 semaine, ancre milieu de semaine
    # 2026-03-02 est un lundi
    assert compute_cycle_week_and_day(date(2026, 3, 2), date(2026, 3, 2), 2) == (1, 1)
    assert compute_cycle_week_and_day(date(2026, 3, 2), date(2026, 3, 8), 2) == (1, 7)
    assert compute_cycle_week_and_day(date(2026, 3, 2), date(2026, 3, 9), 2) == (2, 1)
    assert compute_cycle_week_and_day(date(2026, 3, 2), date(2026, 3, 16), 2) == (1, 1)

    # Décalage d'une semaine (ancre 2026-03-09 -> la semaine du 16/03 est la semaine 2)
    assert compute_cycle_week_and_day(date(2026, 3, 9), date(2026, 3, 16), 2) == (2, 1)

    # Ancre en milieu de semaine (mercredi 2026-03-04) : même semaine calendaire -> semaine 1
    assert compute_cycle_week_and_day(date(2026, 3, 4), date(2026, 3, 4), 2) == (1, 3)
    assert compute_cycle_week_and_day(date(2026, 3, 4), date(2026, 3, 9), 2) == (2, 1)

    # 3. is_holiday_for_date
    holidays = [
        JourFerie(
            nom="Fête nationale",
            jour=14,
            mois=7,
            date=None,
            type=TypeJourFerie.date_annuel,
        ),
        JourFerie(
            nom="Lundi de Pâques",
            jour=None,
            mois=None,
            date=date(2026, 4, 6),
            type=TypeJourFerie.chome_specifique,
        ),
    ]
    assert is_holiday_for_date(date(2026, 7, 14), holidays) is True
    assert is_holiday_for_date(date(2027, 7, 14), holidays) is True
    assert is_holiday_for_date(date(2026, 4, 6), holidays) is True
    assert is_holiday_for_date(date(2027, 4, 6), holidays) is False
    assert is_holiday_for_date(date(2026, 7, 15), holidays) is False


async def _seed_planning_env(db_session: AsyncSession) -> dict:
    """Construit un environnement complet (2 services, équipes, postes, types, plans, jours fériés)."""
    s1 = Service(code="S_PL1", nom="Service Centrale")
    s2 = Service(code="S_PL2", nom="Service Réseau")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="D_PL1", nom="Exploitation", service_id=s1.id)
    d2 = Departement(code="D_PL2", nom="Distribution", service_id=s2.id)
    db_session.add_all([d1, d2])
    await db_session.flush()

    t1 = Team(nom="Quart Alpha", departement_id=d1.id, ordre=1)
    t1_other = Team(nom="Quart Beta", departement_id=d1.id, ordre=2)
    t2 = Team(nom="Équipe Réseau", departement_id=d2.id, ordre=1)
    db_session.add_all([t1, t1_other, t2])
    await db_session.flush()

    p1 = Poste(nom="Chef de Bloc")
    p2 = Poste(nom="Rondier")
    db_session.add_all([p1, p2])
    await db_session.flush()

    ep1 = EquipePoste(equipe_id=t1.id, poste_id=p1.id, ordre=1)
    ep2 = EquipePoste(equipe_id=t1.id, poste_id=p2.id, ordre=2)
    db_session.add_all([ep1, ep2])
    await db_session.flush()

    st_jt = ShiftType(
        code="JT", nom="Jour travaillé", couleur="#3B82F6", utilisable_dans_roulement=True
    )
    st_nuit = ShiftType(
        code="NUIT", nom="Nuit", couleur="#1E40AF", utilisable_dans_roulement=True
    )
    st_repos = ShiftType(
        code="REPOS", nom="Repos", couleur="#6B7280", utilisable_dans_roulement=True
    )
    st_ferie = ShiftType(
        code="FERIE", nom="Jour férié", couleur="#9CA3AF", utilisable_dans_roulement=False
    )
    db_session.add_all([st_jt, st_nuit, st_repos, st_ferie])
    await db_session.flush()

    pj_jour = PlanRoulementJournalier(
        nom="Poste Jour 07-19",
        type_horaire_id=st_jt.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        service_id=s1.id,
    )
    pj_nuit = PlanRoulementJournalier(
        nom="Poste Nuit 19-07",
        type_horaire_id=st_nuit.id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        service_id=s1.id,
    )
    pj_repos = PlanRoulementJournalier(
        nom="Repos standard",
        type_horaire_id=st_repos.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        service_id=s1.id,
    )
    db_session.add_all([pj_jour, pj_nuit, pj_repos])
    await db_session.flush()

    # Cycle 2 semaines :
    # S1: Lundi=Jour, Mardi=Jour+Nuit (24h/24), Mercredi=Repos
    # S2: Lundi=Nuit, Mardi=Jour
    plan_2w = PlanRoulement(
        nom="Cycle 2 Semaines",
        service_id=s1.id,
        duree_semaines=2,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj_jour.id]},
                    {"jour": 2, "plan_journalier_ids": [pj_jour.id, pj_nuit.id]},
                    {"jour": 3, "plan_journalier_ids": [pj_repos.id]},
                ],
            },
            {
                "semaine": 2,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj_nuit.id]},
                    {"jour": 2, "plan_journalier_ids": [pj_jour.id]},
                ],
            },
        ],
    )
    db_session.add(plan_2w)
    await db_session.flush()

    agent1 = User(
        matricule="AG_P1",
        nom="Alpha",
        prenom="Jean",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent2 = User(
        matricule="AG_P2",
        nom="Beta",
        prenom="Claire",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    db_session.add_all([agent1, agent2])
    await db_session.flush()

    # Jours fériés : 14/07 (annuel global, lié à ep1), 24/09 (annuel service s1, non lié à ep1),
    # et 2026-04-06 Lundi de Pâques (chome_specifique global, non lié à ep1)
    jf_14_07 = JourFerie(
        nom="Fête nationale",
        jour=14,
        mois=7,
        date=None,
        type=TypeJourFerie.date_annuel,
        service_id=None,
    )
    jf_24_09 = JourFerie(
        nom="Citoyenneté",
        jour=24,
        mois=9,
        date=None,
        type=TypeJourFerie.date_annuel,
        service_id=s1.id,
    )
    jf_paques = JourFerie(
        nom="Lundi de Pâques",
        jour=None,
        mois=None,
        date=date(2026, 4, 6),
        type=TypeJourFerie.chome_specifique,
        service_id=None,
    )
    db_session.add_all([jf_14_07, jf_24_09, jf_paques])
    await db_session.flush()

    ep1.appliquer_jours_feries = True
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d2": d2,
        "t1": t1,
        "t1_other": t1_other,
        "t2": t2,
        "p1": p1,
        "p2": p2,
        "ep1": ep1,
        "ep2": ep2,
        "st_jt": st_jt,
        "st_nuit": st_nuit,
        "st_repos": st_repos,
        "st_ferie": st_ferie,
        "pj_jour": pj_jour,
        "pj_nuit": pj_nuit,
        "pj_repos": pj_repos,
        "plan_2w": plan_2w,
        "agent1": agent1,
        "agent2": agent2,
        "jf_14_07": jf_14_07,
        "jf_24_09": jf_24_09,
        "jf_paques": jf_paques,
    }


async def test_cycle_24h_offset_and_dry_run(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Teste le cycle multi-semaines, le décalage par date_debut, 24h/24 et dry_run."""
    env = await _seed_planning_env(db_session)

    # agent1 sur p1 avec ancre lundi 2026-03-02
    # agent2 sur p2 avec ancre décalée d'1 semaine (lundi 2026-03-09)
    # Test sur la semaine du 2026-03-09 au 2026-03-11 :
    # - agent1 (ancre 02/03) est en Semaine 2 : Lundi=NUIT, Mardi=JT (2 créneaux)
    # - agent2 (ancre 09/03) est en Semaine 1 : Lundi=JT, Mardi=JT+NUIT (24h/24), Mercredi=REPOS
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            AffectationAgentPoste(
                user_id=env["agent2"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 9),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    # 1. Dry run -> 0 écriture DB mais compteurs corrects (2 + 4 = 6)
    dry_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": True,
        },
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True
    assert dry_data["generated"] == 6
    assert dry_data["holidays_applied"] == 0
    assert dry_data["skipped_existing"] == 0
    assert dry_data["conflicts"] == []

    db_count = int(
        (await db_session.execute(select(func.count(Assignment.id)))).scalar_one()
    )
    assert db_count == 0

    # 2. Génération réelle
    gen_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": False,
        },
    )
    assert gen_resp.status_code == 200
    assert gen_resp.json()["generated"] == 6

    # Consultation via GET /assignments triée date ASC, nom ASC, prenom ASC, demi_journee ASC
    list_resp = await api_client.get(
        f"/api/v1/planning/assignments?equipe_id={env['t1'].id}",
        headers=admin_auth_headers,
    )
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert list_resp.json()["total"] == 6

    # 2026-03-09 : agent1 (Alpha) -> 19-07 NUIT ; agent2 (Beta) -> 07-19 JT
    assert items[0]["date"] == "2026-03-09"
    assert items[0]["user_id"] == env["agent1"].id
    assert items[0]["demi_journee"] == "19-07"
    assert items[0]["type_horaire_code"] == "NUIT"

    assert items[1]["date"] == "2026-03-09"
    assert items[1]["user_id"] == env["agent2"].id
    assert items[1]["demi_journee"] == "07-19"
    assert items[1]["type_horaire_code"] == "JT"

    # 2026-03-10 : agent2 a les deux demi-journées 07-19 et 19-07 (24h/24)
    a2_mar10 = [
        it for it in items if it["user_id"] == env["agent2"].id and it["date"] == "2026-03-10"
    ]
    assert [(it["demi_journee"], it["type_horaire_code"]) for it in a2_mar10] == [
        ("07-19", "JT"),
        ("19-07", "NUIT"),
    ]


async def test_midweek_anchor_and_departed_agent(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Ancre en milieu de semaine + agent parti après date_depart ignoré."""
    env = await _seed_planning_env(db_session)
    env["agent1"].date_depart = date(2026, 3, 4)

    # Ancre mercredi 2026-03-04 :
    # - 2026-03-04 (mercredi S1 -> REPOS)
    # - 2026-03-09 (lundi S2 -> NUIT, mais agent1 est parti le 04/03 -> ignoré après 04/03)
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 4),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-04",
            "date_fin": "2026-03-10",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["generated"] == 1

    assigns = (await db_session.execute(select(Assignment))).scalars().all()
    assert len(assigns) == 1
    assert assigns[0].date == date(2026, 3, 4)
    assert assigns[0].type_horaire_id == env["st_repos"].id


async def test_holidays_modes_poste_tous_aucun_and_no_shift_no_repos(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Teste les modes jours fériés ('poste', 'tous', 'aucun'), date_annuel, chome_specifique et REPOS."""
    env = await _seed_planning_env(db_session)

    # Plan 1 semaine travaillant tous les jours (Lundi..Mercredi = JT, Jeudi = REPOS, Vendredi..Dimanche = JT)
    plan_jf = PlanRoulement(
        nom="Plan Test JF",
        service_id=env["s1"].id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [env["pj_jour"].id]},
                    {"jour": 2, "plan_journalier_ids": [env["pj_jour"].id]},
                    {"jour": 3, "plan_journalier_ids": [env["pj_jour"].id]},
                    {"jour": 4, "plan_journalier_ids": [env["pj_repos"].id]},
                    {"jour": 5, "plan_journalier_ids": [env["pj_jour"].id]},
                ],
            }
        ],
    )
    db_session.add(plan_jf)
    await db_session.flush()

    # Ajout d'un férié sur un jeudi (REPOS) pour vérifier que REPOS n'est jamais remplacé
    jf_jeudi = JourFerie(
        nom="Jeudi Férié",
        jour=None,
        mois=None,
        date=date(2026, 4, 9),
        type=TypeJourFerie.chome_specifique,
        service_id=env["s1"].id,
    )
    db_session.add(jf_jeudi)
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 4, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_jf.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 4, 6),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    # 1. Mode "aucun" sur 2026-04-06 (Lundi de Pâques) .. 2026-04-10 + 2026-07-14
    r_aucun = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-04-06",
            "date_fin": "2026-04-10",
            "jours_feries_mode": "aucun",
            "dry_run": True,
        },
    )
    assert r_aucun.status_code == 200
    assert r_aucun.json()["holidays_applied"] == 0
    assert r_aucun.json()["generated"] == 5

    # 2. Mode "tous" sur 2026-04-06 .. 2026-04-10 :
    # - 2026-04-06 (lundi) = Lundi de Pâques -> remplacé par FERIE (1)
    # - 2026-04-09 (jeudi) = Jeudi Férié mais REPOS -> NON remplacé !
    r_tous = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-04-06",
            "date_fin": "2026-04-10",
            "jours_feries_mode": "tous",
            "dry_run": False,
        },
    )
    assert r_tous.status_code == 200
    assert r_tous.json()["holidays_applied"] == 1
    assert r_tous.json()["generated"] == 5

    by_date = {
        a.date: a.type_horaire_id
        for a in (await db_session.execute(select(Assignment))).scalars().all()
    }
    assert by_date[date(2026, 4, 6)] == env["st_ferie"].id
    assert by_date[date(2026, 4, 7)] == env["st_jt"].id  # cycle non décalé !
    assert by_date[date(2026, 4, 9)] == env["st_repos"].id  # REPOS non remplacé !

    # 3. Mode "poste" sur 2026-07-13 .. 2026-07-14 (14/07 lié à ep1) et 2026-09-24 (non lié à ep1)
    r_poste_juillet = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-14",
            "jours_feries_mode": "poste",
        },
    )
    assert r_poste_juillet.status_code == 200
    assert r_poste_juillet.json()["holidays_applied"] == 1

    # 2027-09-24 est un vendredi (jour travaillé JT) : comme ep1.appliquer_jours_feries=True,
    # le mode "poste" applique automatiquement tous les jours fériés globaux et du service s1.
    r_poste_sept = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2027-09-24",
            "date_fin": "2027-09-24",
            "jours_feries_mode": "poste",
        },
    )
    assert r_poste_sept.status_code == 200
    assert r_poste_sept.json()["holidays_applied"] == 1

    # Si appliquer_jours_feries est décoché, mode "poste" n'applique aucun jour férié
    env["ep1"].appliquer_jours_feries = False
    await db_session.commit()
    r_poste_sept_off = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2027-09-24",
            "date_fin": "2027-09-24",
            "jours_feries_mode": "poste",
            "dry_run": True,
        },
    )
    assert r_poste_sept_off.status_code == 200
    assert r_poste_sept_off.json()["holidays_applied"] == 0

    # Mode "tous" sur 2027-09-24 avec dry_run=True -> 24/09 (service s1) détecté
    r_tous_sept = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2027-09-24",
            "date_fin": "2027-09-24",
            "jours_feries_mode": "tous",
            "dry_run": True,
        },
    )
    assert r_tous_sept.status_code == 200
    assert r_tous_sept.json()["holidays_applied"] == 1
    assert r_tous_sept.json()["skipped_existing"] == 1


async def test_no_overwrite_existing_and_validation_errors(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Ne jamais écraser un assignment existant + validations dates (422)."""
    env = await _seed_planning_env(db_session)

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Remplacement manuel",
            ),
        ]
    )
    await db_session.commit()

    # Validations 422 : date_fin < date_debut et > 730 jours
    bad_range = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-10",
            "date_fin": "2026-03-01",
        },
    )
    assert bad_range.status_code == 422

    too_long = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-01-01",
            "date_fin": "2028-01-05",
        },
    )
    assert too_long.status_code == 422

    # Génération sur 2026-03-02 .. 2026-03-03 :
    # - 02/03 07-19 déjà présent (manuel) -> skipped_existing = 1 + ALREADY_EXISTS
    # - 03/03 07-19 et 19-07 -> generated = 2
    resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-02",
            "date_fin": "2026-03-03",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["generated"] == 2
    assert body["skipped_existing"] == 1
    assert any(c["code"] == "ALREADY_EXISTS" for c in body["conflicts"])

    # L'assignment manuel d'origine est intact
    kept = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 2),
                Assignment.demi_journee == DemiJournee.jour,
            )
        )
    ).scalar_one()
    assert kept.is_manual is True
    assert kept.override_reason == "Remplacement manuel"
    assert kept.type_horaire_id == env["st_repos"].id
    assert kept.statut == AssignmentStatut.confirme


async def test_planning_rbac_and_assignments_read(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Teste le RBAC écriture (admin, cadre, manager, agent) et lecture GET /assignments."""
    env = await _seed_planning_env(db_session)

    cadre_s1 = User(
        matricule="CAD_S1",
        nom="Cadre",
        prenom="Un",
        role=UserRole.cadre,
        service_id=env["s1"].id,
    )
    cadre_s2 = User(
        matricule="CAD_S2",
        nom="Cadre",
        prenom="Deux",
        role=UserRole.cadre,
        service_id=env["s2"].id,
    )
    mgr_t1 = User(
        matricule="MGR_T1",
        nom="Manager",
        prenom="Un",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1"].id,
    )
    mgr_other = User(
        matricule="MGR_OTHER",
        nom="Manager",
        prenom="Deux",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1_other"].id,
    )
    agent_s1 = User(
        matricule="AG_READ",
        nom="Agent",
        prenom="Lecteur",
        role=UserRole.agent,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1"].id,
    )
    db_session.add_all([cadre_s1, cadre_s2, mgr_t1, mgr_other, agent_s1])
    await db_session.commit()

    payload = {
        "equipe_id": env["t1"].id,
        "date_debut": "2026-03-02",
        "date_fin": "2026-03-03",
        "dry_run": True,
    }

    # Agent -> 403
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=_auth_headers(agent_s1), json=payload
        )
    ).status_code == 403

    # Cadre autre service -> 403 ; cadre même service -> 200
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=_auth_headers(cadre_s2), json=payload
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=_auth_headers(cadre_s1), json=payload
        )
    ).status_code == 200

    # Manager autre équipe -> 403 ; manager de t1 -> 200
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=_auth_headers(mgr_other), json=payload
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=_auth_headers(mgr_t1), json=payload
        )
    ).status_code == 200

    # Manager via team.manager_id (même avec equipe_id=None) -> 200
    mgr_by_team = User(
        matricule="MGR_BY_TEAM",
        nom="Manager",
        prenom="Titulaire",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=None,
    )
    db_session.add(mgr_by_team)
    await db_session.flush()
    env["t1"].manager_id = mgr_by_team.id
    await db_session.commit()
    assert (
        await api_client.post(
            "/api/v1/planning/generate",
            headers=_auth_headers(mgr_by_team),
            json=payload,
        )
    ).status_code == 200

    # Lecture : agent_s1 peut lire son service, mais pas filtrer sur t2 (s2) -> 403
    assert (
        await api_client.get(
            f"/api/v1/planning/assignments?equipe_id={env['t1'].id}",
            headers=_auth_headers(agent_s1),
        )
    ).status_code == 200
    assert (
        await api_client.get(
            f"/api/v1/planning/assignments?equipe_id={env['t2'].id}",
            headers=_auth_headers(agent_s1),
        )
    ).status_code == 403


async def test_duplicate_half_day_and_missing_ferie_shift_type(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Conflit DUPLICATE_HALF_DAY (conserve le premier) et auto-création de FERIE si absent."""
    env = await _seed_planning_env(db_session)

    # Supprimer FERIE pour vérifier qu'il est recréé automatiquement lors de la génération
    await db_session.delete(env["st_ferie"])
    await db_session.flush()

    pj_jour_2 = PlanRoulementJournalier(
        nom="Jour alternatif 08-16",
        type_horaire_id=env["st_nuit"].id,
        heure_debut=time(8, 0),
        heure_fin=time(16, 0),
        service_id=env["s1"].id,
    )
    db_session.add(pj_jour_2)
    await db_session.flush()

    # Lundi & Mardi : 2 créneaux de jour le lundi (DUPLICATE_HALF_DAY), 1 créneau le mardi
    plan_dup = PlanRoulement(
        nom="Plan Doublon Jour",
        service_id=env["s1"].id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [env["pj_jour"].id, pj_jour_2.id]},
                    {"jour": 2, "plan_journalier_ids": [env["pj_jour"].id]},
                ],
            }
        ],
    )
    db_session.add(plan_dup)
    await db_session.flush()

    # Fériés sur lundi 2026-07-13 et mardi 2026-07-14
    jf_13 = JourFerie(
        nom="Veille Fête nat",
        jour=13,
        mois=7,
        date=None,
        type=TypeJourFerie.date_annuel,
        service_id=env["s1"].id,
    )
    db_session.add(jf_13)
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 7, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_dup.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 7, 13),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-14",
            "jours_feries_mode": "tous",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["generated"] == 2
    assert body["holidays_applied"] == 2

    codes = [c["code"] for c in body["conflicts"]]
    assert codes.count("DUPLICATE_HALF_DAY") == 1
    assert "SHIFT_TYPE_FERIE_MISSING" not in codes

    # Le type d'horaire FERIE a été recréé automatiquement et appliqué
    ferie_st = (
        await db_session.execute(select(ShiftType).where(ShiftType.code == "FERIE"))
    ).scalar_one()
    assert ferie_st.est_heure_repos is True
    assert ferie_st.utilisable_dans_roulement is False

    mon_assign = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 7, 13),
            )
        )
    ).scalar_one()
    assert mon_assign.type_horaire_id == ferie_st.id
    assert mon_assign.plan_journalier_id == env["pj_jour"].id


async def test_deletion_guards_agent_and_type_horaire_with_assignment(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Vérifie le blocage 409 CONFLICT_IN_USE et detach-links quand un Assignment existe."""
    env = await _seed_planning_env(db_session)
    st_unused = ShiftType(
        code="ABS_TEST",
        nom="Absence test",
        couleur="#EF4444",
        utilisable_dans_roulement=False,
    )
    db_session.add(st_unused)
    await db_session.flush()

    db_session.add(
        Assignment(
            user_id=env["agent1"].id,
            equipe_id=env["t1"].id,
            poste_id=env["p1"].id,
            date=date(2026, 3, 2),
            demi_journee=DemiJournee.jour,
            type_horaire_id=st_unused.id,
            statut=AssignmentStatut.planifie,
            is_manual=False,
        )
    )
    await db_session.commit()

    # DELETE type_horaire -> 409 CONFLICT_IN_USE avec groupe "assignments"
    del_st = await api_client.delete(
        f"/api/v1/admin/types-horaire/{st_unused.id}",
        headers=admin_auth_headers,
    )
    assert del_st.status_code == 409
    assert del_st.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        link["type"] == "assignments" and link["count"] == 1
        for link in del_st.json()["context"]["links"]
    )

    # DELETE agent -> 409 CONFLICT_IN_USE avec groupe "assignments"
    del_ag = await api_client.delete(
        f"/api/v1/admin/agents/{env['agent1'].id}",
        headers=admin_auth_headers,
    )
    assert del_ag.status_code == 409
    assert del_ag.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        link["type"] == "assignments" and link["count"] == 1
        for link in del_ag.json()["context"]["links"]
    )

    # detach-links agent supprime ses assignments -> puis DELETE agent et DELETE type_horaire OK
    detach_resp = await api_client.post(
        f"/api/v1/admin/agents/{env['agent1'].id}/detach-links",
        headers=admin_auth_headers,
    )
    assert detach_resp.status_code == 200
    assert detach_resp.json()["detached"]["assignments"] == 1

    assert (
        await api_client.delete(
            f"/api/v1/admin/agents/{env['agent1'].id}",
            headers=admin_auth_headers,
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            f"/api/v1/admin/types-horaire/{st_unused.id}",
            headers=admin_auth_headers,
        )
    ).status_code == 204


async def test_regenerate_preserves_past_and_manual_when_conserver_true(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Passé < date_debut intact + conserver_modifications=True préserve les modifs manuelles."""
    env = await _seed_planning_env(db_session)

    # agent1 sur p1 (ancre 2026-03-02 -> S2 du 09 au 11/03 : 09/03 NUIT, 10/03 JT, 11/03 rien)
    # agent2 sur p2 (ancre 2026-03-09 -> S1 du 09 au 11/03 : 09/03 JT, 10/03 JT+NUIT, 11/03 REPOS = 4 créneaux)
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            AffectationAgentPoste(
                user_id=env["agent2"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 9),
                date_fin=None,
            ),
            # Passé < 2026-03-09 (généré et manuel) -> doit rester strictement intact
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 3),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Passé manuel",
            ),
            # Dans la période [2026-03-09, 2026-03-11] :
            # 1. Manuel sur créneau cible (09/03 nuit) -> préservé
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 9),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Congé posé",
            ),
            # 2. Généré sur créneau cible (10/03 jour) -> mis à jour vers st_jt
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            # 3. Généré obsolète hors cible (10/03 nuit) -> supprimé
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 10),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nuit"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            # 4. Manuel obsolète hors cible (11/03 jour) -> préservé
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 11),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Manuel hors cible",
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "conserver_modifications": True,
            "dry_run": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["preserved"] == 2
    assert body["to_update"] == 1
    assert body["to_delete"] == 1
    assert body["to_create"] == 4
    assert body["regenerated"] == 5
    assert body["holidays_applied"] == 0
    assert body["conflicts"] == []

    # Vérifier que les lignes du passé sont strictement intactes
    past_rows = (
        await db_session.execute(
            select(Assignment)
            .where(Assignment.date < date(2026, 3, 9))
            .order_by(Assignment.date.asc())
        )
    ).scalars().all()
    assert len(past_rows) == 2
    assert past_rows[0].date == date(2026, 3, 2)
    assert past_rows[0].type_horaire_id == env["st_jt"].id
    assert past_rows[0].is_manual is False
    assert past_rows[1].date == date(2026, 3, 3)
    assert past_rows[1].is_manual is True
    assert past_rows[1].override_reason == "Passé manuel"
    assert past_rows[1].statut == AssignmentStatut.confirme

    # Vérifier les lignes manuelles préservées dans la période
    kept_target = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 9),
                Assignment.demi_journee == DemiJournee.nuit,
            )
        )
    ).scalar_one()
    assert kept_target.is_manual is True
    assert kept_target.override_reason == "Congé posé"
    assert kept_target.type_horaire_id == env["st_repos"].id

    kept_obsolete = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 11),
                Assignment.demi_journee == DemiJournee.jour,
            )
        )
    ).scalar_one()
    assert kept_obsolete.is_manual is True
    assert kept_obsolete.override_reason == "Manuel hors cible"

    # Vérifier la ligne générée mise à jour
    updated = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 10),
                Assignment.demi_journee == DemiJournee.jour,
            )
        )
    ).scalar_one()
    assert updated.type_horaire_id == env["st_jt"].id
    assert updated.plan_journalier_id == env["pj_jour"].id
    assert updated.is_manual is False
    assert updated.statut == AssignmentStatut.planifie
    assert updated.updated_by is not None

    # Vérifier la suppression de la ligne générée obsolète
    deleted = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 10),
                Assignment.demi_journee == DemiJournee.nuit,
            )
        )
    ).scalar_one_or_none()
    assert deleted is None


async def test_regenerate_overwrites_and_deletes_manual_when_conserver_false(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """conserver_modifications=False écrase les modifs manuelles dans les cibles et supprime celles hors cibles."""
    env = await _seed_planning_env(db_session)

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            # Passé manuel (< date_debut) doit rester intact
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Passé intact",
            ),
            # Modif manuelle présente dans les cibles (09/03 nuit -> st_nuit)
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 9),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="À écraser",
            ),
            # Modif manuelle obsolète hors cibles (10/03 nuit)
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 10),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="À supprimer",
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-10",
            "conserver_modifications": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["preserved"] == 0
    assert body["to_update"] == 1
    assert body["to_delete"] == 1
    assert body["to_create"] == 1
    assert body["regenerated"] == 2

    overwritten = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 9),
                Assignment.demi_journee == DemiJournee.nuit,
            )
        )
    ).scalar_one()
    assert overwritten.is_manual is False
    assert overwritten.statut == AssignmentStatut.planifie
    assert overwritten.override_reason is None
    assert overwritten.type_horaire_id == env["st_nuit"].id

    obsolete = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 10),
                Assignment.demi_journee == DemiJournee.nuit,
            )
        )
    ).scalar_one_or_none()
    assert obsolete is None

    past_manual = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 8),
            )
        )
    ).scalar_one()
    assert past_manual.is_manual is True
    assert past_manual.override_reason == "Passé intact"


async def test_regenerate_dry_run_matches_real_execution_and_holidays(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """dry_run=True ne modifie rien en DB et retourne les mêmes compteurs que dry_run=False."""
    env = await _seed_planning_env(db_session)

    # Ancre lundi 2026-04-06 (Lundi de Pâques) :
    # S1: 06/04=JT (férié -> FERIE), 07/04=JT+NUIT, 08/04=REPOS
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 4, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 4, 6),
                date_fin=None,
            ),
            # 06/04 jour généré -> sera mis à jour en FERIE
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 4, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            # 07/04 jour manuel -> préservé
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 4, 7),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Modif gardée",
            ),
            # 08/04 nuit généré obsolète -> supprimé
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 4, 8),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nuit"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
        ]
    )
    await db_session.commit()

    dry_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-04-06",
            "date_fin": "2026-04-08",
            "conserver_modifications": True,
            "jours_feries_mode": "tous",
            "dry_run": True,
        },
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True

    # Aucune écriture DB après dry_run=True
    rows_after_dry = (
        await db_session.execute(select(Assignment).order_by(Assignment.date.asc()))
    ).scalars().all()
    assert len(rows_after_dry) == 3
    assert rows_after_dry[0].type_horaire_id == env["st_jt"].id
    assert rows_after_dry[1].is_manual is True
    assert rows_after_dry[2].date == date(2026, 4, 8)

    real_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-04-06",
            "date_fin": "2026-04-08",
            "conserver_modifications": True,
            "jours_feries_mode": "tous",
            "dry_run": False,
        },
    )
    assert real_resp.status_code == 200
    real_data = real_resp.json()
    assert real_data["dry_run"] is False

    for field in (
        "to_create",
        "to_update",
        "to_delete",
        "preserved",
        "holidays_applied",
        "regenerated",
        "conflicts",
    ):
        assert dry_data[field] == real_data[field]

    assert real_data["to_update"] == 1
    assert real_data["to_create"] == 2
    assert real_data["to_delete"] == 1
    assert real_data["preserved"] == 1
    assert real_data["holidays_applied"] == 1
    assert real_data["regenerated"] == 3


async def test_regenerate_date_fin_none_and_730_days_validation(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """date_fin=None étend au max(max_existing_ge_start, fin_du_mois) et >730 jours -> 422."""
    env = await _seed_planning_env(db_session)

    # 1. Aucun assignment >= date_debut -> fin du mois de date_debut (2026-03-31)
    r_month = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-10",
            "date_fin": None,
            "dry_run": True,
        },
    )
    assert r_month.status_code == 200
    assert r_month.json()["date_fin"] == "2026-03-31"

    # 2. Avec un assignment existant le 2026-05-15 -> étend jusqu'à 2026-05-15
    db_session.add(
        Assignment(
            user_id=env["agent1"].id,
            equipe_id=env["t1"].id,
            poste_id=env["p1"].id,
            date=date(2026, 5, 15),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            statut=AssignmentStatut.planifie,
            is_manual=False,
        )
    )
    await db_session.commit()

    r_ext = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-10",
            "date_fin": None,
            "dry_run": True,
        },
    )
    assert r_ext.status_code == 200
    assert r_ext.json()["date_fin"] == "2026-05-15"

    # 3. Validations 422 explicites (date_fin < date_debut et > 730 jours)
    assert (
        await api_client.post(
            "/api/v1/planning/regenerate",
            headers=admin_auth_headers,
            json={
                "equipe_id": env["t1"].id,
                "date_debut": "2026-03-10",
                "date_fin": "2026-03-01",
            },
        )
    ).status_code == 422

    assert (
        await api_client.post(
            "/api/v1/planning/regenerate",
            headers=admin_auth_headers,
            json={
                "equipe_id": env["t1"].id,
                "date_debut": "2026-01-01",
                "date_fin": "2028-01-05",
            },
        )
    ).status_code == 422

    # 4. Dépassement 730 jours déclenché via date_fin=None + assignment lointain -> 422
    db_session.add(
        Assignment(
            user_id=env["agent1"].id,
            equipe_id=env["t1"].id,
            poste_id=env["p1"].id,
            date=date(2028, 4, 1),
            demi_journee=DemiJournee.jour,
            type_horaire_id=env["st_jt"].id,
            statut=AssignmentStatut.planifie,
            is_manual=False,
        )
    )
    await db_session.commit()

    r_too_far = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-10",
            "date_fin": None,
            "dry_run": True,
        },
    )
    assert r_too_far.status_code == 422


async def test_regenerate_other_team_assignment_conflict(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Créneau du même agent sur une autre équipe (ou equipe_id=None) -> conflit OTHER_TEAM_ASSIGNMENT sans 500."""
    env = await _seed_planning_env(db_session)

    # Ancre 2026-03-02 : 02/03=JT, 03/03=JT+NUIT (3 cibles)
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            # Créneau sur t1_other le 02/03 jour
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1_other"].id,
                poste_id=env["p2"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Prêt autre équipe",
            ),
            # Créneau sans équipe (equipe_id=None) le 03/03 nuit
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=None,
                poste_id=None,
                date=date(2026, 3, 3),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
            ),
        ]
    )
    await db_session.commit()

    resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-02",
            "date_fin": "2026-03-03",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["to_create"] == 1
    assert body["regenerated"] == 1
    other_conflicts = [
        c for c in body["conflicts"] if c["code"] == "OTHER_TEAM_ASSIGNMENT"
    ]
    assert len(other_conflicts) == 2
    assert any(
        f"{env['agent1'].prenom} {env['agent1'].nom}" in c["detail"]
        and env["t1_other"].nom in c["detail"]
        and "#" not in c["detail"]
        for c in other_conflicts
    )
    assert any(
        f"{env['agent1'].prenom} {env['agent1'].nom}" in c["detail"]
        and "aucune équipe" in c["detail"]
        and "#" not in c["detail"]
        for c in other_conflicts
    )

    # La ligne de l'autre équipe est intacte
    other_assign = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 2),
                Assignment.demi_journee == DemiJournee.jour,
            )
        )
    ).scalar_one()
    assert other_assign.equipe_id == env["t1_other"].id
    assert other_assign.override_reason == "Prêt autre équipe"


async def test_regenerate_rbac_403_and_permissions(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """RBAC sur POST /api/v1/planning/regenerate : agent et cadre/manager hors périmètre -> 403."""
    env = await _seed_planning_env(db_session)

    cadre_s1 = User(
        matricule="CAD_REG_S1",
        nom="Cadre",
        prenom="S1",
        role=UserRole.cadre,
        service_id=env["s1"].id,
    )
    cadre_s2 = User(
        matricule="CAD_REG_S2",
        nom="Cadre",
        prenom="S2",
        role=UserRole.cadre,
        service_id=env["s2"].id,
    )
    mgr_t1 = User(
        matricule="MGR_REG_T1",
        nom="Manager",
        prenom="T1",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1"].id,
    )
    mgr_other = User(
        matricule="MGR_REG_OTHER",
        nom="Manager",
        prenom="Other",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1_other"].id,
    )
    agent_s1 = User(
        matricule="AG_REG_S1",
        nom="Agent",
        prenom="S1",
        role=UserRole.agent,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
        equipe_id=env["t1"].id,
    )
    db_session.add_all([cadre_s1, cadre_s2, mgr_t1, mgr_other, agent_s1])
    await db_session.commit()

    payload = {
        "equipe_id": env["t1"].id,
        "date_debut": "2026-03-02",
        "date_fin": "2026-03-03",
        "dry_run": True,
    }

    assert (
        await api_client.post(
            "/api/v1/planning/regenerate", headers=_auth_headers(agent_s1), json=payload
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/planning/regenerate", headers=_auth_headers(cadre_s2), json=payload
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/planning/regenerate", headers=_auth_headers(mgr_other), json=payload
        )
    ).status_code == 403

    assert (
        await api_client.post(
            "/api/v1/planning/regenerate", headers=_auth_headers(cadre_s1), json=payload
        )
    ).status_code == 200
    assert (
        await api_client.post(
            "/api/v1/planning/regenerate", headers=_auth_headers(mgr_t1), json=payload
        )
    ).status_code == 200

    assert (
        await api_client.post(
            "/api/v1/planning/regenerate",
            headers=admin_auth_headers,
            json={**payload, "equipe_id": 999999},
        )
    ).status_code == 404


async def test_multi_team_generate_dry_run_and_real(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /generate multi-équipes : dry_run=True puis False, totaux agrégés et per_team."""
    env = await _seed_planning_env(db_session)

    ep_other = EquipePoste(equipe_id=env["t1_other"].id, poste_id=env["p2"].id, ordre=1)
    db_session.add(ep_other)
    await db_session.flush()

    # t1 : agent1 sur p1 (ancre 2026-03-02 -> S2 du 09 au 11/03 : 09/03 NUIT, 10/03 JT = 2)
    # t1_other : agent2 sur p2 (ancre 2026-03-09 -> S1 du 09 au 11/03 : 09/03 JT, 10/03 JT+NUIT, 11/03 REPOS = 4)
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_poste_id=env["ep1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_poste_id=env["ep1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            AffectationAgentPoste(
                user_id=env["agent2"].id,
                equipe_poste_id=ep_other.id,
                equipe_id=env["t1_other"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_poste_id=ep_other.id,
                equipe_id=env["t1_other"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 9),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    dry_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id, env["t1_other"].id, env["t1"].id],
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": True,
        },
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["equipe_id"] is None
    assert dry_data["equipe_ids"] == [env["t1"].id, env["t1_other"].id]
    assert dry_data["dry_run"] is True
    assert dry_data["generated"] == 6
    assert dry_data["holidays_applied"] == 0
    assert dry_data["skipped_existing"] == 0
    assert dry_data["conflicts"] == []
    assert dry_data["per_team"] == [
        {
            "equipe_id": env["t1"].id,
            "equipe_nom": env["t1"].nom,
            "generated": 2,
            "holidays_applied": 0,
            "skipped_existing": 0,
            "conflicts_count": 0,
        },
        {
            "equipe_id": env["t1_other"].id,
            "equipe_nom": env["t1_other"].nom,
            "generated": 4,
            "holidays_applied": 0,
            "skipped_existing": 0,
            "conflicts_count": 0,
        },
    ]

    db_count_after_dry = int(
        (await db_session.execute(select(func.count(Assignment.id)))).scalar_one()
    )
    assert db_count_after_dry == 0

    real_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id, env["t1_other"].id],
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": False,
        },
    )
    assert real_resp.status_code == 200
    real_data = real_resp.json()
    assert real_data["dry_run"] is False
    assert real_data["equipe_id"] is None
    assert real_data["equipe_ids"] == [env["t1"].id, env["t1_other"].id]
    assert real_data["generated"] == 6
    assert real_data["per_team"] == dry_data["per_team"]

    t1_count = int(
        (
            await db_session.execute(
                select(func.count(Assignment.id)).where(
                    Assignment.equipe_id == env["t1"].id
                )
            )
        ).scalar_one()
    )
    t_other_count = int(
        (
            await db_session.execute(
                select(func.count(Assignment.id)).where(
                    Assignment.equipe_id == env["t1_other"].id
                )
            )
        ).scalar_one()
    )
    assert t1_count == 2
    assert t_other_count == 4


async def test_multi_team_regenerate_reverse_order_agent_transfer(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /regenerate multi-équipes dans l'ordre inverse d'une mutation team1 -> team2."""
    env = await _seed_planning_env(db_session)
    team1 = env["t1"]
    team2 = env["t1_other"]

    ep_t2 = EquipePoste(equipe_id=team2.id, poste_id=env["p2"].id, ordre=1)
    db_session.add(ep_t2)
    await db_session.flush()

    # agent1 muté de team1 vers team2 le 2026-03-09 :
    # - team1 : affectation terminée le 2026-03-08 ; créneaux passés (< 09/03) + obsolètes (>= 09/03)
    # - team2 : nouvelle affectation à partir du 2026-03-09 (ancre 09/03 -> S1 : 09/03 JT, 10/03 JT+NUIT, 11/03 REPOS = 4)
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_poste_id=env["ep1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=date(2026, 3, 8),
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_poste_id=env["ep1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_poste_id=ep_t2.id,
                equipe_id=team2.id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 9),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_poste_id=ep_t2.id,
                equipe_id=team2.id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 3, 9),
                date_fin=None,
            ),
            # Passé < 2026-03-09 sur team1 -> doit rester strictement intact
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 3),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_repos"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
                override_reason="Passé team1",
            ),
            # Obsolètes sur team1 (>= 2026-03-09), en collision directe avec les nouveaux créneaux team2
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 9),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=team1.id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 10),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=env["st_nuit"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
        ]
    )
    await db_session.commit()

    payload = {
        "equipe_ids": [team2.id, team1.id],
        "date_debut": "2026-03-09",
        "date_fin": "2026-03-11",
        "conserver_modifications": True,
    }

    dry_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={**payload, "dry_run": True},
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True
    assert dry_data["equipe_id"] is None
    assert dry_data["equipe_ids"] == [team2.id, team1.id]
    assert dry_data["conflicts"] == []

    # Aucune modification en DB après dry_run=True
    rows_after_dry = (await db_session.execute(select(Assignment))).scalars().all()
    assert len(rows_after_dry) == 4
    assert all(r.equipe_id == team1.id for r in rows_after_dry)

    real_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={**payload, "dry_run": False},
    )
    assert real_resp.status_code == 200
    real_data = real_resp.json()
    assert real_data["dry_run"] is False

    for field in (
        "equipe_id",
        "equipe_ids",
        "date_fin",
        "to_create",
        "to_update",
        "to_delete",
        "preserved",
        "holidays_applied",
        "regenerated",
        "conflicts",
        "per_team",
    ):
        assert dry_data[field] == real_data[field]

    assert real_data["to_create"] == 4
    assert real_data["to_delete"] == 2
    assert real_data["to_update"] == 0
    assert real_data["preserved"] == 0
    assert real_data["regenerated"] == 4
    assert real_data["per_team"] == [
        {
            "equipe_id": team2.id,
            "equipe_nom": team2.nom,
            "date_fin": "2026-03-11",
            "to_create": 4,
            "to_update": 0,
            "to_delete": 0,
            "preserved": 0,
            "holidays_applied": 0,
            "regenerated": 4,
            "conflicts_count": 0,
        },
        {
            "equipe_id": team1.id,
            "equipe_nom": team1.nom,
            "date_fin": "2026-03-11",
            "to_create": 0,
            "to_update": 0,
            "to_delete": 2,
            "preserved": 0,
            "holidays_applied": 0,
            "regenerated": 0,
            "conflicts_count": 0,
        },
    ]

    # Passé < 2026-03-09 intact sur team1
    past_team1 = (
        await db_session.execute(
            select(Assignment)
            .where(Assignment.date < date(2026, 3, 9))
            .order_by(Assignment.date.asc())
        )
    ).scalars().all()
    assert len(past_team1) == 2
    assert all(r.equipe_id == team1.id for r in past_team1)
    assert past_team1[1].override_reason == "Passé team1"

    # >= 2026-03-09 : plus aucun créneau sur team1, 4 créneaux créés sur team2
    future_rows = (
        await db_session.execute(
            select(Assignment)
            .where(Assignment.date >= date(2026, 3, 9))
            .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
        )
    ).scalars().all()
    assert len(future_rows) == 4
    assert all(r.equipe_id == team2.id for r in future_rows)


async def test_multi_team_validation_errors_422(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Validation 422 si equipe_ids=[], ni equipe_id ni equipe_ids, ou equipe_id hors equipe_ids."""
    env = await _seed_planning_env(db_session)

    for endpoint, base_payload in (
        ("/api/v1/planning/generate", {"date_debut": "2026-03-09", "date_fin": "2026-03-11"}),
        ("/api/v1/planning/regenerate", {"date_debut": "2026-03-09", "date_fin": "2026-03-11"}),
    ):
        assert (
            await api_client.post(
                endpoint,
                headers=admin_auth_headers,
                json={**base_payload, "equipe_ids": []},
            )
        ).status_code == 422

        assert (
            await api_client.post(
                endpoint,
                headers=admin_auth_headers,
                json=base_payload,
            )
        ).status_code == 422

        assert (
            await api_client.post(
                endpoint,
                headers=admin_auth_headers,
                json={
                    **base_payload,
                    "equipe_id": env["t1"].id,
                    "equipe_ids": [env["t1_other"].id],
                },
            )
        ).status_code == 422


async def test_multi_team_atomic_rbac_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """RBAC 403 atomique : une équipe autorisée + une équipe d'un autre service -> 0 écriture DB."""
    env = await _seed_planning_env(db_session)

    cadre_s1 = User(
        matricule="CAD_MULTI_S1",
        nom="Cadre",
        prenom="Multi",
        role=UserRole.cadre,
        service_id=env["s1"].id,
    )
    db_session.add(cadre_s1)

    # t1 a un agent et un plan actifs -> générerait sans contrôle RBAC atomique
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    # t1 (s1, autorisé) + t2 (s2, interdit) -> 403 et 0 ligne écrite
    gen_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=_auth_headers(cadre_s1),
        json={
            "equipe_ids": [env["t1"].id, env["t2"].id],
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": False,
        },
    )
    assert gen_resp.status_code == 403

    regen_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=_auth_headers(cadre_s1),
        json={
            "equipe_ids": [env["t1"].id, env["t2"].id],
            "date_debut": "2026-03-09",
            "date_fin": "2026-03-11",
            "dry_run": False,
        },
    )
    assert regen_resp.status_code == 403

    db_count = int(
        (await db_session.execute(select(func.count(Assignment.id)))).scalar_one()
    )
    assert db_count == 0


async def test_regenerate_preserves_and_replaces_manual_multi_slot_split(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """regenerate_planning préserve un fractionnement manuel si conserver=True et le remplace par 1 ligne sinon."""
    env = await _seed_planning_env(db_session)
    st_rc = ShiftType(
        code="RC", nom="Repos compensateur", couleur="#10B981", utilisable_dans_roulement=False
    )
    db_session.add(st_rc)
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 1),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 3, 2),
                date_fin=None,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(12, 0),
                statut=AssignmentStatut.planifie,
                is_manual=True,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 3, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_rc.id,
                heure_debut=time(12, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.planifie,
                is_manual=True,
            ),
        ]
    )
    await db_session.commit()

    # 1. conserver_modifications=True -> préserve les 2 segments manuels
    keep_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-02",
            "date_fin": "2026-03-02",
            "conserver_modifications": True,
        },
    )
    assert keep_resp.status_code == 200
    keep_body = keep_resp.json()
    assert keep_body["preserved"] == 2
    assert keep_body["to_update"] == 0
    assert keep_body["to_delete"] == 0
    assert keep_body["to_create"] == 0

    kept_rows = (
        await db_session.execute(
            select(Assignment)
            .where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 2),
            )
            .order_by(Assignment.heure_debut.asc())
        )
    ).scalars().all()
    assert [
        (r.type_horaire_id, r.heure_debut, r.heure_fin, r.is_manual) for r in kept_rows
    ] == [
        (env["st_jt"].id, time(7, 0), time(12, 0), True),
        (st_rc.id, time(12, 0), time(19, 0), True),
    ]

    # 2. conserver_modifications=False -> remplace les 2 segments par 1 ligne auto
    replace_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-03-02",
            "date_fin": "2026-03-02",
            "conserver_modifications": False,
        },
    )
    assert replace_resp.status_code == 200
    replace_body = replace_resp.json()
    assert replace_body["preserved"] == 0
    assert replace_body["to_update"] == 1
    assert replace_body["to_delete"] == 1
    assert replace_body["regenerated"] == 1

    replaced_rows = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent1"].id,
                Assignment.date == date(2026, 3, 2),
            )
        )
    ).scalars().all()
    assert len(replaced_rows) == 1
    assert replaced_rows[0].type_horaire_id == env["st_jt"].id
    assert replaced_rows[0].heure_debut == time(7, 0)
    assert replaced_rows[0].heure_fin == time(19, 0)
    assert replaced_rows[0].is_manual is False


async def test_generate_and_regenerate_vacant_placeholder_multi_postes(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Poste Vacant sur 2 postes d'une équipe génère PV (ou VACANT) sur les 2 postes sans conflit."""
    env = await _seed_planning_env(db_session)
    vacant = await seed_vacant_agent(db_session)

    # Marquer REPOS avec est_heure_repos=True et ajouter PV et VACANT
    env["st_repos"].est_heure_repos = True
    st_pv = ShiftType(
        code="PV",
        nom="Poste vacant",
        couleur="#E5E7EB",
        utilisable_dans_roulement=False,
        est_heure_repos=True,
    )
    st_vacant = ShiftType(
        code="VACANT",
        nom="Vacant fallback",
        couleur="#D1D5DB",
        utilisable_dans_roulement=False,
        est_heure_repos=True,
    )
    db_session.add_all([st_pv, st_vacant])
    await db_session.flush()

    # Plan semaine 1 : Lundi=Jour, Mardi=Jour+Nuit, Mercredi=Repos
    # Affecter Poste Vacant à p1 et p2 sur t1 (allow_multi_poste=True)
    # 2026-07-14 est un mardi (férié 14/07 lié à ep1) : doit rester PV et non FERIE !
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 7, 1),
                date_fin=None,
                allow_multi_poste=True,
            ),
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 7, 1),
                date_fin=None,
                allow_multi_poste=True,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 7, 13),
                date_fin=None,
            ),
            AffectationPlanPoste(
                plan_roulement_id=env["plan_2w"].id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep2"].id,
                poste_id=env["p2"].id,
                date_debut=date(2026, 7, 13),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    # 1. Génération du 2026-07-13 (lundi) au 2026-07-15 (mercredi) : 4 créneaux par poste = 8
    gen_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-15",
            "jours_feries_mode": "poste",
        },
    )
    assert gen_resp.status_code == 200
    gen_body = gen_resp.json()
    assert gen_body["generated"] == 8
    assert gen_body["holidays_applied"] == 0
    assert gen_body["conflicts"] == []

    rows_p1 = (
        await db_session.execute(
            select(Assignment)
            .where(
                Assignment.user_id == vacant.id,
                Assignment.poste_id == env["p1"].id,
            )
            .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
        )
    ).scalars().all()
    rows_p2 = (
        await db_session.execute(
            select(Assignment)
            .where(
                Assignment.user_id == vacant.id,
                Assignment.poste_id == env["p2"].id,
            )
            .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
        )
    ).scalars().all()
    assert len(rows_p1) == 4
    assert len(rows_p2) == 4
    assert [r.type_horaire_id for r in rows_p1] == [
        st_pv.id,
        st_pv.id,
        st_pv.id,
        st_pv.id,
    ]
    assert [r.type_horaire_id for r in rows_p2] == [
        st_pv.id,
        st_pv.id,
        st_pv.id,
        st_pv.id,
    ]

    # 2. Régénération idempotente sans conflit OTHER_TEAM_ASSIGNMENT
    regen_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-15",
        },
    )
    assert regen_resp.status_code == 200
    regen_body = regen_resp.json()
    assert regen_body["to_update"] == 8
    assert regen_body["to_create"] == 0
    assert regen_body["to_delete"] == 0
    assert regen_body["conflicts"] == []

    # 3. Fallback sur VACANT si PV est absent
    await db_session.execute(
        Assignment.__table__.delete().where(Assignment.user_id == vacant.id)
    )
    await db_session.delete(st_pv)
    await db_session.commit()

    gen_fallback = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-15",
        },
    )
    assert gen_fallback.status_code == 200
    assert gen_fallback.json()["generated"] == 8
    assert gen_fallback.json()["conflicts"] == []
    fallback_rows = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == vacant.id,
                Assignment.date == date(2026, 7, 13),
            )
        )
    ).scalars().all()
    assert len(fallback_rows) == 2
    assert all(r.type_horaire_id == st_vacant.id for r in fallback_rows)


async def test_duplicate_poste_same_team_isolation_generation_and_view(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Deux instances du même poste dans une équipe restent isolées (affectations, génération, vue)."""
    env = await _seed_planning_env(db_session)
    vacant = await seed_vacant_agent(db_session)
    st_pv = ShiftType(
        code="PV",
        nom="Poste Vacant",
        couleur="#E5E7EB",
        utilisable_dans_roulement=False,
        est_heure_repos=True,
    )
    db_session.add(st_pv)
    await db_session.commit()

    # Attacher une 2e instance du poste p1 à l'équipe t1 (ep1 existe déjà à ordre=1)
    r_dup_ep = await api_client.post(
        f"/api/v1/admin/equipes/{env['t1'].id}/postes",
        headers=admin_auth_headers,
        json={"poste_id": env["p1"].id, "ordre": 20, "appliquer_jours_feries": False},
    )
    assert r_dup_ep.status_code == 201
    ep1_b_id = r_dup_ep.json()["id"]
    assert ep1_b_id != env["ep1"].id

    # L'endpoint legacy /postes/{poste_id} refuse de deviner l'instance -> 409 AMBIGUOUS_POSTE
    r_amb = await api_client.put(
        f"/api/v1/admin/equipes/{env['t1'].id}/postes/{env['p1'].id}",
        headers=admin_auth_headers,
        json={"ordre": 99},
    )
    assert r_amb.status_code == 409
    assert r_amb.json()["code"] == "AMBIGUOUS_POSTE"

    # Affecter Poste Vacant sur ep1 ET sur ep1_b (même poste_id !) + un plan chacun
    r_ag1 = await api_client.post(
        f"/api/v1/admin/equipes/{env['t1'].id}/equipe-postes/{env['ep1'].id}/agents",
        headers=admin_auth_headers,
        json={"user_id": vacant.id, "date_debut": "2026-07-01"},
    )
    assert r_ag1.status_code == 201
    r_ag2 = await api_client.post(
        f"/api/v1/admin/equipes/{env['t1'].id}/equipe-postes/{ep1_b_id}/agents",
        headers=admin_auth_headers,
        json={"user_id": vacant.id, "date_debut": "2026-07-01"},
    )
    assert r_ag2.status_code == 201

    # Chevauchement sur la même instance ep1 -> 409
    r_overlap = await api_client.post(
        f"/api/v1/admin/equipes/{env['t1'].id}/equipe-postes/{env['ep1'].id}/agents",
        headers=admin_auth_headers,
        json={"user_id": env["agent1"].id, "date_debut": "2026-07-05"},
    )
    assert r_overlap.status_code == 409

    # Plans indépendants via /admin/affectations/plan-poste avec equipe_poste_id
    r_pl1 = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": env["plan_2w"].id,
            "equipe_id": env["t1"].id,
            "equipe_poste_id": env["ep1"].id,
            "date_debut": "2026-07-13",
        },
    )
    assert r_pl1.status_code == 201
    r_pl2 = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": env["plan_2w"].id,
            "equipe_id": env["t1"].id,
            "equipe_poste_id": ep1_b_id,
            "date_debut": "2026-07-13",
        },
    )
    assert r_pl2.status_code == 201

    # Générer le planning : les deux instances génèrent leurs créneaux sans collision
    r_gen = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-07-13",
            "date_fin": "2026-07-15",
        },
    )
    assert r_gen.status_code == 200
    assert r_gen.json()["generated"] == 8
    assert r_gen.json()["conflicts"] == []

    vacant_assignments = (
        (
            await db_session.execute(
                select(Assignment)
                .where(Assignment.user_id == vacant.id)
                .order_by(Assignment.equipe_poste_id.asc(), Assignment.date.asc(), Assignment.demi_journee.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(vacant_assignments) == 8
    by_ep: dict[int | None, list[int]] = {}
    for a in vacant_assignments:
        by_ep.setdefault(a.equipe_poste_id, []).append(a.type_horaire_id)
    assert set(by_ep.keys()) == {env["ep1"].id, ep1_b_id}
    assert by_ep[env["ep1"].id] == [st_pv.id, st_pv.id, st_pv.id, st_pv.id]
    assert by_ep[ep1_b_id] == [st_pv.id, st_pv.id, st_pv.id, st_pv.id]

    # La vue planning renvoie 2 lignes distinctes triées par EquipePoste.ordre
    r_grid = await api_client.get(
        "/api/v1/planning/departement",
        headers=admin_auth_headers,
        params={
            "period": "custom",
            "start_date": "2026-07-13",
            "end_date": "2026-07-15",
            "service_id": env["s1"].id,
            "equipe_id": env["t1"].id,
        },
    )
    assert r_grid.status_code == 200
    rows = r_grid.json()["rows"]
    assert len(rows) == 2
    assert [(r["equipe_poste_id"], r["poste_id"], r["poste_ordre"]) for r in rows] == [
        (env["ep1"].id, env["p1"].id, 1),
        (ep1_b_id, env["p1"].id, 20),
    ]


async def test_generate_and_regenerate_vacant_placeholder_covers_all_plan_types(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Poste Vacant remplace tous les créneaux présents dans le plan par défaut (JT, AD, AS, NS, REPOS) en PV, et laisse vides les jours sans roulement."""
    env = await _seed_planning_env(db_session)
    vacant = await seed_vacant_agent(db_session)

    env["st_repos"].categorie = "repos"
    env["st_repos"].est_heure_repos = True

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
        couleur="#F59E0B",
        utilisable_dans_roulement=True,
        categorie="astreinte",
    )
    st_ns = ShiftType(
        code="NS",
        nom="Nuit supplémentaire",
        couleur="#D1D5DB",
        utilisable_dans_roulement=True,
        categorie="astreinte",
    )
    st_pv = ShiftType(
        code="PV",
        nom="Poste vacant",
        couleur="#E5E7EB",
        utilisable_dans_roulement=False,
        categorie="repos",
    )
    db_session.add_all([st_ad, st_as, st_ns, st_pv])
    await db_session.flush()

    pj_ad = PlanRoulementJournalier(
        nom="AD01",
        type_horaire_id=st_ad.id,
        heure_debut=time(16, 15),
        heure_fin=time(7, 45),
        service_id=env["s1"].id,
    )
    pj_as = PlanRoulementJournalier(
        nom="AS01",
        type_horaire_id=st_as.id,
        heure_debut=time(18, 45),
        heure_fin=time(7, 0),
        service_id=env["s1"].id,
    )
    pj_ns = PlanRoulementJournalier(
        nom="NS01",
        type_horaire_id=st_ns.id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        service_id=env["s1"].id,
    )
    db_session.add_all([pj_ad, pj_as, pj_ns])
    await db_session.flush()

    plan_ast = PlanRoulement(
        nom="Cycle Astreintes Vacant",
        service_id=env["s1"].id,
        duree_semaines=1,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [env["pj_jour"].id, pj_ad.id]},
                    {"jour": 2, "plan_journalier_ids": [env["pj_jour"].id, pj_as.id]},
                    {"jour": 3, "plan_journalier_ids": [pj_ns.id]},
                    {"jour": 4, "plan_journalier_ids": [env["pj_repos"].id]},
                    {"jour": 5, "plan_journalier_ids": []},
                ],
            }
        ],
    )
    db_session.add(plan_ast)
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 8, 1),
                date_fin=None,
                allow_multi_poste=True,
            ),
            AffectationPlanPoste(
                plan_roulement_id=plan_ast.id,
                equipe_id=env["t1"].id,
                equipe_poste_id=env["ep1"].id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 8, 3),
                date_fin=None,
            ),
        ]
    )
    await db_session.commit()

    # 1. Génération du lundi 2026-08-03 au vendredi 2026-08-07 (6 créneaux ; vendredi vide)
    gen_resp = await api_client.post(
        "/api/v1/planning/generate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-08-03",
            "date_fin": "2026-08-07",
            "jours_feries_mode": "poste",
        },
    )
    assert gen_resp.status_code == 200
    gen_body = gen_resp.json()
    assert gen_body["generated"] == 6
    assert gen_body["conflicts"] == []

    rows = (
        (
            await db_session.execute(
                select(Assignment)
                .where(
                    Assignment.user_id == vacant.id,
                    Assignment.equipe_poste_id == env["ep1"].id,
                )
                .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 6
    assert [
        (r.date, r.demi_journee, r.type_horaire_id, r.plan_journalier_id, r.heure_debut, r.heure_fin)
        for r in rows
    ] == [
        (date(2026, 8, 3), DemiJournee.jour, st_pv.id, env["pj_jour"].id, time(7, 0), time(19, 0)),
        (date(2026, 8, 3), DemiJournee.nuit, st_pv.id, pj_ad.id, time(16, 15), time(7, 45)),
        (date(2026, 8, 4), DemiJournee.jour, st_pv.id, env["pj_jour"].id, time(7, 0), time(19, 0)),
        (date(2026, 8, 4), DemiJournee.nuit, st_pv.id, pj_as.id, time(18, 45), time(7, 0)),
        (date(2026, 8, 5), DemiJournee.nuit, st_pv.id, pj_ns.id, time(19, 0), time(7, 0)),
        (date(2026, 8, 6), DemiJournee.jour, st_pv.id, env["pj_repos"].id, time(7, 0), time(19, 0)),
    ]

    # 2. Simuler des créneaux auto-générés existants restés en AD / AS / NS / REPOS et régénérer
    rows[1].type_horaire_id = st_ad.id
    rows[3].type_horaire_id = st_as.id
    rows[4].type_horaire_id = st_ns.id
    rows[5].type_horaire_id = env["st_repos"].id
    await db_session.commit()

    regen_resp = await api_client.post(
        "/api/v1/planning/regenerate",
        headers=admin_auth_headers,
        json={
            "equipe_id": env["t1"].id,
            "date_debut": "2026-08-03",
            "date_fin": "2026-08-07",
            "jours_feries_mode": "poste",
        },
    )
    assert regen_resp.status_code == 200
    regen_body = regen_resp.json()
    assert regen_body["to_update"] == 6
    assert regen_body["to_create"] == 0
    assert regen_body["to_delete"] == 0
    assert regen_body["conflicts"] == []

    refreshed = (
        (
            await db_session.execute(
                select(Assignment)
                .where(
                    Assignment.user_id == vacant.id,
                    Assignment.equipe_poste_id == env["ep1"].id,
                )
                .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
            )
        )
        .scalars()
        .all()
    )
    assert [r.type_horaire_id for r in refreshed] == [
        st_pv.id,
        st_pv.id,
        st_pv.id,
        st_pv.id,
        st_pv.id,
        st_pv.id,
    ]


async def test_clear_planning_multi_dry_run_preserve_manual_and_rbac(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """POST /planning/clear supporte multi-équipes, dry_run, préservation manuelle, validations et RBAC."""
    env = await _seed_planning_env(db_session)

    agent_s2 = User(
        matricule="AG_S2_CLR",
        nom="Sud",
        prenom="Luc",
        role=UserRole.agent,
        service_id=env["s2"].id,
        departement_id=env["t2"].departement_id,
        equipe_id=env["t2"].id,
    )
    cadre_s2 = User(
        matricule="CAD_S2_CLR",
        nom="Cadre",
        prenom="S2",
        role=UserRole.cadre,
        service_id=env["s2"].id,
    )
    db_session.add_all([agent_s2, cadre_s2])
    await db_session.flush()

    db_session.add_all(
        [
            # t1 dans la période : 1 auto + 1 manuel
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 9, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 9, 11),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.confirme,
                is_manual=True,
            ),
            # t1 hors période : doit toujours rester intact
            Assignment(
                user_id=env["agent1"].id,
                equipe_id=env["t1"].id,
                poste_id=env["p1"].id,
                date=date(2026, 10, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
            # t2 dans la période : 1 auto
            Assignment(
                user_id=agent_s2.id,
                equipe_id=env["t2"].id,
                date=date(2026, 9, 12),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                statut=AssignmentStatut.planifie,
                is_manual=False,
            ),
        ]
    )
    await db_session.commit()

    # Validations 422
    r_bad_order = await api_client.post(
        "/api/v1/planning/clear",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id],
            "date_debut": "2026-09-20",
            "date_fin": "2026-09-10",
        },
    )
    assert r_bad_order.status_code == 422

    r_too_long = await api_client.post(
        "/api/v1/planning/clear",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id],
            "date_debut": "2026-01-01",
            "date_fin": "2028-02-01",
        },
    )
    assert r_too_long.status_code == 422

    # RBAC 403 : agent et cadre hors périmètre
    r_agent = await api_client.post(
        "/api/v1/planning/clear",
        headers=_auth_headers(env["agent1"]),
        json={
            "equipe_ids": [env["t1"].id],
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-30",
        },
    )
    assert r_agent.status_code == 403

    r_cadre_cross = await api_client.post(
        "/api/v1/planning/clear",
        headers=_auth_headers(cadre_s2),
        json={
            "equipe_ids": [env["t1"].id],
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-30",
        },
    )
    assert r_cadre_cross.status_code == 403

    # 1. dry_run=True avec conserver_modifications=True
    r_preview = await api_client.post(
        "/api/v1/planning/clear",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id, env["t2"].id],
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-30",
            "conserver_modifications": True,
            "dry_run": True,
        },
    )
    assert r_preview.status_code == 200
    preview = r_preview.json()
    assert preview["equipe_id"] is None
    assert preview["equipe_ids"] == [env["t1"].id, env["t2"].id]
    assert preview["deleted"] == 2
    assert preview["preserved"] == 1
    assert preview["per_team"] == [
        {"equipe_id": env["t1"].id, "equipe_nom": env["t1"].nom, "deleted": 1, "preserved": 1},
        {"equipe_id": env["t2"].id, "equipe_nom": env["t2"].nom, "deleted": 1, "preserved": 0},
    ]
    assert int((await db_session.execute(select(func.count(Assignment.id)))).scalar_one()) == 4

    # 2. dry_run=False avec conserver_modifications=True -> supprime les 2 auto, garde manuel et hors-période
    r_apply_keep = await api_client.post(
        "/api/v1/planning/clear",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id, env["t2"].id],
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-30",
            "conserver_modifications": True,
            "dry_run": False,
        },
    )
    assert r_apply_keep.status_code == 200
    assert r_apply_keep.json()["deleted"] == 2
    assert r_apply_keep.json()["preserved"] == 1
    remaining = (
        await db_session.execute(select(Assignment).order_by(Assignment.date.asc()))
    ).scalars().all()
    assert [(a.date, a.is_manual) for a in remaining] == [
        (date(2026, 9, 11), True),
        (date(2026, 10, 5), False),
    ]

    # 3. dry_run=False avec conserver_modifications=False -> supprime le manuel dans la période, garde hors-période
    r_apply_all = await api_client.post(
        "/api/v1/planning/clear",
        headers=admin_auth_headers,
        json={
            "equipe_ids": [env["t1"].id],
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-30",
            "conserver_modifications": False,
            "dry_run": False,
        },
    )
    assert r_apply_all.status_code == 200
    assert r_apply_all.json()["deleted"] == 1
    assert r_apply_all.json()["preserved"] == 0
    final_rows = (await db_session.execute(select(Assignment))).scalars().all()
    assert [a.date for a in final_rows] == [date(2026, 10, 5)]


async def test_second_manager_in_team_managers_has_full_team_rbac(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Un 2e manager (team_managers uniquement, sans team.manager_id ni equipe_id) peut gérer l'équipe."""
    from app.models.team import TeamManager

    env = await _seed_planning_env(db_session)
    team = env["t1"]
    svc = env["s1"]
    dept = env["d1"]
    other_team = env["t1_other"]

    mgr_primary = User(
        matricule="RBAC_MM1",
        nom="Primary",
        prenom="Paul",
        role=UserRole.manager,
        service_id=svc.id,
        departement_id=dept.id,
    )
    mgr_second = User(
        matricule="RBAC_MM2",
        nom="Second",
        prenom="Sarah",
        role=UserRole.manager,
        service_id=svc.id,
        departement_id=dept.id,
        equipe_id=other_team.id,
    )
    mgr_outsider = User(
        matricule="RBAC_MM3",
        nom="Outsider",
        prenom="Marc",
        role=UserRole.manager,
        service_id=svc.id,
        departement_id=dept.id,
    )
    agent = User(
        matricule="RBAC_AG1",
        nom="Agent",
        prenom="Leo",
        role=UserRole.agent,
        service_id=svc.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    db_session.add_all([mgr_primary, mgr_second, mgr_outsider, agent])
    await db_session.flush()

    team.manager_id = mgr_primary.id
    db_session.add_all(
        [
            TeamManager(team_id=team.id, user_id=mgr_primary.id),
            TeamManager(team_id=team.id, user_id=mgr_second.id),
            AffectationAgentPoste(
                user_id=agent.id,
                equipe_poste_id=env["ep1"].id,
                equipe_id=team.id,
                poste_id=env["p1"].id,
                date_debut=date(2026, 6, 1),
            ),
        ]
    )
    await db_session.commit()

    second_headers = _auth_headers(mgr_second)
    outsider_headers = _auth_headers(mgr_outsider)

    # 1. planning/meta -> can_edit=True pour agent de team
    meta_resp = await api_client.get(
        "/api/v1/planning/meta", headers=second_headers
    )
    assert meta_resp.status_code == 200
    meta_agent = next(
        a for a in meta_resp.json()["agents"] if a["id"] == agent.id
    )
    assert meta_agent["can_edit"] is True

    # 2. planning/departement -> can_edit=True pour mgr_second, False pour mgr_outsider
    grid_second = await api_client.get(
        "/api/v1/planning/departement",
        headers=second_headers,
        params={"period": "1w", "date": "2026-06-08", "equipe_id": team.id},
    )
    assert grid_second.status_code == 200, grid_second.text
    row_second = next(
        r for r in grid_second.json()["rows"] if r["user_id"] == agent.id
    )
    assert row_second["can_edit"] is True

    grid_outsider = await api_client.get(
        "/api/v1/planning/departement",
        headers=outsider_headers,
        params={"period": "1w", "date": "2026-06-08", "equipe_id": team.id},
    )
    assert grid_outsider.status_code == 200, grid_outsider.text
    row_outsider = next(
        r for r in grid_outsider.json()["rows"] if r["user_id"] == agent.id
    )
    assert row_outsider["can_edit"] is False

    # 3. planning/generate -> 200 pour mgr_second, 403 pour mgr_outsider
    gen_payload = {
        "equipe_id": team.id,
        "date_debut": "2026-06-08",
        "date_fin": "2026-06-14",
        "dry_run": True,
    }
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=second_headers, json=gen_payload
        )
    ).status_code == 200
    assert (
        await api_client.post(
            "/api/v1/planning/generate", headers=outsider_headers, json=gen_payload
        )
    ).status_code == 403

    # 4. POST /assignments -> 201 pour mgr_second, 403 pour mgr_outsider
    assign_payload = {
        "user_id": agent.id,
        "equipe_id": team.id,
        "date": "2026-06-08",
        "demi_journee": "07-19",
        "type_horaire_id": env["st_jt"].id,
    }
    r_assign_ok = await api_client.post(
        "/api/v1/assignments", headers=second_headers, json=assign_payload
    )
    assert r_assign_ok.status_code == 201, r_assign_ok.text
    assert (
        await api_client.post(
            "/api/v1/assignments", headers=outsider_headers, json=assign_payload
        )
    ).status_code == 403

    # 5. GET /suivi/heures -> 200 pour mgr_second sur team, 403 pour mgr_outsider
    suivi_params = {
        "start_date": "2026-06-01",
        "end_date": "2026-06-30",
        "equipe_id": team.id,
    }
    assert (
        await api_client.get(
            "/api/v1/suivi/heures", headers=second_headers, params=suivi_params
        )
    ).status_code == 200
    assert (
        await api_client.get(
            "/api/v1/suivi/heures", headers=outsider_headers, params=suivi_params
        )
    ).status_code == 403

