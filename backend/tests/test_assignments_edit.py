"""Tests unitaires et d'intégration pour l'édition unitaire des affectations (Bloc 4.2)."""
from datetime import date, datetime, time

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models import (
    AffectationAgentPoste,
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    Poste,
    Service,
    ShiftType,
    Team,
    User,
    UserRole,
)
from app.services.planning_rules import is_worked_shift, shift_interval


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

    aff_a1 = AffectationAgentPoste(
        user_id=agent_a1.id,
        poste_id=p1.id,
        equipe_id=t1_a.id,
        date_debut=date(2026, 5, 1),
        date_fin=None,
    )
    aff_b1 = AffectationAgentPoste(
        user_id=agent_b1.id,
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
