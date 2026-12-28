"""Tests DB (contraintes GiST) et API CRUD pour les Affectations périodiques (Bloc 3.1)."""
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentPoste,
    AffectationPlanPoste,
    Departement,
    EquipePoste,
    PlanRoulement,
    Poste,
    Service,
    Team,
    User,
    UserRole,
)


async def _user_headers(db_session: AsyncSession, matricule: str) -> dict[str, str]:
    user = User(matricule=matricule, nom="Agent", prenom="Simple", role=UserRole.agent)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def test_db_exclusion_constraints_agent_and_plan(
    db_session: AsyncSession,
) -> None:
    """Vérifie les 3 contraintes PostgreSQL EXCLUDE USING gist et l'acceptation des périodes consécutives."""
    service = Service(code="S_EX", nom="Service Exclusion")
    db_session.add(service)
    await db_session.flush()

    dept = Departement(code="D_EX", nom="Dept Exclusion", service_id=service.id)
    db_session.add(dept)
    await db_session.flush()

    team = Team(nom="Équipe Ex", departement_id=dept.id)
    p1 = Poste(nom="Poste Ex 1")
    p2 = Poste(nom="Poste Ex 2")
    u1 = User(matricule="U_EX_1", nom="Nom1", prenom="Prenom1")
    u2 = User(matricule="U_EX_2", nom="Nom2", prenom="Prenom2")
    pr1 = PlanRoulement(nom="Plan Ex 1", service_id=service.id, duree_semaines=1, sequence=[])
    pr2 = PlanRoulement(nom="Plan Ex 2", service_id=service.id, duree_semaines=2, sequence=[])
    db_session.add_all([team, p1, p2, u1, u2, pr1, pr2])
    await db_session.flush()

    ep1 = EquipePoste(equipe_id=team.id, poste_id=p1.id, ordre=10)
    ep2 = EquipePoste(equipe_id=team.id, poste_id=p2.id, ordre=20)
    db_session.add_all([ep1, ep2])
    await db_session.flush()

    t_id = team.id
    p1_id = p1.id
    p2_id = p2.id
    ep1_id = ep1.id
    ep2_id = ep2.id
    u1_id = u1.id
    u2_id = u2.id
    pr1_id = pr1.id
    pr2_id = pr2.id
    await db_session.commit()

    # 1. Agent-poste : même agent sur 2 postes qui se chevauchent -> IntegrityError
    db_session.add(
        AffectationAgentPoste(
            user_id=u1_id,
            equipe_poste_id=ep1_id,
            equipe_id=t_id,
            poste_id=p1_id,
            date_debut=date(2026, 1, 1),
            date_fin=date(2026, 1, 31),
        )
    )
    await db_session.commit()

    db_session.add(
        AffectationAgentPoste(
            user_id=u1_id,
            equipe_poste_id=ep2_id,
            equipe_id=t_id,
            poste_id=p2_id,
            date_debut=date(2026, 1, 31),
            date_fin=date(2026, 2, 28),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # Période consécutive (fin J, début J+1) acceptée pour le même agent
    db_session.add(
        AffectationAgentPoste(
            user_id=u1_id,
            equipe_poste_id=ep2_id,
            equipe_id=t_id,
            poste_id=p2_id,
            date_debut=date(2026, 2, 1),
            date_fin=None,
        )
    )
    await db_session.commit()

    # 2. Agent-poste : 2e agent sur la même instance equipe_poste chevauchant -> IntegrityError
    db_session.add(
        AffectationAgentPoste(
            user_id=u2_id,
            equipe_poste_id=ep2_id,
            equipe_id=t_id,
            poste_id=p2_id,
            date_debut=date(2026, 3, 1),
            date_fin=date(2026, 3, 15),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # Période consécutive (fin J, début J+1) acceptée pour un 2e agent sur p1
    db_session.add(
        AffectationAgentPoste(
            user_id=u2_id,
            equipe_poste_id=ep1_id,
            equipe_id=t_id,
            poste_id=p1_id,
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 2, 10),
        )
    )
    await db_session.commit()

    # 3. Plan-poste : 2e plan sur la même instance equipe_poste chevauchant -> IntegrityError
    db_session.add(
        AffectationPlanPoste(
            plan_roulement_id=pr1_id,
            equipe_poste_id=ep1_id,
            equipe_id=t_id,
            poste_id=p1_id,
            date_debut=date(2026, 1, 1),
            date_fin=date(2026, 6, 30),
        )
    )
    await db_session.commit()

    db_session.add(
        AffectationPlanPoste(
            plan_roulement_id=pr2_id,
            equipe_poste_id=ep1_id,
            equipe_id=t_id,
            poste_id=p1_id,
            date_debut=date(2026, 6, 30),
            date_fin=None,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # Période consécutive (fin J, début J+1) acceptée pour plan-poste
    db_session.add(
        AffectationPlanPoste(
            plan_roulement_id=pr2_id,
            equipe_poste_id=ep1_id,
            equipe_id=t_id,
            poste_id=p1_id,
            date_debut=date(2026, 7, 1),
            date_fin=None,
        )
    )
    await db_session.commit()


async def _seed_affectations_context(db_session: AsyncSession) -> dict[str, int]:
    """Prépare deux services, départements, équipes, postes, agents et plans pour les tests API."""
    s1 = Service(code="S_A", nom="Alpha Service")
    s2 = Service(code="S_B", nom="Beta Service")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="D1", nom="Dept 1", service_id=s1.id, ordre=1)
    d2 = Departement(code="D2", nom="Dept 2", service_id=s2.id, ordre=2)
    db_session.add_all([d1, d2])
    await db_session.flush()

    t1 = Team(nom="Équipe A", departement_id=d1.id, ordre=1)
    t2 = Team(nom="Équipe B", departement_id=d2.id, ordre=2)
    p1 = Poste(nom="Chef de Quart")
    p2 = Poste(nom="Rondier")
    p3 = Poste(nom="Poste Isolé")
    u1 = User(matricule="AG01", nom="Martin", prenom="Alice", role=UserRole.agent)
    u2 = User(matricule="AG02", nom="Bernard", prenom="Luc", role=UserRole.agent)
    u3 = User(matricule="AG03", nom="Petit", prenom="Claire", role=UserRole.agent)
    pr1 = PlanRoulement(nom="Plan 3x8", service_id=s1.id, duree_semaines=3, sequence=[])
    pr2 = PlanRoulement(nom="Plan Jour", service_id=s2.id, duree_semaines=1, sequence=[])
    db_session.add_all([t1, t2, p1, p2, p3, u1, u2, u3, pr1, pr2])
    await db_session.flush()

    db_session.add_all(
        [
            EquipePoste(equipe_id=t1.id, poste_id=p1.id, ordre=1),
            EquipePoste(equipe_id=t1.id, poste_id=p2.id, ordre=2),
            EquipePoste(equipe_id=t2.id, poste_id=p1.id, ordre=1),
        ]
    )
    ids = {
        "s1": s1.id,
        "s2": s2.id,
        "d1": d1.id,
        "d2": d2.id,
        "t1": t1.id,
        "t2": t2.id,
        "p1": p1.id,
        "p2": p2.id,
        "p3": p3.id,
        "u1": u1.id,
        "u2": u2.id,
        "u3": u3.id,
        "pr1": pr1.id,
        "pr2": pr2.id,
    }
    await db_session.commit()
    return ids


async def test_affectations_agent_poste_crud_and_validations(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    ctx = await _seed_affectations_context(db_session)
    today = date.today()
    past_start = today - timedelta(days=30)
    past_end = today - timedelta(days=1)
    future_start = today + timedelta(days=10)
    future_end = today + timedelta(days=40)

    # Create active affectation
    create_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
            "date_fin": (today + timedelta(days=5)).isoformat(),
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["user_matricule"] == "AG01"
    assert created["service_id"] == ctx["s1"]
    assert created["service_nom"] == "Alpha Service"
    assert created["departement_id"] == ctx["d1"]
    assert created["equipe_id"] == ctx["t1"]
    assert created["poste_id"] == ctx["p1"]
    assert created["status"] == "active"
    assert created["active"] is True
    aff_id = created["id"]

    # Rattachement courant de User mis à jour
    u1 = await db_session.get(User, ctx["u1"])
    assert u1 is not None
    assert u1.service_id == ctx["s1"]
    assert u1.departement_id == ctx["d1"]
    assert u1.equipe_id == ctx["t1"]

    # Consecutive period (past ending yesterday, same user & slot) -> OK
    past_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": past_start.isoformat(),
            "date_fin": past_end.isoformat(),
        },
    )
    assert past_resp.status_code == 201
    assert past_resp.json()["status"] == "past"
    assert past_resp.json()["active"] is False

    # Consecutive upcoming period -> OK
    upcoming_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u2"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": future_start.isoformat(),
            "date_fin": future_end.isoformat(),
        },
    )
    assert upcoming_resp.status_code == 201
    assert upcoming_resp.json()["status"] == "upcoming"
    assert upcoming_resp.json()["active"] is False

    # Overlap on user -> 409 CONFLICT_OVERLAP
    user_overlap = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p2"],
            "date_debut": today.isoformat(),
            "date_fin": None,
        },
    )
    assert user_overlap.status_code == 409
    assert user_overlap.json()["code"] == "CONFLICT_OVERLAP"
    ov_debut = today.strftime("%d/%m/%Y")
    ov_fin = (today + timedelta(days=5)).strftime("%d/%m/%Y")
    assert user_overlap.json()["detail"] == (
        f"{created['user_prenom']} {created['user_nom']} est déjà affecté au poste « {created['poste_nom']} » "
        f"(équipe « {created['equipe_nom']} ») du {ov_debut} au {ov_fin}"
    )

    # Overlap on slot (equipe_id, poste_id) -> 409 CONFLICT_OVERLAP
    slot_overlap = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u3"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
            "date_fin": (today + timedelta(days=2)).isoformat(),
        },
    )
    assert slot_overlap.status_code == 409
    assert slot_overlap.json()["code"] == "CONFLICT_OVERLAP"

    # Validation date_fin < date_debut -> 422
    bad_dates = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u3"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p2"],
            "date_debut": today.isoformat(),
            "date_fin": past_end.isoformat(),
        },
    )
    assert bad_dates.status_code == 422

    # Poste non rattaché à l'équipe -> 404
    unattached = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u3"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p3"],
            "date_debut": today.isoformat(),
        },
    )
    assert unattached.status_code == 404

    # PUT update dates (close active -> past, or extend without overlap)
    upd_overlap = await api_client.put(
        f"/api/v1/admin/affectations/agent-poste/{aff_id}",
        headers=admin_auth_headers,
        json={
            "date_debut": today.isoformat(),
            "date_fin": future_start.isoformat(),
        },
    )
    assert upd_overlap.status_code == 409
    assert upd_overlap.json()["code"] == "CONFLICT_OVERLAP"

    # PUT date_debut: null -> 422
    null_debut = await api_client.put(
        f"/api/v1/admin/affectations/agent-poste/{aff_id}",
        headers=admin_auth_headers,
        json={"date_debut": None},
    )
    assert null_debut.status_code == 422

    upd_ok = await api_client.put(
        f"/api/v1/admin/affectations/agent-poste/{aff_id}",
        headers=admin_auth_headers,
        json={"date_fin": (today + timedelta(days=9)).isoformat()},
    )
    assert upd_ok.status_code == 200
    assert upd_ok.json()["date_fin"] == (today + timedelta(days=9)).isoformat()
    assert upd_ok.json()["status"] == "active"

    # DELETE
    del_resp = await api_client.delete(
        f"/api/v1/admin/affectations/agent-poste/{aff_id}",
        headers=admin_auth_headers,
    )
    assert del_resp.status_code == 204

    del_missing = await api_client.delete(
        f"/api/v1/admin/affectations/agent-poste/{aff_id}",
        headers=admin_auth_headers,
    )
    assert del_missing.status_code == 404


async def test_affectations_plan_poste_crud_and_filters(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    ctx = await _seed_affectations_context(db_session)
    today = date.today()

    # Plan d'un autre service -> 422 PLAN_ROULEMENT_SERVICE_MISMATCH
    mismatch = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": ctx["pr2"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
        },
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["code"] == "PLAN_ROULEMENT_SERVICE_MISMATCH"

    # Create active plan-poste
    p_active = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": ctx["pr1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": (today - timedelta(days=5)).isoformat(),
            "date_fin": (today + timedelta(days=5)).isoformat(),
        },
    )
    assert p_active.status_code == 201
    p_active_data = p_active.json()
    assert p_active_data["plan_roulement_nom"] == "Plan 3x8"
    assert p_active_data["plan_duree_semaines"] == 3
    assert p_active_data["status"] == "active"
    assert p_active_data["active"] is True

    # Create upcoming plan-poste on s2/t2/p1
    p_upcoming = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": ctx["pr2"],
            "equipe_id": ctx["t2"],
            "poste_id": ctx["p1"],
            "date_debut": (today + timedelta(days=1)).isoformat(),
            "date_fin": None,
        },
    )
    assert p_upcoming.status_code == 201
    assert p_upcoming.json()["status"] == "upcoming"

    # Overlap on same (equipe_id, poste_id) -> 409 CONFLICT_OVERLAP
    p_overlap = await api_client.post(
        "/api/v1/admin/affectations/plan-poste",
        headers=admin_auth_headers,
        json={
            "plan_roulement_id": ctx["pr1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
            "date_fin": None,
        },
    )
    assert p_overlap.status_code == 409
    assert p_overlap.json()["code"] == "CONFLICT_OVERLAP"

    # Also add one agent-poste for list filtering tests
    a_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p2"],
            "date_debut": (today - timedelta(days=10)).isoformat(),
            "date_fin": (today - timedelta(days=2)).isoformat(),
        },
    )
    assert a_resp.status_code == 201

    # GET all
    all_resp = await api_client.get(
        "/api/v1/admin/affectations", headers=admin_auth_headers
    )
    assert all_resp.status_code == 200
    all_body = all_resp.json()
    assert all_body["agent_postes"]["total"] == 1
    assert all_body["plan_postes"]["total"] == 2

    # GET kind=plan_poste -> agent_postes vide
    kind_plan = await api_client.get(
        "/api/v1/admin/affectations?kind=plan_poste", headers=admin_auth_headers
    )
    assert kind_plan.status_code == 200
    assert kind_plan.json()["agent_postes"]["total"] == 0
    assert kind_plan.json()["agent_postes"]["items"] == []
    assert kind_plan.json()["plan_postes"]["total"] == 2

    # GET kind=agent_poste -> plan_postes vide
    kind_agent = await api_client.get(
        "/api/v1/admin/affectations?kind=agent_poste", headers=admin_auth_headers
    )
    assert kind_agent.status_code == 200
    assert kind_agent.json()["plan_postes"]["total"] == 0
    assert kind_agent.json()["plan_postes"]["items"] == []
    assert kind_agent.json()["agent_postes"]["total"] == 1

    # Filtre service_id + status=active
    filtered = await api_client.get(
        f"/api/v1/admin/affectations?service_id={ctx['s1']}&status=active",
        headers=admin_auth_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["agent_postes"]["total"] == 0
    assert filtered.json()["plan_postes"]["total"] == 1

    # Filtre status=past
    past_list = await api_client.get(
        "/api/v1/admin/affectations?status=past", headers=admin_auth_headers
    )
    assert past_list.status_code == 200
    assert past_list.json()["agent_postes"]["total"] == 1
    assert past_list.json()["plan_postes"]["total"] == 0

    # Filtre search insensible à la casse (agent nom / plan nom)
    search_agent = await api_client.get(
        "/api/v1/admin/affectations?search=marTIN", headers=admin_auth_headers
    )
    assert search_agent.status_code == 200
    assert search_agent.json()["agent_postes"]["total"] == 1
    assert search_agent.json()["plan_postes"]["total"] == 0

    search_plan = await api_client.get(
        "/api/v1/admin/affectations?search=3X8", headers=admin_auth_headers
    )
    assert search_plan.status_code == 200
    assert search_plan.json()["plan_postes"]["total"] == 1

    # Filtre equipe_id
    by_team = await api_client.get(
        f"/api/v1/admin/affectations?equipe_id={ctx['t2']}",
        headers=admin_auth_headers,
    )
    assert by_team.status_code == 200
    assert by_team.json()["plan_postes"]["total"] == 1
    assert by_team.json()["plan_postes"]["items"][0]["equipe_nom"] == "Équipe B"

    # PUT plan-poste
    upd_plan = await api_client.put(
        f"/api/v1/admin/affectations/plan-poste/{p_active_data['id']}",
        headers=admin_auth_headers,
        json={"date_fin": (today + timedelta(days=12)).isoformat()},
    )
    assert upd_plan.status_code == 200
    assert upd_plan.json()["date_fin"] == (today + timedelta(days=12)).isoformat()

    # DELETE plan-poste
    del_plan = await api_client.delete(
        f"/api/v1/admin/affectations/plan-poste/{p_active_data['id']}",
        headers=admin_auth_headers,
    )
    assert del_plan.status_code == 204


async def test_affectations_rbac_non_admin_403(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _user_headers(db_session, "U_RBAC_AFF")

    get_resp = await api_client.get("/api/v1/admin/affectations", headers=headers)
    assert get_resp.status_code == 403
    assert get_resp.json()["code"] == "ADMIN_REQUIRED"

    post_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=headers,
        json={
            "user_id": 1,
            "equipe_id": 1,
            "poste_id": 1,
            "date_debut": date.today().isoformat(),
        },
    )
    assert post_resp.status_code == 403
    assert post_resp.json()["code"] == "ADMIN_REQUIRED"


async def test_affectations_vacant_placeholder_multi_poste_and_slot_guard(
    api_client: httpx.AsyncClient,
    admin_auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    """Poste Vacant peut être affecté à plusieurs postes/équipes simultanément sans muter son service_id."""
    ctx = await _seed_affectations_context(db_session)
    vacant = await seed_vacant_agent(db_session)
    today = date.today()

    # 1. Affectation sur équipe 1 / poste 1 -> 201
    r1 = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": vacant.id,
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
        },
    )
    assert r1.status_code == 201

    # 2. Affectation simultanée sur équipe 1 / poste 2 -> 201 (pas de conflit user_id)
    r2 = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": vacant.id,
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p2"],
            "date_debut": today.isoformat(),
        },
    )
    assert r2.status_code == 201

    # 3. Affectation simultanée sur équipe 2 / poste 1 -> 201
    r3 = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": vacant.id,
            "equipe_id": ctx["t2"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
        },
    )
    assert r3.status_code == 201

    # user.service_id / departement_id / equipe_id restent None
    await db_session.refresh(vacant)
    assert vacant.service_id is None
    assert vacant.departement_id is None
    assert vacant.equipe_id is None

    # 4. Double affectation sur le même (equipe_id, poste_id) -> 409 CONFLICT_OVERLAP
    dup_slot = await api_client.post(
        "/api/v1/admin/affectations/agent-poste",
        headers=admin_auth_headers,
        json={
            "user_id": ctx["u1"],
            "equipe_id": ctx["t1"],
            "poste_id": ctx["p1"],
            "date_debut": today.isoformat(),
        },
    )
    assert dup_slot.status_code == 409
    assert dup_slot.json()["code"] == "CONFLICT_OVERLAP"
