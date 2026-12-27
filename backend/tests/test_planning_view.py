"""Tests unitaires et d'intégration pour la vue grille planning (Bloc 4.1)."""
from datetime import date, time

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentPoste,
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    EquipePoste,
    JourFerie,
    PlanRoulementJournalier,
    Poste,
    Service,
    ShiftType,
    Team,
    TypeJourFerie,
    User,
    UserRole,
)
from app.services.planning_view import can_user_edit_team, compute_period_bounds


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_compute_period_bounds() -> None:
    """Vérifie le calcul des bornes de période 1j, 1w, 1m et 3m (dont passage d'année)."""
    # 1j
    assert compute_period_bounds(date(2026, 4, 15), "1j") == (
        date(2026, 4, 15),
        date(2026, 4, 15),
    )

    # 1w : mercredi 2026-04-15 -> lundi 2026-04-13 .. dimanche 2026-04-19
    assert compute_period_bounds(date(2026, 4, 15), "1w") == (
        date(2026, 4, 13),
        date(2026, 4, 19),
    )
    # 1w sur un lundi et un dimanche avec changement d'année
    assert compute_period_bounds(date(2025, 12, 31), "1w") == (
        date(2025, 12, 29),
        date(2026, 1, 4),
    )

    # 1m : mois calendaire complet contenant reference_date
    assert compute_period_bounds(date(2026, 1, 26), "1m") == (
        date(2026, 1, 1),
        date(2026, 1, 31),
    )
    assert compute_period_bounds(date(2026, 4, 15), "1m") == (
        date(2026, 4, 1),
        date(2026, 4, 30),
    )
    assert compute_period_bounds(date(2026, 2, 10), "1m") == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )
    assert compute_period_bounds(date(2024, 2, 10), "1m") == (
        date(2024, 2, 1),
        date(2024, 2, 29),
    )
    assert compute_period_bounds(date(2026, 1, 5), "1m") == (
        date(2026, 1, 1),
        date(2026, 1, 31),
    )

    # 3m : 3 mois calendaires complets à partir du mois de reference_date
    assert compute_period_bounds(date(2026, 1, 26), "3m") == (
        date(2026, 1, 1),
        date(2026, 3, 31),
    )
    assert compute_period_bounds(date(2026, 11, 15), "3m") == (
        date(2026, 11, 1),
        date(2027, 1, 31),
    )
    assert compute_period_bounds(date(2026, 12, 5), "3m") == (
        date(2026, 12, 1),
        date(2027, 2, 28),
    )
    assert compute_period_bounds(date(2024, 2, 10), "3m") == (
        date(2024, 2, 1),
        date(2024, 4, 30),
    )
    assert compute_period_bounds(date(2023, 12, 15), "3m") == (
        date(2023, 12, 1),
        date(2024, 2, 29),
    )

    # 1y : année calendaire complète
    assert compute_period_bounds(date(2026, 6, 15), "1y") == (
        date(2026, 1, 1),
        date(2026, 12, 31),
    )
    assert compute_period_bounds(date(2024, 2, 10), "1y") == (
        date(2024, 1, 1),
        date(2024, 12, 31),
    )

    with pytest.raises(ValueError):
        compute_period_bounds(date(2026, 4, 15), "6m")


async def _seed_view_env(db_session: AsyncSession) -> dict:
    """Construit un jeu de données complet multi-services/départements/équipes/postes."""
    s1 = Service(code="S_A", nom="Centrale Alpha")
    s2 = Service(code="S_B", nom="Réseau Beta")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1_b = Departement(code="D1B", nom="Maintenance", service_id=s1.id, ordre=20)
    d1_a = Departement(code="D1A", nom="Conduite", service_id=s1.id, ordre=10)
    d2 = Departement(code="D2", nom="Distribution", service_id=s2.id, ordre=10)
    db_session.add_all([d1_b, d1_a, d2])
    await db_session.flush()

    # Manager dédié pour t1_b via team.manager_id
    mgr_other = User(
        matricule="MGR_B",
        nom="Chef",
        prenom="Beta",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1_a.id,
    )
    db_session.add(mgr_other)
    await db_session.flush()

    t1_b = Team(
        nom="Quart B",
        departement_id=d1_a.id,
        ordre=2,
        couleur="#10B981",
        manager_id=mgr_other.id,
    )
    t1_a = Team(nom="Quart A", departement_id=d1_a.id, ordre=1, couleur="#3B82F6")
    t1_maint = Team(nom="Mécanique", departement_id=d1_b.id, ordre=1, couleur="#F59E0B")
    t2 = Team(nom="Équipe Sud", departement_id=d2.id, ordre=1, couleur="#EF4444")
    db_session.add_all([t1_b, t1_a, t1_maint, t2])
    await db_session.flush()

    p_chef = Poste(nom="Chef de Bloc")
    p_rondier = Poste(nom="Rondier")
    p_hors = Poste(nom="Renfort")
    p_s2 = Poste(nom="Chef Réseau")
    db_session.add_all([p_chef, p_rondier, p_hors, p_s2])
    await db_session.flush()

    ep_a1 = EquipePoste(equipe_id=t1_a.id, poste_id=p_chef.id, ordre=1)
    ep_a2 = EquipePoste(equipe_id=t1_a.id, poste_id=p_rondier.id, ordre=2)
    ep_dep = EquipePoste(equipe_id=t1_a.id, poste_id=p_rondier.id, ordre=3)
    ep_s2 = EquipePoste(equipe_id=t2.id, poste_id=p_s2.id, ordre=1)
    db_session.add_all([ep_a1, ep_a2, ep_dep, ep_s2])
    await db_session.flush()

    st_jt = ShiftType(
        code="JT", nom="Jour travaillé", couleur="#2563EB", utilisable_dans_roulement=True
    )
    st_nt = ShiftType(
        code="NT", nom="Nuit travaillée", couleur="#1E293B", utilisable_dans_roulement=True
    )
    st_cp = ShiftType(
        code="CP", nom="Congé payé", couleur="#22C55E", utilisable_dans_roulement=False
    )
    db_session.add_all([st_jt, st_nt, st_cp])
    await db_session.flush()

    admin = User(matricule="ADM1", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="CAD1",
        nom="Cadre",
        prenom="Alpha",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1_a.id,
    )
    mgr_a = User(
        matricule="MGR1",
        nom="Manager",
        prenom="Alpha",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1_a.id,
        equipe_id=t1_a.id,
    )
    agent_a1 = User(
        matricule="AG_A1",
        nom="Zola",
        prenom="Emile",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_a.id,
        equipe_id=t1_a.id,
    )
    agent_a2 = User(
        matricule="AG_A2",
        nom="Balzac",
        prenom="Honoré",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_a.id,
        equipe_id=t1_a.id,
    )
    agent_a3_assign_only = User(
        matricule="AG_A3",
        nom="Camus",
        prenom="Albert",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_a.id,
        equipe_id=t1_a.id,
    )
    agent_departed = User(
        matricule="AG_DEP",
        nom="Parti",
        prenom="Ancien",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_a.id,
        equipe_id=t1_a.id,
        date_depart=date(2026, 3, 15),
    )
    agent_fallback = User(
        matricule="AG_FB",
        nom="Fallback",
        prenom="Actif",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_b.id,
        equipe_id=t1_maint.id,
    )
    agent_fallback_inactive = User(
        matricule="AG_FB_OFF",
        nom="Fallback",
        prenom="Inactif",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1_b.id,
        equipe_id=t1_maint.id,
        is_active=False,
    )
    agent_no_service = User(
        matricule="AG_NOSVC",
        nom="Orphelin",
        prenom="SansService",
        role=UserRole.agent,
        service_id=None,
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
    db_session.add_all(
        [
            admin,
            cadre_s1,
            mgr_a,
            agent_a1,
            agent_a2,
            agent_a3_assign_only,
            agent_departed,
            agent_fallback,
            agent_fallback_inactive,
            agent_no_service,
            agent_s2,
        ]
    )
    await db_session.flush()

    # Affectations sur Quart A pour avril 2026 :
    # - agent_a1 (Zola) sur Chef de Bloc (ordre 1)
    # - agent_a2 (Balzac) sur Rondier (ordre 2)
    # - agent_departed sur Rondier (parti le 2026-03-15 -> exclu pour avril 2026)
    # - agent_a3_assign_only uniquement présent via Assignment (poste p_hors absent d'EquipePoste)
    aff_a1 = AffectationAgentPoste(
        user_id=agent_a1.id,
        equipe_poste_id=ep_a1.id,
        poste_id=p_chef.id,
        equipe_id=t1_a.id,
        date_debut=date(2026, 4, 1),
        date_fin=date(2026, 4, 30),
    )
    aff_a2 = AffectationAgentPoste(
        user_id=agent_a2.id,
        equipe_poste_id=ep_a2.id,
        poste_id=p_rondier.id,
        equipe_id=t1_a.id,
        date_debut=date(2026, 4, 1),
        date_fin=None,
    )
    aff_dep = AffectationAgentPoste(
        user_id=agent_departed.id,
        equipe_poste_id=ep_dep.id,
        poste_id=p_rondier.id,
        equipe_id=t1_a.id,
        date_debut=date(2026, 1, 1),
        date_fin=None,
    )
    aff_s2 = AffectationAgentPoste(
        user_id=agent_s2.id,
        equipe_poste_id=ep_s2.id,
        poste_id=p_s2.id,
        equipe_id=t2.id,
        date_debut=date(2026, 4, 1),
        date_fin=None,
    )
    db_session.add_all([aff_a1, aff_a2, aff_dep, aff_s2])
    await db_session.flush()

    # Assignments en avril 2026 (plus un en mars hors période 1m avril)
    asg_a1_nuit = Assignment(
        user_id=agent_a1.id,
        equipe_id=t1_a.id,
        poste_id=p_chef.id,
        date=date(2026, 4, 2),
        demi_journee=DemiJournee.nuit,
        type_horaire_id=st_nt.id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        statut=AssignmentStatut.planifie,
        is_manual=False,
    )
    asg_a1_jour = Assignment(
        user_id=agent_a1.id,
        equipe_id=t1_a.id,
        poste_id=p_chef.id,
        date=date(2026, 4, 2),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        statut=AssignmentStatut.confirme,
        is_manual=True,
        override_reason="Remplacement",
    )
    asg_a1_cp = Assignment(
        user_id=agent_a1.id,
        equipe_id=t1_a.id,
        poste_id=p_chef.id,
        date=date(2026, 4, 5),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_cp.id,
        statut=AssignmentStatut.planifie,
        is_manual=True,
    )
    asg_a1_march = Assignment(
        user_id=agent_a1.id,
        equipe_id=t1_a.id,
        poste_id=p_chef.id,
        date=date(2026, 3, 31),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
    )
    asg_a3 = Assignment(
        user_id=agent_a3_assign_only.id,
        equipe_id=t1_a.id,
        poste_id=p_hors.id,
        date=date(2026, 4, 3),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
    )
    asg_s2 = Assignment(
        user_id=agent_s2.id,
        equipe_id=t2.id,
        poste_id=p_s2.id,
        date=date(2026, 4, 3),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
    )
    db_session.add_all([asg_a1_nuit, asg_a1_jour, asg_a1_cp, asg_a1_march, asg_a3, asg_s2])
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1_a": d1_a,
        "d1_b": d1_b,
        "d2": d2,
        "t1_a": t1_a,
        "t1_b": t1_b,
        "t1_maint": t1_maint,
        "t2": t2,
        "p_chef": p_chef,
        "p_rondier": p_rondier,
        "p_hors": p_hors,
        "p_s2": p_s2,
        "st_jt": st_jt,
        "st_nt": st_nt,
        "st_cp": st_cp,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "mgr_a": mgr_a,
        "mgr_other": mgr_other,
        "agent_a1": agent_a1,
        "agent_a2": agent_a2,
        "agent_a3": agent_a3_assign_only,
        "agent_departed": agent_departed,
        "agent_fallback": agent_fallback,
        "agent_no_service": agent_no_service,
        "agent_s2": agent_s2,
    }


@pytest.mark.asyncio
async def test_planning_meta_scoping_and_auth(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie GET /api/v1/planning/meta : 401, admin multi-services, cloisonnement non-admin."""
    env = await _seed_view_env(db_session)

    # 1. Non authentifié -> 401
    unauth = await api_client.get("/api/v1/planning/meta")
    assert unauth.status_code == 401

    # 2. Admin voit tous les services, départements, équipes, postes et shift_types triés
    res_admin = await api_client.get(
        "/api/v1/planning/meta", headers=_auth_headers(env["admin"])
    )
    assert res_admin.status_code == 200
    meta_admin = res_admin.json()
    assert [s["code"] for s in meta_admin["services"]] == ["S_A", "S_B"]
    assert [d["code"] for d in meta_admin["departements"]] == ["D1A", "D1B", "D2"]
    assert len(meta_admin["equipes"]) == 4
    assert [p["nom"] for p in meta_admin["postes"]] == [
        "Chef Réseau",
        "Chef de Bloc",
        "Renfort",
        "Rondier",
    ]
    assert [st["code"] for st in meta_admin["shift_types"]] == ["CP", "JT", "NT"]
    assert meta_admin["default_service_id"] == env["s1"].id
    assert meta_admin["default_departement_id"] is None
    admin_agent_ids = {a["id"] for a in meta_admin["agents"]}
    assert env["agent_a1"].id in admin_agent_ids
    assert env["agent_s2"].id in admin_agent_ids
    assert env["agent_departed"].id not in admin_agent_ids
    assert all(a["can_edit"] is True for a in meta_admin["agents"])

    # 3. Cadre / Manager / Agent ne voient que leur service et les postes de ses équipes
    for role_key in ("cadre_s1", "mgr_a", "agent_a1"):
        res_user = await api_client.get(
            "/api/v1/planning/meta", headers=_auth_headers(env[role_key])
        )
        assert res_user.status_code == 200
        meta_user = res_user.json()
        assert [s["id"] for s in meta_user["services"]] == [env["s1"].id]
        assert [d["id"] for d in meta_user["departements"]] == [
            env["d1_a"].id,
            env["d1_b"].id,
        ]
        assert all(eq["service_id"] == env["s1"].id for eq in meta_user["equipes"])
        assert [p["nom"] for p in meta_user["postes"]] == ["Chef de Bloc", "Rondier"]
        assert [st["code"] for st in meta_user["shift_types"]] == ["CP", "JT", "NT"]
        assert meta_user["default_service_id"] == env["s1"].id
        assert meta_user["default_departement_id"] == env["d1_a"].id
        assert all(a["service_id"] == env["s1"].id for a in meta_user["agents"])
        by_id = {a["id"]: a for a in meta_user["agents"]}
        assert env["agent_s2"].id not in by_id
        assert env["agent_departed"].id not in by_id
        if role_key == "cadre_s1":
            assert by_id[env["agent_a1"].id]["can_edit"] is True
            assert by_id[env["agent_fallback"].id]["can_edit"] is True
        elif role_key == "mgr_a":
            assert by_id[env["agent_a1"].id]["can_edit"] is True
            assert by_id[env["agent_fallback"].id]["can_edit"] is False
        else:
            assert all(a["can_edit"] is False for a in meta_user["agents"])

    # 4. Utilisateur sans service_id -> listes vides sauf shift_types
    res_nosvc = await api_client.get(
        "/api/v1/planning/meta", headers=_auth_headers(env["agent_no_service"])
    )
    assert res_nosvc.status_code == 200
    meta_nosvc = res_nosvc.json()
    assert meta_nosvc["services"] == []
    assert meta_nosvc["departements"] == []
    assert meta_nosvc["equipes"] == []
    assert meta_nosvc["postes"] == []
    assert meta_nosvc["agents"] == []
    assert [st["code"] for st in meta_nosvc["shift_types"]] == ["CP", "JT", "NT"]
    assert meta_nosvc["default_service_id"] is None
    assert meta_nosvc["default_departement_id"] is None


@pytest.mark.asyncio
async def test_planning_grid_ordering_inclusion_and_departure(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le tri, l'inclusion (affectation, assignment, fallback) et le filtrage départ."""
    env = await _seed_view_env(db_session)

    res = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-16", "period": "1m", "service_id": env["s1"].id},
        headers=_auth_headers(env["admin"]),
    )
    assert res.status_code == 200
    grid = res.json()
    assert grid["period"] == "1m"
    assert grid["reference_date"] == "2026-04-16"
    assert grid["period_start"] == "2026-04-01"
    assert grid["period_end"] == "2026-04-30"
    assert grid["service"] == {"id": env["s1"].id, "code": "S_A", "nom": "Centrale Alpha"}
    assert grid["departement"] is None
    assert [(d["user_id"], d["date"], d["regle"]) for d in grid["deviations"]] == [
        (env["agent_a1"].id, "2026-04-02", "DUREE_JOUR_MAX"),
        (env["agent_a1"].id, "2026-04-02", "REPOS_MIN"),
    ]

    rows = grid["rows"]
    # Quart A (d1_a, ordre 1) :
    #   1. agent_a1 (Zola) : poste Chef de Bloc (poste_ordre=1)
    #   2. agent_a2 (Balzac) : poste Rondier (poste_ordre=2)
    #   3. agent_a3 (Camus) : via Assignment uniquement, poste Renfort absent d'EquipePoste (poste_ordre=None -> trié en 999999)
    #   (agent_departed parti le 15/03/2026 -> exclu)
    # Mécanique (d1_b, ordre 20) :
    #   4. agent_fallback : fallback User.equipe_id (poste_id=None), agent_fallback_inactive exclu
    assert [(r["user_id"], r["poste_id"], r["poste_ordre"]) for r in rows] == [
        (env["agent_a1"].id, env["p_chef"].id, 1),
        (env["agent_a2"].id, env["p_rondier"].id, 2),
        (env["agent_a3"].id, env["p_hors"].id, None),
        (env["agent_fallback"].id, None, None),
    ]

    # agent_a1 regroupe ses 3 créneaux d'avril (hors mars) triés par (date ASC, demi_journee ASC)
    a1_assigns = rows[0]["assignments"]
    assert [
        (a["date"], a["demi_journee"], a["type_horaire_code"]) for a in a1_assigns
    ] == [
        ("2026-04-02", "07-19", "JT"),
        ("2026-04-02", "19-07", "NT"),
        ("2026-04-05", "07-19", "CP"),
    ]
    assert a1_assigns[0]["is_manual"] is True
    assert a1_assigns[0]["override_reason"] == "Remplacement"
    assert a1_assigns[0]["statut"] == "confirme"
    assert rows[1]["assignments"] == []
    assert rows[3]["assignments"] == []


@pytest.mark.asyncio
async def test_planning_grid_filters(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie les filtres departement_id, equipe_id, poste_id, type_horaire_id et périodes."""
    env = await _seed_view_env(db_session)
    headers = _auth_headers(env["admin"])

    # Filtre departement_id
    res_dept = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-10", "period": "1m", "departement_id": env["d1_a"].id},
        headers=headers,
    )
    assert res_dept.status_code == 200
    grid_dept = res_dept.json()
    assert grid_dept["service"]["id"] == env["s1"].id
    assert grid_dept["departement"]["id"] == env["d1_a"].id
    assert [r["user_id"] for r in grid_dept["rows"]] == [
        env["agent_a1"].id,
        env["agent_a2"].id,
        env["agent_a3"].id,
    ]

    # Filtre equipe_id
    res_eq = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-10", "period": "1m", "equipe_id": env["t2"].id},
        headers=headers,
    )
    assert res_eq.status_code == 200
    grid_eq = res_eq.json()
    assert grid_eq["service"]["id"] == env["s2"].id
    assert grid_eq["departement"]["id"] == env["d2"].id
    assert [r["user_id"] for r in grid_eq["rows"]] == [env["agent_s2"].id]

    # Filtre poste_id
    res_poste = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "date": "2026-04-10",
            "period": "1m",
            "service_id": env["s1"].id,
            "poste_id": env["p_rondier"].id,
        },
        headers=headers,
    )
    assert res_poste.status_code == 200
    assert [r["user_id"] for r in res_poste.json()["rows"]] == [env["agent_a2"].id]

    # Filtre type_horaire_id=CP : ne garde que la ligne d'agent_a1 mais avec TOUS ses assignments
    res_st = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "date": "2026-04-16",
            "period": "1m",
            "service_id": env["s1"].id,
            "type_horaire_id": env["st_cp"].id,
        },
        headers=headers,
    )
    assert res_st.status_code == 200
    st_rows = res_st.json()["rows"]
    assert len(st_rows) == 1
    assert st_rows[0]["user_id"] == env["agent_a1"].id
    assert [a["type_horaire_code"] for a in st_rows[0]["assignments"]] == [
        "JT",
        "NT",
        "CP",
    ]

    # Période 3m sur 2026-03-10 (2026-03-01 .. 2026-05-31) : inclut le 2026-03-31 ET ceux d'avril
    res_3m = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "date": "2026-03-10",
            "period": "3m",
            "equipe_id": env["t1_a"].id,
        },
        headers=headers,
    )
    assert res_3m.status_code == 200
    grid_3m = res_3m.json()
    assert grid_3m["period_start"] == "2026-03-01"
    assert grid_3m["period_end"] == "2026-05-31"
    assert [a["date"] for a in grid_3m["rows"][0]["assignments"]] == [
        "2026-03-31",
        "2026-04-02",
        "2026-04-02",
        "2026-04-05",
    ]


@pytest.mark.asyncio
async def test_planning_grid_can_edit_and_service_isolation(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie can_edit pour les 4 rôles et le cloisonnement 403 SERVICE_ACCESS_DENIED."""
    env = await _seed_view_env(db_session)

    # Vérification unitaire de can_user_edit_team
    assert can_user_edit_team(env["admin"], env["t1_a"], env["s1"].id) is True
    assert can_user_edit_team(env["admin"], env["t2"], env["s2"].id) is True
    assert can_user_edit_team(env["cadre_s1"], env["t1_a"], env["s1"].id) is True
    assert can_user_edit_team(env["cadre_s1"], env["t2"], env["s2"].id) is False
    assert can_user_edit_team(env["mgr_a"], env["t1_a"], env["s1"].id) is True
    assert can_user_edit_team(env["mgr_a"], env["t1_b"], env["s1"].id) is False
    assert can_user_edit_team(env["mgr_other"], env["t1_b"], env["s1"].id) is True
    assert can_user_edit_team(env["agent_a1"], env["t1_a"], env["s1"].id) is False

    # Vérification API can_edit selon le rôle
    for role_key, expected_can_edit in (
        ("admin", True),
        ("cadre_s1", True),
        ("mgr_a", True),
        ("mgr_other", False),
        ("agent_a1", False),
    ):
        res = await api_client.get(
            "/api/v1/planning/departement",
            params={"date": "2026-04-10", "period": "1m", "equipe_id": env["t1_a"].id},
            headers=_auth_headers(env[role_key]),
        )
        assert res.status_code == 200
        rows = res.json()["rows"]
        assert len(rows) > 0
        assert all(r["can_edit"] is expected_can_edit for r in rows)

    # Cloisonnement strict 403 SERVICE_ACCESS_DENIED sur service_id, departement_id, equipe_id d'un autre service
    for role_key in ("cadre_s1", "mgr_a", "agent_a1", "agent_no_service"):
        headers = _auth_headers(env[role_key])
        for param_name, param_val in (
            ("service_id", env["s2"].id),
            ("departement_id", env["d2"].id),
            ("equipe_id", env["t2"].id),
        ):
            res_forbidden = await api_client.get(
                "/api/v1/planning/departement",
                params={"date": "2026-04-10", "period": "1m", param_name: param_val},
                headers=headers,
            )
            assert res_forbidden.status_code == 403
            assert res_forbidden.json()["code"] == "SERVICE_ACCESS_DENIED"

    # Ressources inexistantes -> 404
    for param_name in ("service_id", "departement_id", "equipe_id"):
        res_not_found = await api_client.get(
            "/api/v1/planning/departement",
            params={param_name: 999999},
            headers=_auth_headers(env["admin"]),
        )
        assert res_not_found.status_code == 404
        assert res_not_found.json()["code"] == "NOT_FOUND"

    # Non-admin sans service_id -> grille vide (200)
    res_empty = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-10", "period": "1m"},
        headers=_auth_headers(env["agent_no_service"]),
    )
    assert res_empty.status_code == 200
    assert res_empty.json()["rows"] == []
    assert res_empty.json()["deviations"] == []
    assert res_empty.json()["holidays"] == []


@pytest.mark.asyncio
async def test_planning_grid_holidays_and_multi_slot_ordering(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le développement des jours fériés (annuels, spécifiques, 29/02) et le tri multi-créneaux."""
    env = await _seed_view_env(db_session)
    headers = _auth_headers(env["admin"])

    db_session.add_all(
        [
            JourFerie(
                nom="Fête du Travail",
                jour=1,
                mois=5,
                date=None,
                type=TypeJourFerie.date_annuel,
                service_id=None,
            ),
            JourFerie(
                nom="Fête du Travail",
                jour=1,
                mois=5,
                date=None,
                type=TypeJourFerie.date_annuel,
                service_id=env["s1"].id,
            ),
            JourFerie(
                nom="Lundi de Pâques",
                jour=None,
                mois=None,
                date=date(2026, 4, 6),
                type=TypeJourFerie.chome_specifique,
                service_id=env["s1"].id,
            ),
            JourFerie(
                nom="Férié S2 uniquement",
                jour=None,
                mois=None,
                date=date(2026, 4, 14),
                type=TypeJourFerie.chome_specifique,
                service_id=env["s2"].id,
            ),
            JourFerie(
                nom="Jour bissextile",
                jour=29,
                mois=2,
                date=None,
                type=TypeJourFerie.date_annuel,
                service_id=None,
            ),
            # Multi-créneaux le 2026-04-06 (après-midi puis matin ajoutés dans le désordre)
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                poste_id=env["p_chef"].id,
                date=date(2026, 4, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
                heure_debut=time(12, 0),
                heure_fin=time(19, 0),
                is_manual=True,
            ),
            Assignment(
                user_id=env["agent_a1"].id,
                equipe_id=env["t1_a"].id,
                poste_id=env["p_chef"].id,
                date=date(2026, 4, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
                heure_debut=time(7, 0),
                heure_fin=time(12, 0),
                is_manual=True,
            ),
        ]
    )
    await db_session.commit()

    # 1. Avril 2026 complet (01/04..30/04) sur s1 : inclut 06/04 (s1), exclut 14/04 (s2) et 01/05
    res_s1 = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-16", "period": "1m", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_s1.status_code == 200
    grid_s1 = res_s1.json()
    assert grid_s1["holidays"] == [
        {"date": "2026-04-06", "nom": "Lundi de Pâques"},
    ]

    # 1b. Période 3m (01/04..30/06) sur s1 : inclut 06/04 (s1) et 01/05 (dédupliqué global + s1), exclut 14/04 (s2)
    res_s1_3m = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-16", "period": "3m", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_s1_3m.status_code == 200
    assert res_s1_3m.json()["holidays"] == [
        {"date": "2026-04-06", "nom": "Lundi de Pâques"},
        {"date": "2026-05-01", "nom": "Fête du Travail"},
    ]

    a1_apr6 = [
        a for a in grid_s1["rows"][0]["assignments"] if a["date"] == "2026-04-06"
    ]
    assert [(a["heure_debut"], a["type_horaire_code"]) for a in a1_apr6] == [
        ("07:00:00", "JT"),
        ("12:00:00", "CP"),
    ]

    # 2. 29/02 : skip propre en 2026 (non bissextile) et présent en 2024 (bissextile)
    res_2026 = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-02-20", "period": "1m", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_2026.status_code == 200
    assert res_2026.json()["holidays"] == []

    res_2024 = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2024-02-20", "period": "1m", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_2024.status_code == 200
    assert res_2024.json()["holidays"] == [
        {"date": "2024-02-29", "nom": "Jour bissextile"}
    ]


@pytest.mark.asyncio
async def test_planning_grid_durations_pause_trim_and_include_deviations_false(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie duree_travail_minutes / duree_pause_minutes (dont rognage hors pause) et include_deviations=false."""
    env = await _seed_view_env(db_session)
    headers = _auth_headers(env["admin"])

    plan_jour = PlanRoulementJournalier(
        nom="Jour pause 1h",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s1"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(13, 0),
    )
    db_session.add(plan_jour)
    await db_session.flush()

    # Créneau plein 07:00-19:00 rattaché au plan -> work=660, pause=60
    asg_full = Assignment(
        user_id=env["agent_a2"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p_rondier"].id,
        date=date(2026, 4, 10),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_jt"].id,
        plan_journalier_id=plan_jour.id,
    )
    # Créneau rogné 07:00-11:00 (hors pause 12:00-13:00) rattaché au même plan -> work=240, pause=0
    asg_trimmed = Assignment(
        user_id=env["agent_a2"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p_rondier"].id,
        date=date(2026, 4, 11),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_jt"].id,
        plan_journalier_id=plan_jour.id,
        heure_debut=time(7, 0),
        heure_fin=time(11, 0),
    )
    db_session.add_all([asg_full, asg_trimmed])
    await db_session.commit()

    res_grid = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-16", "period": "1m", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_grid.status_code == 200
    grid = res_grid.json()
    assert len(grid["deviations"]) > 0

    a2_row = next(r for r in grid["rows"] if r["user_id"] == env["agent_a2"].id)
    assert [
        (a["date"], a["duree_travail_minutes"], a["duree_pause_minutes"])
        for a in a2_row["assignments"]
    ] == [
        ("2026-04-10", 660, 60),
        ("2026-04-11", 240, 0),
    ]

    res_no_dev = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "date": "2026-04-16",
            "period": "1m",
            "service_id": env["s1"].id,
            "include_deviations": "false",
        },
        headers=headers,
    )
    assert res_no_dev.status_code == 200
    assert res_no_dev.json()["deviations"] == []


@pytest.mark.asyncio
async def test_planning_meta_plans_journalier_repos_durations_and_vacant_rows(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie meta.plans_journalier, est_heure_repos->0m et 2 lignes distinctes pour Poste Vacant."""
    env = await _seed_view_env(db_session)
    vacant = await seed_vacant_agent(db_session)
    env["st_cp"].est_heure_repos = True

    pj_s1 = PlanRoulementJournalier(
        nom="JTC Pause 1h",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s1"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(13, 0),
    )
    pj_s2 = PlanRoulementJournalier(
        nom="Plan S2",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s2"].id,
        heure_debut=time(8, 0),
        heure_fin=time(16, 0),
    )
    db_session.add_all([pj_s1, pj_s2])
    await db_session.flush()

    # Affecter Poste Vacant à 2 postes sur t1_maint (aucun autre agent affecté à ces postes)
    ep_mv1 = EquipePoste(equipe_id=env["t1_maint"].id, poste_id=env["p_chef"].id, ordre=1)
    ep_mv2 = EquipePoste(equipe_id=env["t1_maint"].id, poste_id=env["p_rondier"].id, ordre=2)
    db_session.add_all([ep_mv1, ep_mv2])
    await db_session.flush()
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_poste_id=ep_mv1.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_chef"].id,
                date_debut=date(2026, 4, 1),
                allow_multi_poste=True,
            ),
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_poste_id=ep_mv2.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date_debut=date(2026, 4, 1),
                allow_multi_poste=True,
            ),
            Assignment(
                user_id=vacant.id,
                equipe_id=env["t1_maint"].id,
                equipe_poste_id=ep_mv1.id,
                poste_id=env["p_chef"].id,
                date=date(2026, 4, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
                plan_journalier_id=pj_s1.id,
            ),
        ]
    )
    await db_session.commit()

    # 1. meta.plans_journalier scoped pour cadre_s1 et exclusion de Poste Vacant dans meta.agents
    res_meta = await api_client.get(
        "/api/v1/planning/meta",
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert res_meta.status_code == 200
    meta = res_meta.json()
    assert [p["nom"] for p in meta["plans_journalier"]] == ["JTC Pause 1h"]
    assert meta["plans_journalier"][0]["duree_travail_minutes"] == 660
    assert meta["plans_journalier"][0]["duree_pause_minutes"] == 60
    assert all(a["matricule"] != "POSTE_VACANT" for a in meta["agents"])
    st_cp_meta = next(s for s in meta["shift_types"] if s["code"] == "CP")
    assert st_cp_meta["est_heure_repos"] is True

    # 2. Grille pour t1_maint : 2 lignes distinctes pour Poste Vacant + est_heure_repos -> 0m
    res_grid = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-04-10", "period": "1m", "equipe_id": env["t1_maint"].id},
        headers=_auth_headers(env["admin"]),
    )
    assert res_grid.status_code == 200
    rows = res_grid.json()["rows"]
    vacant_rows = [r for r in rows if r["is_vacant_placeholder"]]
    assert len(vacant_rows) == 2
    assert [(r["poste_id"], r["poste_nom"]) for r in vacant_rows] == [
        (env["p_chef"].id, "Chef de Bloc"),
        (env["p_rondier"].id, "Rondier"),
    ]
    assert len(vacant_rows[0]["assignments"]) == 1
    assert vacant_rows[0]["assignments"][0]["est_heure_repos"] is True
    assert vacant_rows[0]["assignments"][0]["duree_travail_minutes"] == 0
    assert vacant_rows[0]["assignments"][0]["duree_pause_minutes"] == 0
    assert vacant_rows[1]["assignments"] == []


@pytest.mark.asyncio
async def test_replacement_on_same_poste_shows_two_rows_only_during_overlap(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Remplacement sur un même poste : 1 ligne avant, 2 lignes à cheval, 1 ligne après."""
    env = await _seed_view_env(db_session)
    vacant = await seed_vacant_agent(db_session)
    old_agent = User(
        matricule="E9910",
        nom="Ancien",
        prenom="Marc",
        email="m.ancien@test.local",
        role=UserRole.agent,
        service_id=env["s1"].id,
        departement_id=env["d1_a"].id,
        equipe_id=env["t1_maint"].id,
        is_active=True,
    )
    db_session.add(old_agent)
    await db_session.flush()

    ep_rep = EquipePoste(equipe_id=env["t1_maint"].id, poste_id=env["p_rondier"].id, ordre=1)
    db_session.add(ep_rep)
    await db_session.flush()
    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=old_agent.id,
                equipe_poste_id=ep_rep.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date_debut=date(2026, 12, 1),
                date_fin=date(2026, 12, 22),
            ),
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_poste_id=ep_rep.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date_debut=date(2026, 12, 23),
                date_fin=None,
                allow_multi_poste=True,
            ),
            Assignment(
                user_id=old_agent.id,
                equipe_id=env["t1_maint"].id,
                equipe_poste_id=ep_rep.id,
                poste_id=env["p_rondier"].id,
                date=date(2026, 12, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
            ),
            Assignment(
                user_id=old_agent.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date=date(2026, 12, 22),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_jt"].id,
            ),
            Assignment(
                user_id=vacant.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date=date(2026, 12, 23),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
            ),
            Assignment(
                user_id=vacant.id,
                equipe_id=env["t1_maint"].id,
                poste_id=env["p_rondier"].id,
                date=date(2027, 1, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=env["st_cp"].id,
            ),
        ]
    )
    await db_session.commit()

    headers = _auth_headers(env["admin"])

    # 1. Avant la bascule (semaine du 2026-12-10 : 07->13/12) : 1 ligne (old_agent)
    res_before = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-12-10", "period": "1w", "equipe_id": env["t1_maint"].id},
        headers=headers,
    )
    assert res_before.status_code == 200
    rows_before = [
        r for r in res_before.json()["rows"] if r["poste_id"] == env["p_rondier"].id
    ]
    assert [r["user_id"] for r in rows_before] == [old_agent.id]

    # 2. À cheval sur la bascule (semaine du 2026-12-23 : 21->27/12) : 2 lignes
    res_overlap = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-12-23", "period": "1w", "equipe_id": env["t1_maint"].id},
        headers=headers,
    )
    assert res_overlap.status_code == 200
    rows_overlap = [
        r for r in res_overlap.json()["rows"] if r["poste_id"] == env["p_rondier"].id
    ]
    assert {r["user_id"] for r in rows_overlap} == {old_agent.id, vacant.id}

    # 3. Après la bascule (semaine du 2027-01-06 : 04->10/01) : 1 ligne (vacant)
    res_after = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2027-01-06", "period": "1w", "equipe_id": env["t1_maint"].id},
        headers=headers,
    )
    assert res_after.status_code == 200
    rows_after = [
        r for r in res_after.json()["rows"] if r["poste_id"] == env["p_rondier"].id
    ]
    assert [r["user_id"] for r in rows_after] == [vacant.id]


@pytest.mark.asyncio
async def test_planning_grid_custom_date_range_and_1y(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie start_date/end_date, la période 1y (dont bissextile 366j) et les validations 422."""
    env = await _seed_view_env(db_session)
    headers = _auth_headers(env["admin"])

    # 1. Plage personnalisée sans period -> period == "custom"
    res_custom = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "start_date": "2026-03-31",
            "end_date": "2026-04-03",
            "equipe_id": env["t1_a"].id,
        },
        headers=headers,
    )
    assert res_custom.status_code == 200
    body_custom = res_custom.json()
    assert body_custom["period"] == "custom"
    assert body_custom["period_start"] == "2026-03-31"
    assert body_custom["period_end"] == "2026-04-03"
    assert [a["date"] for a in body_custom["rows"][0]["assignments"]] == [
        "2026-03-31",
        "2026-04-02",
        "2026-04-02",
    ]

    # 2. Période 1y bissextile complète (366 jours inclus)
    res_1y_leap = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "date": "2024-05-10",
            "period": "1y",
            "service_id": env["s1"].id,
        },
        headers=headers,
    )
    assert res_1y_leap.status_code == 200
    body_1y = res_1y_leap.json()
    assert body_1y["period"] == "1y"
    assert body_1y["period_start"] == "2024-01-01"
    assert body_1y["period_end"] == "2024-12-31"

    # 3. Erreur 422 : start_date seul
    res_only_start = await api_client.get(
        "/api/v1/planning/departement",
        params={"start_date": "2026-04-01", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_only_start.status_code == 422
    assert res_only_start.json()["field"] == "end_date"

    # 4. Erreur 422 : end_date < start_date
    res_inverted = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "start_date": "2026-04-10",
            "end_date": "2026-04-01",
            "service_id": env["s1"].id,
        },
        headers=headers,
    )
    assert res_inverted.status_code == 422
    assert res_inverted.json()["field"] == "end_date"

    # 5. Erreur 422 : dépassement > 366 jours inclus (367 jours)
    res_too_long = await api_client.get(
        "/api/v1/planning/departement",
        params={
            "start_date": "2024-01-01",
            "end_date": "2025-01-01",
            "service_id": env["s1"].id,
        },
        headers=headers,
    )
    assert res_too_long.status_code == 422
    assert res_too_long.json()["field"] == "end_date"

    # 6. Erreur 422 : period=custom sans bornes
    res_custom_missing = await api_client.get(
        "/api/v1/planning/departement",
        params={"period": "custom", "service_id": env["s1"].id},
        headers=headers,
    )
    assert res_custom_missing.status_code == 422
    assert res_custom_missing.json()["field"] == "start_date"
