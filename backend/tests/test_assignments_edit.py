"""Tests unitaires et d'intégration pour l'édition unitaire des affectations (Bloc 4.2)."""
from datetime import date, datetime, time

import httpx
import pytest
from sqlalchemy import select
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
    PlanRoulementJournalier,
    Poste,
    Service,
    ShiftType,
    Team,
    User,
    UserRole,
)
from app.services.planning_rules import (
    compute_deviations_for_users,
    is_worked_shift,
    shift_interval,
)
from app.services.time_utils import slice_interval_to_half_days


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_shift_interval_and_is_worked_shift() -> None:
    """Vérifie le calcul des intervalles horaires et la détection de créneau travaillé."""
    # Défauts jour / nuit
    assert shift_interval(date(2026, 5, 4), DemiJournee.jour, None, None) == (
        datetime(2026, 5, 4, 7, 0),
        datetime(2026, 5, 4, 19, 0),
    )
    assert shift_interval(date(2026, 5, 4), DemiJournee.nuit, None, None) == (
        datetime(2026, 5, 4, 19, 0),
        datetime(2026, 5, 5, 7, 0),
    )
    # Passage à minuit avec heures explicites
    assert shift_interval(
        date(2026, 5, 4), DemiJournee.nuit, time(21, 0), time(6, 0)
    ) == (
        datetime(2026, 5, 4, 21, 0),
        datetime(2026, 5, 5, 6, 0),
    )
    # Même heure -> lendemain (+24h)
    assert shift_interval(
        date(2026, 5, 4), DemiJournee.jour, time(8, 0), time(8, 0)
    ) == (
        datetime(2026, 5, 4, 8, 0),
        datetime(2026, 5, 5, 8, 0),
    )

    assert is_worked_shift("JT", AssignmentStatut.planifie) is True
    assert is_worked_shift("JT", AssignmentStatut.planifie, est_heure_repos=True) is False
    assert is_worked_shift("REPOS", AssignmentStatut.planifie) is False
    assert is_worked_shift("CP", AssignmentStatut.confirme) is False
    assert is_worked_shift("JT", AssignmentStatut.annule) is False
    assert is_worked_shift("JT", AssignmentStatut.absent) is False


async def _seed_edit_env(db_session: AsyncSession) -> dict:
    """Construit un environnement multi-services / équipes / rôles pour les tests CRUD."""
    s1 = Service(code="S1", nom="Centrale Alpha")
    s2 = Service(code="S2", nom="Centrale Beta")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="D1", nom="Conduite", service_id=s1.id, ordre=1)
    d2 = Departement(code="D2", nom="Réseau", service_id=s2.id, ordre=1)
    db_session.add_all([d1, d2])
    await db_session.flush()

    mgr_b = User(
        matricule="MGR_B",
        nom="Manager",
        prenom="Beta",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
    )
    db_session.add(mgr_b)
    await db_session.flush()

    t1_a = Team(nom="Quart A", departement_id=d1.id, ordre=1)
    t1_b = Team(nom="Quart B", departement_id=d1.id, ordre=2, manager_id=mgr_b.id)
    t2 = Team(nom="Équipe S2", departement_id=d2.id, ordre=1)
    db_session.add_all([t1_a, t1_b, t2])
    await db_session.flush()

    p1 = Poste(nom="Chef de Bloc")
    p2 = Poste(nom="Rondier")
    db_session.add_all([p1, p2])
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
    db_session.add_all([st_jt, st_nt, st_repos, st_cp])
    await db_session.flush()

    admin = User(matricule="ADM1", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="CAD1",
        nom="Cadre",
        prenom="S1",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_a = User(
        matricule="MGR_A",
        nom="Manager",
        prenom="Alpha",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_a.id,
    )
    agent_a1 = User(
        matricule="AG_A1",
        nom="Zola",
        prenom="Emile",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_a.id,
    )
    agent_b1 = User(
        matricule="AG_B1",
        nom="Verne",
        prenom="Jules",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_b.id,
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
    db_session.add_all([admin, cadre_s1, mgr_a, agent_a1, agent_b1, agent_s2])
    await db_session.flush()

    ep_a1 = EquipePoste(equipe_id=t1_a.id, poste_id=p1.id, ordre=10)
    ep_b1 = EquipePoste(equipe_id=t1_b.id, poste_id=p2.id, ordre=10)
    db_session.add_all([ep_a1, ep_b1])
    await db_session.flush()

    aff_a1 = AffectationAgentPoste(
        user_id=agent_a1.id,
        equipe_poste_id=ep_a1.id,
        poste_id=p1.id,
        equipe_id=t1_a.id,
        date_debut=date(2026, 5, 1),
        date_fin=None,
    )
    aff_b1 = AffectationAgentPoste(
        user_id=agent_b1.id,
        equipe_poste_id=ep_b1.id,
        poste_id=p2.id,
        equipe_id=t1_b.id,
        date_debut=date(2026, 5, 1),
        date_fin=None,
    )
    db_session.add_all([aff_a1, aff_b1])
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d2": d2,
        "t1_a": t1_a,
        "t1_b": t1_b,
        "t2": t2,
        "p1": p1,
        "p2": p2,
        "st_jt": st_jt,
        "st_nt": st_nt,
        "st_repos": st_repos,
        "st_cp": st_cp,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "mgr_a": mgr_a,
        "mgr_b": mgr_b,
        "agent_a1": agent_a1,
        "agent_b1": agent_b1,
        "agent_s2": agent_s2,
    }


@pytest.mark.asyncio
async def test_post_upsert_put_and_delete_assignment(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie POST (création 201 + upsert 200), PUT partiel et DELETE 204."""
    env = await _seed_edit_env(db_session)
    mgr_headers = _auth_headers(env["mgr_a"])
    cadre_headers = _auth_headers(env["cadre_s1"])

    # 1. POST création -> 201, résolution automatique equipe_id, is_manual=True, created_by
    resp_create = await api_client.post(
        "/api/v1/assignments",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-05",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "poste_id": env["p1"].id,
        },
    )
    assert resp_create.status_code == 201
    created_data = resp_create.json()
    assert created_data["user_id"] == env["agent_a1"].id
    assert created_data["equipe_id"] == env["t1_a"].id
    assert created_data["poste_id"] == env["p1"].id
    assert created_data["type_horaire_code"] == "JT"
    assert created_data["statut"] == "planifie"
    assert created_data["is_manual"] is True

    assign_id = created_data["id"]
    db_assign = await db_session.get(Assignment, assign_id)
    assert db_assign is not None
    assert db_assign.created_by == env["mgr_a"].id
    assert db_assign.updated_by is None
    assert db_assign.is_manual is True

    # 2. POST upsert sur même (user_id, date, demi_journee) -> 200, updated_by renseigné
    resp_upsert = await api_client.post(
        "/api/v1/assignments",
        headers=cadre_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-05",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "heure_debut": "08:00:00",
            "heure_fin": "18:00:00",
            "statut": "confirme",
        },
    )
    assert resp_upsert.status_code == 200
    upserted_data = resp_upsert.json()
    assert upserted_data["id"] == assign_id
    assert upserted_data["equipe_id"] == env["t1_a"].id
    assert upserted_data["poste_id"] == env["p1"].id
    assert upserted_data["heure_debut"] == "08:00:00"
    assert upserted_data["heure_fin"] == "18:00:00"
    assert upserted_data["statut"] == "confirme"

    await db_session.refresh(db_assign)
    assert db_assign.created_by == env["mgr_a"].id
    assert db_assign.updated_by == env["cadre_s1"].id

    # 3. PUT modification partielle (statut + heures + remise à null)
    resp_put = await api_client.put(
        f"/api/v1/assignments/{assign_id}",
        headers=mgr_headers,
        json={
            "statut": "realise",
            "heure_debut": None,
            "heure_fin": None,
        },
    )
    assert resp_put.status_code == 200
    put_data = resp_put.json()
    assert put_data["statut"] == "realise"
    assert put_data["type_horaire_id"] == env["st_jt"].id
    assert put_data["heure_debut"] is None
    assert put_data["heure_fin"] is None
    assert put_data["is_manual"] is True

    await db_session.refresh(db_assign)
    assert db_assign.updated_by == env["mgr_a"].id

    # 4. DELETE -> 204 et suppression en DB
    resp_del = await api_client.delete(
        f"/api/v1/assignments/{assign_id}",
        headers=mgr_headers,
    )
    assert resp_del.status_code == 204
    db_session.expire_all()
    deleted = (
        await db_session.execute(select(Assignment).where(Assignment.id == assign_id))
    ).scalar_one_or_none()
    assert deleted is None

    # DELETE sur inexistant -> 404
    resp_del_missing = await api_client.delete(
        f"/api/v1/assignments/{assign_id}",
        headers=mgr_headers,
    )
    assert resp_del_missing.status_code == 404


@pytest.mark.asyncio
async def test_check_conflicts_rest_and_max_daily_hours(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie POST /check : sans conflit, CONFLICT_REST_MIN et CONFLICT_MAX_DAILY_HOURS."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # Création d'une nuit 19-07 le 2026-05-10 (19:00 -> 07:00 le 2026-05-11)
    nuit_prev = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p1"].id,
        date=date(2026, 5, 10),
        demi_journee=DemiJournee.nuit,
        type_horaire_id=env["st_nt"].id,
        statut=AssignmentStatut.planifie,
    )
    # Création d'un créneau jour 07-19 le 2026-05-13 (07:00 -> 19:00)
    jour_13 = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p1"].id,
        date=date(2026, 5, 13),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_jt"].id,
        statut=AssignmentStatut.planifie,
    )
    db_session.add_all([nuit_prev, jour_13])
    await db_session.commit()

    # 1. Nuit le 2026-05-11 (19:00 -> 07:00+1) : 12h de repos après nuit_prev -> sans conflit
    ok_resp = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-11",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"has_conflicts": False, "conflicts": []}

    # 2. Jour le 2026-05-11 (07:00 -> 19:00) après nuit_prev (finit à 07:00) -> CONFLICT_REST_MIN (0 min)
    rest_resp = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-11",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert rest_resp.status_code == 200
    rest_data = rest_resp.json()
    assert rest_data["has_conflicts"] is True
    assert len(rest_data["conflicts"]) == 1
    assert rest_data["conflicts"][0]["code"] == "CONFLICT_REST_MIN"
    assert rest_data["conflicts"][0]["context"] == {
        "rest_minutes": 0,
        "min_rest_minutes": 600,
        "conflict_date": "2026-05-10",
        "conflict_demi_journee": "19-07",
    }

    # 3. Nuit le 2026-05-13 alors que jour_13 existe le même jour -> MAX_DAILY_HOURS + REST_MIN
    daily_resp = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-13",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
        },
    )
    assert daily_resp.status_code == 200
    daily_data = daily_resp.json()
    assert daily_data["has_conflicts"] is True
    codes = {c["code"] for c in daily_data["conflicts"]}
    assert codes == {"CONFLICT_MAX_DAILY_HOURS", "CONFLICT_REST_MIN"}
    max_daily = next(
        c for c in daily_data["conflicts"] if c["code"] == "CONFLICT_MAX_DAILY_HOURS"
    )
    assert max_daily["context"] == {"total_minutes": 1440, "max_minutes": 720}

    # 4. Vérification de jour_13 avec son propre assignment_id -> pas de conflit avec lui-même
    self_resp = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-13",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "assignment_id": jour_13.id,
        },
    )
    assert self_resp.status_code == 200
    assert self_resp.json() == {"has_conflicts": False, "conflicts": []}


@pytest.mark.asyncio
async def test_conflict_blocking_and_override_workflow(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le blocage 409, le 422 OVERRIDE_REASON_REQUIRED et le forçage sur POST/PUT."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # Nuit travaillée le 2026-05-20 (19:00 -> 07:00 le 21)
    nuit_20 = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p1"].id,
        date=date(2026, 5, 20),
        demi_journee=DemiJournee.nuit,
        type_horaire_id=env["st_nt"].id,
        statut=AssignmentStatut.planifie,
    )
    # Repos le 2026-05-21 jour (sera modifié via PUT vers JT)
    repos_21 = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        poste_id=env["p1"].id,
        date=date(2026, 5, 21),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_repos"].id,
        statut=AssignmentStatut.planifie,
    )
    db_session.add_all([nuit_20, repos_21])
    await db_session.commit()

    # 1. PUT vers JT sans override -> 409 CONFLICT_REST_MIN avec override_possible=True
    put_blocked = await api_client.put(
        f"/api/v1/assignments/{repos_21.id}",
        headers=headers,
        json={"type_horaire_id": env["st_jt"].id},
    )
    assert put_blocked.status_code == 409
    blocked_body = put_blocked.json()
    assert blocked_body["code"] == "CONFLICT_REST_MIN"
    assert blocked_body["context"]["override_possible"] is True
    assert len(blocked_body["context"]["conflicts"]) == 1

    # 2. PUT avec override=True mais sans justification -> 422 OVERRIDE_REASON_REQUIRED
    put_no_reason = await api_client.put(
        f"/api/v1/assignments/{repos_21.id}",
        headers=headers,
        json={
            "type_horaire_id": env["st_jt"].id,
            "override": True,
            "override_reason": "   ",
        },
    )
    assert put_no_reason.status_code == 422
    assert put_no_reason.json()["code"] == "OVERRIDE_REASON_REQUIRED"
    assert put_no_reason.json()["field"] == "override_reason"

    # 3. PUT avec override=True et justification -> 200 + override_by & override_reason
    put_forced = await api_client.put(
        f"/api/v1/assignments/{repos_21.id}",
        headers=headers,
        json={
            "type_horaire_id": env["st_jt"].id,
            "override": True,
            "override_reason": "Renfort urgence exploitation",
        },
    )
    assert put_forced.status_code == 200
    assert put_forced.json()["override_reason"] == "Renfort urgence exploitation"
    assert put_forced.json()["is_manual"] is True

    await db_session.refresh(repos_21)
    assert repos_21.override_by == env["mgr_a"].id
    assert repos_21.override_reason == "Renfort urgence exploitation"

    # 4. POST en conflit sans override -> 409, avec override sans motif -> 422, avec motif -> 201
    post_blocked = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-21",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
        },
    )
    assert post_blocked.status_code == 409
    assert post_blocked.json()["context"]["override_possible"] is True

    post_no_reason = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-21",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
            "override": True,
        },
    )
    assert post_no_reason.status_code == 422
    assert post_no_reason.json()["code"] == "OVERRIDE_REASON_REQUIRED"

    post_forced = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-21",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
            "override": True,
            "override_reason": "Continuité de poste",
        },
    )
    assert post_forced.status_code == 201
    assert post_forced.json()["override_reason"] == "Continuité de poste"
    forced_db = await db_session.get(Assignment, post_forced.json()["id"])
    assert forced_db is not None
    assert forced_db.override_by == env["mgr_a"].id

    # 5. Repasser le créneau forcé en REPOS efface override_reason / override_by
    put_clear = await api_client.put(
        f"/api/v1/assignments/{repos_21.id}",
        headers=headers,
        json={"type_horaire_id": env["st_repos"].id},
    )
    assert put_clear.status_code == 200
    assert put_clear.json()["override_reason"] is None
    await db_session.refresh(repos_21)
    assert repos_21.override_by is None
    assert repos_21.override_reason is None


@pytest.mark.asyncio
async def test_non_worked_shifts_trigger_no_conflicts(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie que REPOS, CP, absent et annule ne déclenchent aucun conflit."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # Nuit travaillée le 2026-05-24 (19:00 -> 07:00 le 25)
    nuit_24 = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        date=date(2026, 5, 24),
        demi_journee=DemiJournee.nuit,
        type_horaire_id=env["st_nt"].id,
        statut=AssignmentStatut.planifie,
    )
    # Nuit annulée le 2026-05-26 (ne doit pas bloquer le jour du 27)
    nuit_26_annule = Assignment(
        user_id=env["agent_a1"].id,
        equipe_id=env["t1_a"].id,
        date=date(2026, 5, 26),
        demi_journee=DemiJournee.nuit,
        type_horaire_id=env["st_nt"].id,
        statut=AssignmentStatut.annule,
    )
    db_session.add_all([nuit_24, nuit_26_annule])
    await db_session.commit()

    # Candidat REPOS, CP, absent, annule juste après nuit_24 -> aucun conflit
    for st_id, statut in [
        (env["st_repos"].id, "planifie"),
        (env["st_cp"].id, "planifie"),
        (env["st_jt"].id, "absent"),
        (env["st_jt"].id, "annule"),
    ]:
        resp = await api_client.post(
            "/api/v1/assignments/check",
            headers=headers,
            json={
                "user_id": env["agent_a1"].id,
                "date": "2026-05-25",
                "demi_journee": "07-19",
                "type_horaire_id": st_id,
                "statut": statut,
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {"has_conflicts": False, "conflicts": []}

    # Créneau travaillé le 2026-05-27 jour après nuit_26_annule -> aucun conflit
    resp_after_cancel = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-05-27",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert resp_after_cancel.status_code == 201


@pytest.mark.asyncio
async def test_assignments_rbac_full(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le RBAC complet (admin, cadre, manager, agent) sur check/post/put/delete."""
    env = await _seed_edit_env(db_session)

    # Pré-crée un créneau sur agent_s2 et un sur agent_b1 pour tester PUT / DELETE
    asg_s2 = Assignment(
        user_id=env["agent_s2"].id,
        equipe_id=env["t2"].id,
        date=date(2026, 6, 1),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_jt"].id,
    )
    asg_b1 = Assignment(
        user_id=env["agent_b1"].id,
        equipe_id=env["t1_b"].id,
        date=date(2026, 6, 1),
        demi_journee=DemiJournee.jour,
        type_horaire_id=env["st_jt"].id,
    )
    db_session.add_all([asg_s2, asg_b1])
    await db_session.commit()

    # 1. Agent -> 403 PLANNING_WRITE_DENIED partout
    agent_headers = _auth_headers(env["agent_a1"])
    r_agent_check = await api_client.post(
        "/api/v1/assignments/check",
        headers=agent_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_agent_check.status_code == 403
    assert r_agent_check.json()["code"] == "PLANNING_WRITE_DENIED"

    r_agent_post = await api_client.post(
        "/api/v1/assignments",
        headers=agent_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_agent_post.status_code == 403
    assert r_agent_post.json()["code"] == "PLANNING_WRITE_DENIED"

    # 2. Manager (t1_a) -> OK sur agent_a1, 403 TEAM_ACCESS_DENIED sur agent_b1 / asg_b1
    mgr_a_headers = _auth_headers(env["mgr_a"])
    r_mgr_ok = await api_client.post(
        "/api/v1/assignments",
        headers=mgr_a_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_mgr_ok.status_code == 201

    r_mgr_other_post = await api_client.post(
        "/api/v1/assignments",
        headers=mgr_a_headers,
        json={
            "user_id": env["agent_b1"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_mgr_other_post.status_code == 403
    assert r_mgr_other_post.json()["code"] == "TEAM_ACCESS_DENIED"

    r_mgr_other_put = await api_client.put(
        f"/api/v1/assignments/{asg_b1.id}",
        headers=mgr_a_headers,
        json={"statut": "confirme"},
    )
    assert r_mgr_other_put.status_code == 403
    assert r_mgr_other_put.json()["code"] == "TEAM_ACCESS_DENIED"

    r_mgr_other_del = await api_client.delete(
        f"/api/v1/assignments/{asg_b1.id}",
        headers=mgr_a_headers,
    )
    assert r_mgr_other_del.status_code == 403
    assert r_mgr_other_del.json()["code"] == "TEAM_ACCESS_DENIED"

    # Manager via team.manager_id (mgr_b sur t1_b) -> OK sur agent_b1 / asg_b1
    mgr_b_headers = _auth_headers(env["mgr_b"])
    r_mgr_b_put = await api_client.put(
        f"/api/v1/assignments/{asg_b1.id}",
        headers=mgr_b_headers,
        json={"statut": "confirme"},
    )
    assert r_mgr_b_put.status_code == 200

    # 3. Cadre S1 -> OK sur t1_b (même service), 403 SERVICE_ACCESS_DENIED sur S2
    cadre_headers = _auth_headers(env["cadre_s1"])
    r_cadre_ok = await api_client.post(
        "/api/v1/assignments",
        headers=cadre_headers,
        json={
            "user_id": env["agent_b1"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_cadre_ok.status_code == 201

    r_cadre_s2_check = await api_client.post(
        "/api/v1/assignments/check",
        headers=cadre_headers,
        json={
            "user_id": env["agent_s2"].id,
            "date": "2026-06-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_cadre_s2_check.status_code == 403
    assert r_cadre_s2_check.json()["code"] == "SERVICE_ACCESS_DENIED"

    r_cadre_s2_put = await api_client.put(
        f"/api/v1/assignments/{asg_s2.id}",
        headers=cadre_headers,
        json={"statut": "confirme"},
    )
    assert r_cadre_s2_put.status_code == 403
    assert r_cadre_s2_put.json()["code"] == "SERVICE_ACCESS_DENIED"

    # 4. Admin -> OK partout (même sur S2)
    admin_headers = _auth_headers(env["admin"])
    r_admin_s2 = await api_client.put(
        f"/api/v1/assignments/{asg_s2.id}",
        headers=admin_headers,
        json={"statut": "confirme"},
    )
    assert r_admin_s2.status_code == 200
    r_admin_s2_del = await api_client.delete(
        f"/api/v1/assignments/{asg_s2.id}",
        headers=admin_headers,
    )
    assert r_admin_s2_del.status_code == 204


@pytest.mark.asyncio
async def test_multi_slot_splitting_and_trimming(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie rognage fin, rognage début, découpage interne, ajout non chevauchant et cell_assignments."""
    env = await _seed_edit_env(db_session)
    st_rc = ShiftType(
        code="RC", nom="Repos compensateur", couleur="#10B981", utilisable_dans_roulement=False
    )
    db_session.add(st_rc)
    await db_session.commit()

    headers = _auth_headers(env["mgr_a"])

    # 1. Rognage fin : JTC (None/None -> 07:00-19:00) + RC 12:00-19:00 -> JTC 07:00-12:00 + RC 12:00-19:00
    r1 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-10",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "poste_id": env["p1"].id,
        },
    )
    assert r1.status_code == 201
    assert len(r1.json()["cell_assignments"]) == 1

    r2 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-10",
            "demi_journee": "07-19",
            "type_horaire_id": st_rc.id,
            "heure_debut": "12:00:00",
            "heure_fin": "19:00:00",
            "replace_existing": False,
        },
    )
    assert r2.status_code == 201
    cell2 = r2.json()["cell_assignments"]
    assert cell2 is not None and len(cell2) == 2
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"], c["cell_assignments"])
        for c in cell2
    ] == [
        ("JT", "07:00:00", "12:00:00", None),
        ("RC", "12:00:00", "19:00:00", None),
    ]

    # 2. Rognage début : JT 07:00-19:00 + RC 07:00-12:00 -> RC 07:00-12:00 + JT 12:00-19:00
    r_d1 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-11",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "poste_id": env["p1"].id,
        },
    )
    assert r_d1.status_code == 201
    r_d2 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-11",
            "demi_journee": "07-19",
            "type_horaire_id": st_rc.id,
            "heure_debut": "07:00:00",
            "heure_fin": "12:00:00",
            "replace_existing": False,
        },
    )
    assert r_d2.status_code == 201
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"])
        for c in r_d2.json()["cell_assignments"]
    ] == [
        ("RC", "07:00:00", "12:00:00"),
        ("JT", "12:00:00", "19:00:00"),
    ]

    # 3. Découpage interne : JT 07:00-19:00 + RC 10:00-14:00 -> 3 segments 07-10, 10-14, 14-19
    r_i1 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-12",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "poste_id": env["p1"].id,
        },
    )
    assert r_i1.status_code == 201
    r_i2 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-12",
            "demi_journee": "07-19",
            "type_horaire_id": st_rc.id,
            "heure_debut": "10:00:00",
            "heure_fin": "14:00:00",
            "replace_existing": False,
        },
    )
    assert r_i2.status_code == 201
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"])
        for c in r_i2.json()["cell_assignments"]
    ] == [
        ("JT", "07:00:00", "10:00:00"),
        ("RC", "10:00:00", "14:00:00"),
        ("JT", "14:00:00", "19:00:00"),
    ]

    # 4. Ajout non chevauchant : JT 07:00-12:00 déjà présent + RC 12:00-19:00
    r_n1 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-13",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "heure_debut": "07:00:00",
            "heure_fin": "12:00:00",
        },
    )
    assert r_n1.status_code == 201
    r_n2 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-13",
            "demi_journee": "07-19",
            "type_horaire_id": st_rc.id,
            "heure_debut": "12:00:00",
            "heure_fin": "19:00:00",
            "replace_existing": False,
        },
    )
    assert r_n2.status_code == 201
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"])
        for c in r_n2.json()["cell_assignments"]
    ] == [
        ("JT", "07:00:00", "12:00:00"),
        ("RC", "12:00:00", "19:00:00"),
    ]


@pytest.mark.asyncio
async def test_contiguous_worked_split_no_false_rest_or_daily_conflict(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Split travaillé contigu (JT 07-12 + FORM_SITE 12-19) : aucun faux conflit/déviation."""
    env = await _seed_edit_env(db_session)
    st_form = ShiftType(
        code="FORM_SITE",
        nom="Formation sur site",
        couleur="#8B5CF6",
        utilisable_dans_roulement=False,
    )
    db_session.add(st_form)
    await db_session.commit()

    headers = _auth_headers(env["mgr_a"])

    # 1. JT 07:00-19:00 existant le 2026-06-15 : /check FORM_SITE 12:00-19:00 (replace_mode=auto)
    # Simule le rognage JT -> 07:00-12:00 (5h) + FORM_SITE 12:00-19:00 (7h) = 12h, 0 conflit !
    r_full = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-15",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_full.status_code == 201

    chk = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-15",
            "demi_journee": "07-19",
            "type_horaire_id": st_form.id,
            "heure_debut": "12:00:00",
            "heure_fin": "19:00:00",
            "replace_mode": "auto",
        },
    )
    assert chk.status_code == 200
    assert chk.json() == {"has_conflicts": False, "conflicts": []}

    # 2. Enregistrement effectif en split (replace_existing=False) -> 201 sans override
    r_split = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-15",
            "demi_journee": "07-19",
            "type_horaire_id": st_form.id,
            "heure_debut": "12:00:00",
            "heure_fin": "19:00:00",
            "replace_existing": False,
        },
    )
    assert r_split.status_code == 201
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"])
        for c in r_split.json()["cell_assignments"]
    ] == [
        ("JT", "07:00:00", "12:00:00"),
        ("FORM_SITE", "12:00:00", "19:00:00"),
    ]

    # 3. Aucune déviation REPOS_MIN ni DUREE_JOUR_MAX pour ce split 12h contigu
    devs = await compute_deviations_for_users(
        db_session,
        [env["agent_a1"].id],
        date(2026, 6, 15),
        date(2026, 6, 15),
    )
    assert devs == []

    # 4. Enchaîner 19-07 juste après déclenche bien CONFLICT_REST_MIN et CONFLICT_MAX_DAILY_HOURS
    chk_night = await api_client.post(
        "/api/v1/assignments/check",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-06-15",
            "demi_journee": "19-07",
            "type_horaire_id": env["st_nt"].id,
        },
    )
    assert chk_night.status_code == 200
    assert chk_night.json()["has_conflicts"] is True
    assert {c["code"] for c in chk_night.json()["conflicts"]} == {
        "CONFLICT_MAX_DAILY_HOURS",
        "CONFLICT_REST_MIN",
    }


@pytest.mark.asyncio
async def test_bulk_create_assignments(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie POST /api/v1/assignments/bulk : skip, écrasement/rognage, 422 (> 366j) et RBAC 403."""
    env = await _seed_edit_env(db_session)
    mgr_headers = _auth_headers(env["mgr_a"])

    # Pré-remplit le 2026-07-02 (07-19 JT 07:00-19:00)
    await api_client.post(
        "/api/v1/assignments",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-07-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )

    # 1. ecraser_existants=False sur 01..03 juillet -> 2 créés, 1 skippé (02/07)
    r_skip = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-03",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_cp"].id,
            "ecraser_existants": False,
        },
    )
    assert r_skip.status_code == 200
    body_skip = r_skip.json()
    assert body_skip["created"] == 2
    assert body_skip["updated"] == 0
    assert body_skip["skipped"] == 1
    assert [(a["date"], a["type_horaire_code"]) for a in body_skip["assignments"]] == [
        ("2026-07-01", "CP"),
        ("2026-07-03", "CP"),
    ]
    assert body_skip["assignments"][0]["equipe_id"] == env["t1_a"].id
    assert body_skip["assignments"][0]["poste_id"] == env["p1"].id

    # 2. ecraser_existants=True avec demi-journée partielle (12:00-19:00) sur 02..02 -> rogne JT 07-12 et insère CP 12-19
    r_trim = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-02",
            "date_fin": "2026-07-02",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_cp"].id,
            "heure_debut": "12:00:00",
            "heure_fin": "19:00:00",
            "ecraser_existants": True,
        },
    )
    assert r_trim.status_code == 200
    assert r_trim.json()["created"] == 1
    assert r_trim.json()["updated"] == 0
    assert r_trim.json()["skipped"] == 0

    jul2_rows = (
        await db_session.execute(
            select(Assignment)
            .where(
                Assignment.user_id == env["agent_a1"].id,
                Assignment.date == date(2026, 7, 2),
                Assignment.demi_journee == DemiJournee.jour,
            )
            .order_by(Assignment.heure_debut.asc())
        )
    ).scalars().all()
    assert [(r.type_horaire_id, r.heure_debut, r.heure_fin) for r in jul2_rows] == [
        (env["st_jt"].id, time(7, 0), time(12, 0)),
        (env["st_cp"].id, time(12, 0), time(19, 0)),
    ]

    # 3. ecraser_existants=True pleine journée sur 01/07 (1 seul créneau CP -> updated=1)
    r_overwrite = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-01",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_repos"].id,
            "ecraser_existants": True,
        },
    )
    assert r_overwrite.status_code == 200
    assert r_overwrite.json()["updated"] == 1
    assert r_overwrite.json()["created"] == 0

    # 4. Validations 422 : > 366 jours, date_fin < date_debut, demi_journees vide
    r_too_long = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=mgr_headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-01-01",
            "date_fin": "2027-01-05",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_too_long.status_code == 422

    # 5. RBAC 403 : manager t1_a ne peut pas bulk sur agent_b1 (t1_b), ni agent sur lui-même
    r_mgr_forbidden = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=mgr_headers,
        json={
            "user_id": env["agent_b1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-02",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_mgr_forbidden.status_code == 403

    r_agent_forbidden = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=_auth_headers(env["agent_a1"]),
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-02",
            "demi_journees": ["07-19"],
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_agent_forbidden.status_code == 403


def test_slice_interval_to_half_days() -> None:
    """Vérifie le découpage strict aux bornes 07:00 et 19:00."""
    # Normal dans une demi-journée
    assert slice_interval_to_half_days(
        datetime(2026, 6, 10, 8, 0), datetime(2026, 6, 10, 17, 0)
    ) == [(date(2026, 6, 10), DemiJournee.jour, time(8, 0), time(17, 0))]

    # Spillover > 19:00
    assert slice_interval_to_half_days(
        datetime(2026, 6, 10, 7, 0), datetime(2026, 6, 10, 21, 0)
    ) == [
        (date(2026, 6, 10), DemiJournee.jour, time(7, 0), time(19, 0)),
        (date(2026, 6, 10), DemiJournee.nuit, time(19, 0), time(21, 0)),
    ]

    # Avant 07:00 -> rattaché à la nuit de J-1
    assert slice_interval_to_half_days(
        datetime(2026, 6, 11, 5, 0), datetime(2026, 6, 11, 12, 0)
    ) == [
        (date(2026, 6, 10), DemiJournee.nuit, time(5, 0), time(7, 0)),
        (date(2026, 6, 11), DemiJournee.jour, time(7, 0), time(12, 0)),
    ]

    # Partiel après minuit + fin à minuit
    assert slice_interval_to_half_days(
        datetime(2026, 6, 10, 19, 0), datetime(2026, 6, 11, 0, 0)
    ) == [(date(2026, 6, 10), DemiJournee.nuit, time(19, 0), time(0, 0))]
    assert slice_interval_to_half_days(
        datetime(2026, 6, 11, 0, 0), datetime(2026, 6, 11, 7, 0)
    ) == [(date(2026, 6, 10), DemiJournee.nuit, time(0, 0), time(7, 0))]

    # Multi-jours 01/01 07:00 -> 12/01 19:00 = 23 tranches exactes
    slices_23 = slice_interval_to_half_days(
        datetime(2026, 1, 1, 7, 0), datetime(2026, 1, 12, 19, 0)
    )
    assert len(slices_23) == 23
    assert slices_23[0] == (date(2026, 1, 1), DemiJournee.jour, time(7, 0), time(19, 0))
    assert slices_23[1] == (date(2026, 1, 1), DemiJournee.nuit, time(19, 0), time(7, 0))
    assert slices_23[-1] == (date(2026, 1, 12), DemiJournee.jour, time(7, 0), time(19, 0))


@pytest.mark.asyncio
async def test_post_and_put_spillover_multiday_and_skip_conflicts(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie POST/PUT multi-jours, spillover 07:00-21:00, affected_assignments et check_conflicts=False."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # 1. POST spillover 07:00-21:00 avec check_conflicts=True (sans override) -> 409 (14h > 12h)
    r_conflict = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-01",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "heure_debut": "07:00:00",
            "heure_fin": "21:00:00",
        },
    )
    assert r_conflict.status_code == 409

    # 2. POST spillover 07:00-21:00 avec check_conflicts=False -> 201 + 2 tranches dans affected_assignments
    r_spill = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-01",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
            "heure_debut": "07:00:00",
            "heure_fin": "21:00:00",
            "check_conflicts": False,
        },
    )
    assert r_spill.status_code == 201
    spill_body = r_spill.json()
    assert spill_body["demi_journee"] == "07-19"
    assert spill_body["heure_debut"] == "07:00:00"
    assert spill_body["heure_fin"] == "19:00:00"
    assert spill_body["duree_travail_minutes"] == 720
    assert [
        (a["date"], a["demi_journee"], a["heure_debut"], a["heure_fin"])
        for a in spill_body["affected_assignments"]
    ] == [
        ("2026-08-01", "07-19", "07:00:00", "19:00:00"),
        ("2026-08-01", "19-07", "19:00:00", "21:00:00"),
    ]

    # 3. POST multi-jours CP (05/08 07:00 -> 07/08 19:00) -> 5 tranches
    r_multi = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-05",
            "date_fin": "2026-08-07",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_multi.status_code == 201
    assert len(r_multi.json()["affected_assignments"]) == 5

    # 4. PUT spillover 07:00-21:00 + extension multi-jours
    r_base = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-10",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_base.status_code == 201
    base_id = r_base.json()["id"]

    r_put_spill = await api_client.put(
        f"/api/v1/assignments/{base_id}",
        headers=headers,
        json={
            "heure_debut": "07:00:00",
            "heure_fin": "21:00:00",
            "check_conflicts": False,
        },
    )
    assert r_put_spill.status_code == 200
    assert [
        (a["date"], a["demi_journee"], a["heure_debut"], a["heure_fin"])
        for a in r_put_spill.json()["affected_assignments"]
    ] == [
        ("2026-08-10", "07-19", "07:00:00", "19:00:00"),
        ("2026-08-10", "19-07", "19:00:00", "21:00:00"),
    ]

    r_put_multi = await api_client.put(
        f"/api/v1/assignments/{base_id}",
        headers=headers,
        json={
            "type_horaire_id": env["st_cp"].id,
            "date_debut": "2026-08-12",
            "date_fin": "2026-08-13",
            "heure_debut": "07:00:00",
            "heure_fin": "19:00:00",
        },
    )
    assert r_put_multi.status_code == 200
    assert [
        (a["date"], a["demi_journee"])
        for a in r_put_multi.json()["affected_assignments"]
    ] == [
        ("2026-08-12", "07-19"),
        ("2026-08-12", "19-07"),
        ("2026-08-13", "07-19"),
    ]


@pytest.mark.asyncio
async def test_bulk_create_assignments_continuous_mode(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie POST /api/v1/assignments/bulk en mode='continuous' (skip et écrasement)."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # Pré-remplit 2026-07-02 07-19 (JT)
    r_pre = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-07-02",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_pre.status_code == 201

    # 1. Mode continuous 01/07 12:00 -> 03/07 15:00 (5 slices : 01/07 07-19, 01/07 19-07, 02/07 07-19, 02/07 19-07, 03/07 07-19)
    # Avec ecraser_existants=False -> 4 créés, 1 skippé (02/07 07-19)
    r_cont_skip = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-03",
            "demi_journees": [],
            "type_horaire_id": env["st_cp"].id,
            "heure_debut": "12:00:00",
            "heure_fin": "15:00:00",
            "mode": "continuous",
            "ecraser_existants": False,
        },
    )
    assert r_cont_skip.status_code == 200
    body_skip = r_cont_skip.json()
    assert body_skip["created"] == 4
    assert body_skip["updated"] == 0
    assert body_skip["skipped"] == 1
    assert [
        (a["date"], a["demi_journee"], a["heure_debut"], a["heure_fin"])
        for a in body_skip["assignments"]
    ] == [
        ("2026-07-01", "07-19", "12:00:00", "19:00:00"),
        ("2026-07-01", "19-07", "19:00:00", "07:00:00"),
        ("2026-07-02", "19-07", "19:00:00", "07:00:00"),
        ("2026-07-03", "07-19", "07:00:00", "15:00:00"),
    ]

    # 2. Même requête avec ecraser_existants=True -> 5 créés/mis à jour (02/07 07-19 remplacé en place, les 4 autres aussi)
    r_cont_over = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-07-01",
            "date_fin": "2026-07-03",
            "type_horaire_id": env["st_cp"].id,
            "heure_debut": "12:00:00",
            "heure_fin": "15:00:00",
            "mode": "continuous",
            "ecraser_existants": True,
        },
    )
    assert r_cont_over.status_code == 200
    body_over = r_cont_over.json()
    assert body_over["updated"] == 5
    assert body_over["created"] == 0
    assert body_over["skipped"] == 0


@pytest.mark.asyncio
async def test_prefilled_plan_journalier_mode_single_and_multiday(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le mode pré-rempli plan_journalier_id (1 jour et multi-jours) avec pause conservée."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    pj_jour = PlanRoulementJournalier(
        nom="JTC Pause 2h",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s1"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(14, 0),
    )
    pj_nuit = PlanRoulementJournalier(
        nom="NT Pause 1h",
        type_horaire_id=env["st_nt"].id,
        service_id=env["s1"].id,
        heure_debut=time(19, 0),
        heure_fin=time(7, 0),
        pause_debut=time(1, 0),
        pause_fin=time(2, 0),
    )
    db_session.add_all([pj_jour, pj_nuit])
    await db_session.commit()

    # 1. POST 1 jour avec plan_journalier_id (remplit type, heures, demi_journee automatiquement)
    r_one = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-01",
            "plan_journalier_id": pj_nuit.id,
            "check_conflicts": False,
        },
    )
    assert r_one.status_code == 201
    one_body = r_one.json()
    assert one_body["demi_journee"] == "19-07"
    assert one_body["type_horaire_id"] == env["st_nt"].id
    assert one_body["plan_journalier_id"] == pj_nuit.id
    assert one_body["custom_group_id"] is None
    assert one_body["duree_travail_minutes"] == 660
    assert one_body["duree_pause_minutes"] == 60

    # 2. POST multi-jours 01/08 -> 03/08 avec pj_jour : 1 créneau/jour sans toucher 19-07
    r_multi = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-01",
            "date_fin": "2026-08-03",
            "plan_journalier_id": pj_jour.id,
            "check_conflicts": False,
        },
    )
    assert r_multi.status_code == 201
    multi_body = r_multi.json()
    assert [
        (
            a["date"],
            a["demi_journee"],
            a["plan_journalier_id"],
            a["custom_group_id"],
            a["duree_travail_minutes"],
            a["duree_pause_minutes"],
        )
        for a in multi_body["affected_assignments"]
    ] == [
        ("2026-08-01", "07-19", pj_jour.id, None, 600, 120),
        ("2026-08-02", "07-19", pj_jour.id, None, 600, 120),
        ("2026-08-03", "07-19", pj_jour.id, None, 600, 120),
    ]
    # La nuit du 01/08 n'a pas été touchée
    night_still_there = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == env["agent_a1"].id,
                Assignment.date == date(2026, 8, 1),
                Assignment.demi_journee == DemiJournee.nuit,
            )
        )
    ).scalar_one_or_none()
    assert night_still_there is not None


@pytest.mark.asyncio
async def test_hs_additive_preserves_base_shift_and_delete(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """HS additif sur JTC avec pause 12:00-14:00 : JTC reste intact (600m), HS (120m) s'ajoute -> 720m."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    st_hs = ShiftType(
        code="HS",
        nom="Heure supplémentaire",
        couleur="#F97316",
        utilisable_dans_roulement=False,
        est_heure_repos=False,
    )
    db_session.add(st_hs)
    await db_session.flush()

    pj_jtc = PlanRoulementJournalier(
        nom="JTC 07-19 pause 12-14",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s1"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        pause_debut=time(12, 0),
        pause_fin=time(14, 0),
    )
    db_session.add(pj_jtc)
    await db_session.commit()

    r_base = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-10",
            "plan_journalier_id": pj_jtc.id,
        },
    )
    assert r_base.status_code == 201
    base_id = r_base.json()["id"]
    assert r_base.json()["duree_travail_minutes"] == 600

    # Ajout HS 12:00-14:00 en replace_existing=False
    r_hs = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-08-10",
            "demi_journee": "07-19",
            "type_horaire_id": st_hs.id,
            "heure_debut": "12:00:00",
            "heure_fin": "14:00:00",
            "replace_existing": False,
        },
    )
    assert r_hs.status_code == 201
    hs_body = r_hs.json()
    hs_id = hs_body["id"]
    cell = hs_body["cell_assignments"]
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"], c["duree_travail_minutes"])
        for c in cell
    ] == [
        ("JT", "07:00:00", "19:00:00", 600),
        ("HS", "12:00:00", "14:00:00", 120),
    ]
    assert sum(c["duree_travail_minutes"] for c in cell) == 720

    # PUT sur HS laisse JT intact
    r_put_hs = await api_client.put(
        f"/api/v1/assignments/{hs_id}",
        headers=headers,
        json={
            "heure_debut": "12:30:00",
            "heure_fin": "13:30:00",
        },
    )
    assert r_put_hs.status_code == 200
    assert [
        (c["type_horaire_code"], c["heure_debut"], c["heure_fin"], c["duree_travail_minutes"])
        for c in r_put_hs.json()["cell_assignments"]
    ] == [
        ("JT", "07:00:00", "19:00:00", 600),
        ("HS", "12:30:00", "13:30:00", 60),
    ]

    # Suppression HS laisse JT intact
    r_del = await api_client.delete(
        f"/api/v1/assignments/{hs_id}",
        headers=headers,
    )
    assert r_del.status_code == 204
    base_after = await db_session.get(Assignment, base_id)
    assert base_after is not None
    assert base_after.heure_debut == time(7, 0)
    assert base_after.heure_fin == time(19, 0)


@pytest.mark.asyncio
async def test_custom_group_id_post_put_apply_to_group_and_delete_group(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie custom_group_id sur POST multi-tranches, PUT apply_to_group=True et DELETE delete_group=True."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    # 1. POST sur mesure multi-jours 05/08 -> 06/08 (3 tranches) -> custom_group_id commun
    r_post = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-09-05",
            "date_fin": "2026-09-06",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_post.status_code == 201
    post_body = r_post.json()
    gid_1 = post_body["custom_group_id"]
    assert gid_1 is not None
    assert len(post_body["affected_assignments"]) == 3
    assert all(a["custom_group_id"] == gid_1 for a in post_body["affected_assignments"])
    first_id = post_body["id"]

    # 2. PUT apply_to_group=True : réduit au 05/08 07:00 -> 05/08 22:00 (2 tranches) et change type -> st_repos
    r_put_grp = await api_client.put(
        f"/api/v1/assignments/{first_id}",
        headers=headers,
        json={
            "type_horaire_id": env["st_repos"].id,
            "date_debut": "2026-09-05",
            "date_fin": "2026-09-05",
            "heure_debut": "07:00:00",
            "heure_fin": "22:00:00",
            "apply_to_group": True,
        },
    )
    assert r_put_grp.status_code == 200
    put_body = r_put_grp.json()
    gid_2 = put_body["custom_group_id"]
    assert gid_2 is not None
    remaining = (
        await db_session.execute(
            select(Assignment)
            .where(
                Assignment.user_id == env["agent_a1"].id,
                Assignment.date >= date(2026, 9, 5),
                Assignment.date <= date(2026, 9, 6),
            )
            .order_by(Assignment.date.asc(), Assignment.demi_journee.asc())
        )
    ).scalars().all()
    assert len(remaining) == 2
    assert all(r.custom_group_id == gid_2 for r in remaining)
    assert all(r.type_horaire_id == env["st_repos"].id for r in remaining)

    # 3. DELETE ?delete_group=true supprime les 2 tranches du groupe
    agent_a1_id = env["agent_a1"].id
    r_del_grp = await api_client.delete(
        f"/api/v1/assignments/{first_id}?delete_group=true",
        headers=headers,
    )
    assert r_del_grp.status_code == 204
    db_session.expire_all()
    after_del = (
        await db_session.execute(
            select(Assignment).where(
                Assignment.user_id == agent_a1_id,
                Assignment.date >= date(2026, 9, 5),
                Assignment.date <= date(2026, 9, 6),
            )
        )
    ).scalars().all()
    assert after_del == []


@pytest.mark.asyncio
async def test_vacant_placeholder_assignment_isolation_by_equipe_poste(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """L'édition sur Poste Vacant est strictement isolée par (equipe_id, poste_id)."""
    env = await _seed_edit_env(db_session)
    vacant = await seed_vacant_agent(db_session)
    headers = _auth_headers(env["admin"])

    p_vac1 = Poste(nom="Vacant Libre 1")
    p_vac2 = Poste(nom="Vacant Libre 2")
    db_session.add_all([p_vac1, p_vac2])
    await db_session.flush()

    ep_vac1 = EquipePoste(equipe_id=env["t1_a"].id, poste_id=p_vac1.id, ordre=1)
    ep_vac2 = EquipePoste(equipe_id=env["t1_a"].id, poste_id=p_vac2.id, ordre=2)
    db_session.add_all([ep_vac1, ep_vac2])
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_poste_id=ep_vac1.id,
                equipe_id=env["t1_a"].id,
                poste_id=p_vac1.id,
                date_debut=date(2026, 8, 1),
                allow_multi_poste=True,
            ),
            AffectationAgentPoste(
                user_id=vacant.id,
                equipe_poste_id=ep_vac2.id,
                equipe_id=env["t1_a"].id,
                poste_id=p_vac2.id,
                date_debut=date(2026, 8, 1),
                allow_multi_poste=True,
            ),
        ]
    )
    await db_session.commit()

    # POST sur p_vac1 puis POST sur p_vac2 le même jour 07:00-19:00 -> 201 tous les deux, sans conflit ni écrasement
    r_p1 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": vacant.id,
            "equipe_id": env["t1_a"].id,
            "poste_id": p_vac1.id,
            "date": "2026-08-15",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_jt"].id,
        },
    )
    assert r_p1.status_code == 201

    r_p2 = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": vacant.id,
            "equipe_id": env["t1_a"].id,
            "poste_id": p_vac2.id,
            "date": "2026-08-15",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_cp"].id,
        },
    )
    assert r_p2.status_code == 201
    # cell_assignments de p_vac2 ne contient que p_vac2
    assert len(r_p2.json()["cell_assignments"]) == 1
    assert r_p2.json()["cell_assignments"][0]["poste_id"] == p_vac2.id
    assert r_p2.json()["cell_assignments"][0]["type_horaire_code"] == "CP"

    # p1 est toujours JT
    p1_row = await db_session.get(Assignment, r_p1.json()["id"])
    assert p1_row is not None
    assert p1_row.type_horaire_id == env["st_jt"].id


@pytest.mark.asyncio
async def test_assignment_description_lifecycle(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le champ description libre sur POST/PUT/group/bulk, le nettoyage au mode plan et l'exposition grille."""
    env = await _seed_edit_env(db_session)
    headers = _auth_headers(env["mgr_a"])

    pj_jt = PlanRoulementJournalier(
        nom="JT Standard Desc",
        type_horaire_id=env["st_jt"].id,
        service_id=env["s1"].id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
    )
    db_session.add(pj_jt)
    await db_session.commit()

    # 1. POST sur mesure multi-jours avec description (trim)
    r_post = await api_client.post(
        "/api/v1/assignments",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date": "2026-10-05",
            "date_fin": "2026-10-06",
            "demi_journee": "07-19",
            "type_horaire_id": env["st_cp"].id,
            "description": "  Formation sécurité incendie  ",
        },
    )
    assert r_post.status_code == 201
    post_body = r_post.json()
    assert post_body["description"] == "Formation sécurité incendie"
    assert len(post_body["affected_assignments"]) == 3
    assert all(
        a["description"] == "Formation sécurité incendie"
        for a in post_body["affected_assignments"]
    )
    first_id = post_body["id"]

    # Exposition dans GET /api/v1/planning/departement
    r_grid = await api_client.get(
        "/api/v1/planning/departement",
        params={"date": "2026-10-05", "period": "1w", "equipe_id": env["t1_a"].id},
        headers=headers,
    )
    assert r_grid.status_code == 200
    a1_row = next(r for r in r_grid.json()["rows"] if r["user_id"] == env["agent_a1"].id)
    assert any(
        a["id"] == first_id and a["description"] == "Formation sécurité incendie"
        for a in a1_row["assignments"]
    )

    # 2. PUT apply_to_group=True met à jour la description sur tout le groupe
    r_put = await api_client.put(
        f"/api/v1/assignments/{first_id}",
        headers=headers,
        json={
            "description": "Formation habilitation HT",
            "apply_to_group": True,
        },
    )
    assert r_put.status_code == 200
    assert r_put.json()["description"] == "Formation habilitation HT"
    assert all(
        a["description"] == "Formation habilitation HT"
        for a in r_put.json()["affected_assignments"]
    )

    # 3. PUT avec chaîne vide -> None
    r_clear = await api_client.put(
        f"/api/v1/assignments/{first_id}",
        headers=headers,
        json={"description": "   ", "apply_to_group": True},
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["description"] is None
    assert all(a["description"] is None for a in r_clear.json()["affected_assignments"])

    # 4. PUT repassant en plan_journalier_id vide aussi description
    r_redesc = await api_client.put(
        f"/api/v1/assignments/{first_id}",
        headers=headers,
        json={"description": "Note temporaire"},
    )
    assert r_redesc.status_code == 200
    assert r_redesc.json()["description"] == "Note temporaire"

    r_plan = await api_client.put(
        f"/api/v1/assignments/{first_id}",
        headers=headers,
        json={"plan_journalier_id": pj_jt.id},
    )
    assert r_plan.status_code == 200
    assert r_plan.json()["description"] is None

    # 5. POST /bulk mode continuous transmet description
    r_bulk = await api_client.post(
        "/api/v1/assignments/bulk",
        headers=headers,
        json={
            "user_id": env["agent_a1"].id,
            "date_debut": "2026-10-12",
            "date_fin": "2026-10-12",
            "heure_debut": "07:00:00",
            "heure_fin": "19:00:00",
            "type_horaire_id": env["st_cp"].id,
            "mode": "continuous",
            "description": "Renfort équipe matin",
            "ecraser_existants": True,
        },
    )
    assert r_bulk.status_code == 200
    assert r_bulk.json()["created"] == 1
    assert r_bulk.json()["assignments"][0]["description"] == "Renfort équipe matin"
