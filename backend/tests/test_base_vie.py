"""Tests DB (contraintes GiST), API CRUD, génération auto, RBAC et export Base Vie (Bloc 6.3)."""
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentChambre,
    AffectationAgentPoste,
    Assignment,
    AssignmentStatut,
    Chambre,
    DemiJournee,
    Departement,
    MiseABlanc,
    MiseABlancStatut,
    Poste,
    Service,
    ShiftType,
    Team,
    User,
    UserRole,
)
from app.routers.export import _fetch_base_vie_rows


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_base_vie_env(db_session: AsyncSession) -> dict:
    """Construit un environnement complet multi-services / multi-équipes pour le Bloc 6.3."""
    s1 = Service(code="BV_S1", nom="Centrale Nord")
    s2 = Service(code="BV_S2", nom="Centrale Sud")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="BV_D1", nom="Exploitation", service_id=s1.id, ordre=1)
    d2 = Departement(code="BV_D2", nom="Maintenance", service_id=s2.id, ordre=1)
    db_session.add_all([d1, d2])
    await db_session.flush()

    t1 = Team(nom="Quart A", departement_id=d1.id, ordre=1, couleur="#2563EB")
    t1_b = Team(nom="Quart B", departement_id=d1.id, ordre=2, couleur="#10B981")
    t2 = Team(nom="Équipe Sud", departement_id=d2.id, ordre=1, couleur="#EF4444")
    db_session.add_all([t1, t1_b, t2])
    await db_session.flush()

    poste_op = Poste(nom="Opérateur")
    db_session.add(poste_op)
    await db_session.flush()

    admin = User(matricule="BV_ADM", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="BV_CAD1",
        nom="Cadre",
        prenom="Nord",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_t1 = User(
        matricule="BV_MGR1",
        nom="Manager",
        prenom="QuartA",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_1 = User(
        matricule="BV_AG1",
        nom="Dupont",
        prenom="Alice",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_2 = User(
        matricule="BV_AG2",
        nom="Martin",
        prenom="Bob",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_b.id,
    )
    agent_no_chambre = User(
        matricule="BV_AG3",
        nom="Bernard",
        prenom="Luc",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_s2 = User(
        matricule="BV_AG_S2",
        nom="Durand",
        prenom="Claire",
        role=UserRole.agent,
        service_id=s2.id,
        departement_id=d2.id,
        equipe_id=t2.id,
    )
    db_session.add_all(
        [admin, cadre_s1, mgr_t1, agent_1, agent_2, agent_no_chambre, agent_s2]
    )
    await db_session.flush()
    t1.manager_id = mgr_t1.id
    vacant = await seed_vacant_agent(db_session)

    st_jt = ShiftType(
        code="JT",
        nom="Jour travaillé",
        couleur="#2563EB",
        utilisable_dans_roulement=True,
        est_heure_repos=False,
    )
    st_cp = ShiftType(
        code="CP",
        nom="Congé payé",
        couleur="#22C55E",
        utilisable_dans_roulement=False,
        est_heure_repos=True,
    )
    db_session.add_all([st_jt, st_cp])
    await db_session.flush()

    ch_101 = Chambre(nom="Chambre 101", service_id=s1.id, actif=True)
    ch_102 = Chambre(nom="Chambre 102", service_id=s1.id, actif=True)
    ch_inact = Chambre(nom="Chambre 103 (Hors service)", service_id=s1.id, actif=False)
    ch_s2 = Chambre(nom="Chambre 201", service_id=s2.id, actif=True)
    db_session.add_all([ch_101, ch_102, ch_inact, ch_s2])
    await db_session.flush()

    aff_1 = AffectationAgentChambre(
        user_id=agent_1.id,
        chambre_id=ch_101.id,
        date_debut=date(2026, 8, 1),
        date_fin=None,
    )
    aff_2 = AffectationAgentChambre(
        user_id=agent_2.id,
        chambre_id=ch_102.id,
        date_debut=date(2026, 8, 1),
        date_fin=None,
    )
    aff_s2 = AffectationAgentChambre(
        user_id=agent_s2.id,
        chambre_id=ch_s2.id,
        date_debut=date(2026, 8, 1),
        date_fin=None,
    )
    db_session.add_all([aff_1, aff_2, aff_s2])
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d2": d2,
        "t1": t1,
        "t1_b": t1_b,
        "t2": t2,
        "poste_op": poste_op,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "mgr_t1": mgr_t1,
        "agent_1": agent_1,
        "agent_2": agent_2,
        "agent_no_chambre": agent_no_chambre,
        "agent_s2": agent_s2,
        "vacant": vacant,
        "st_jt": st_jt,
        "st_cp": st_cp,
        "ch_101": ch_101,
        "ch_102": ch_102,
        "ch_inact": ch_inact,
        "ch_s2": ch_s2,
    }


@pytest.mark.asyncio
async def test_chambres_crud_filters_pagination_uniqueness_and_in_use(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    admin_auth_headers: dict[str, str],
) -> None:
    """Teste le CRUD complet des chambres : unicité, filtres, pagination et 409 CONFLICT_IN_USE."""
    s1 = Service(code="CH_S1", nom="Doniambo")
    s2 = Service(code="CH_S2", nom="Prony")
    db_session.add_all([s1, s2])
    await db_session.flush()
    ag = User(
        matricule="CH_AG1",
        nom="Dupont",
        prenom="Jean",
        role=UserRole.agent,
        service_id=s1.id,
    )
    db_session.add(ag)
    await db_session.commit()
    s1_id, s2_id, ag_id = s1.id, s2.id, ag.id

    # Création
    c1 = await api_client.post(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        json={"nom": "  Bungalow A1  ", "service_id": s1_id, "actif": True},
    )
    assert c1.status_code == 201
    ch1 = c1.json()
    assert ch1["nom"] == "Bungalow A1"
    assert ch1["service_nom"] == "Doniambo"
    assert ch1["service_code"] == "CH_S1"
    assert ch1["actif"] is True

    # Doublon (service_id, nom) -> 409 CONFLICT_DUPLICATE
    dup = await api_client.post(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        json={"nom": "Bungalow A1", "service_id": s1_id},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT_DUPLICATE"

    # Même nom sur un autre service -> 201
    c_other = await api_client.post(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        json={"nom": "Bungalow A1", "service_id": s2_id, "actif": False},
    )
    assert c_other.status_code == 201
    ch_other = c_other.json()

    # Seconde chambre sur s1 pour pagination/search
    c2 = await api_client.post(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        json={"nom": "Studio B2", "service_id": s1_id, "actif": False},
    )
    assert c2.status_code == 201
    ch2 = c2.json()

    # GET /{id}
    get_resp = await api_client.get(
        f"/api/v1/admin/chambres/{ch1['id']}",
        headers=admin_auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["nom"] == "Bungalow A1"

    # Filtres + pagination
    list_resp = await api_client.get(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        params={"service_id": s1_id, "actif": False, "search": "studio"},
    )
    assert list_resp.status_code == 200
    data = list_resp.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == ch2["id"]

    page_resp = await api_client.get(
        "/api/v1/admin/chambres",
        headers=admin_auth_headers,
        params={"service_id": s1_id, "page": 1, "page_size": 1},
    )
    assert page_resp.status_code == 200
    assert page_resp.json()["total"] == 2
    assert len(page_resp.json()["items"]) == 1

    # PUT /{id}
    put_resp = await api_client.put(
        f"/api/v1/admin/chambres/{ch2['id']}",
        headers=admin_auth_headers,
        json={"nom": "Studio B2 Rénové", "actif": True},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["nom"] == "Studio B2 Rénové"
    assert put_resp.json()["actif"] is True

    # PUT doublon -> 409
    put_dup = await api_client.put(
        f"/api/v1/admin/chambres/{ch2['id']}",
        headers=admin_auth_headers,
        json={"nom": "Bungalow A1"},
    )
    assert put_dup.status_code == 409
    assert put_dup.json()["code"] == "CONFLICT_DUPLICATE"

    # DELETE bloqué par AffectationAgentChambre -> 409 CONFLICT_IN_USE
    aff_resp = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": ag_id,
            "chambre_id": ch1["id"],
            "date_debut": "2026-09-01",
        },
    )
    assert aff_resp.status_code == 201
    aff_id = aff_resp.json()["id"]

    del_in_use = await api_client.delete(
        f"/api/v1/admin/chambres/{ch1['id']}",
        headers=admin_auth_headers,
    )
    assert del_in_use.status_code == 409
    assert del_in_use.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "affectations_agent_chambre"
        for grp in del_in_use.json()["context"]["links"]
    )

    # DELETE libre sur ch_other -> 204
    del_ok = await api_client.delete(
        f"/api/v1/admin/chambres/{ch_other['id']}",
        headers=admin_auth_headers,
    )
    assert del_ok.status_code == 204

    # Suppression affectation puis mise à blanc liée -> 409 CONFLICT_IN_USE sur MiseABlanc
    await api_client.delete(
        f"/api/v1/admin/affectations/agent-chambre/{aff_id}",
        headers=admin_auth_headers,
    )
    mab_resp = await api_client.post(
        "/api/v1/base-vie/mises-a-blanc",
        headers=admin_auth_headers,
        json={
            "chambre_id": ch1["id"],
            "service_id": s1_id,
            "date": "2026-09-05",
            "user_id": ag_id,
        },
    )
    assert mab_resp.status_code == 201
    mab_id = mab_resp.json()["id"]

    del_mab_use = await api_client.delete(
        f"/api/v1/admin/chambres/{ch1['id']}",
        headers=admin_auth_headers,
    )
    assert del_mab_use.status_code == 409
    assert del_mab_use.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "mises_a_blanc"
        for grp in del_mab_use.json()["context"]["links"]
    )

    # Après suppression de la mise à blanc, suppression chambre OK -> 204
    await api_client.delete(
        f"/api/v1/base-vie/mises-a-blanc/{mab_id}",
        headers=admin_auth_headers,
    )
    del_ch1 = await api_client.delete(
        f"/api/v1/admin/chambres/{ch1['id']}",
        headers=admin_auth_headers,
    )
    assert del_ch1.status_code == 204


@pytest.mark.asyncio
async def test_affectation_agent_chambre_gist_db_constraints_and_api(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    admin_auth_headers: dict[str, str],
) -> None:
    """Teste les 2 contraintes GiST (agent ET chambre) au niveau PostgreSQL (23P01) et API (409), le rejet POSTE_VACANT (422) et la contiguïté."""
    svc = Service(code="GIST_S", nom="Service GiST")
    db_session.add(svc)
    await db_session.flush()

    u1 = User(matricule="GIST_U1", nom="Alpha", prenom="One", service_id=svc.id)
    u2 = User(matricule="GIST_U2", nom="Beta", prenom="Two", service_id=svc.id)
    c1 = Chambre(nom="Chambre 1", service_id=svc.id)
    c2 = Chambre(nom="Chambre 2", service_id=svc.id)
    db_session.add_all([u1, u2, c1, c2])
    await db_session.flush()
    vacant = await seed_vacant_agent(db_session)
    await db_session.commit()

    u1_id, u2_id, c1_id, c2_id, vacant_id = u1.id, u2.id, c1.id, c2.id, vacant.id

    # 1. Niveau DB direct : GiST sur user_id (u1 sur c1 et c2 sur périodes qui se chevauchent) -> 23P01
    db_session.add(
        AffectationAgentChambre(
            user_id=u1_id,
            chambre_id=c1_id,
            date_debut=date(2026, 6, 1),
            date_fin=date(2026, 6, 15),
        )
    )
    await db_session.commit()

    db_session.add(
        AffectationAgentChambre(
            user_id=u1_id,
            chambre_id=c2_id,
            date_debut=date(2026, 6, 10),
            date_fin=date(2026, 6, 20),
        )
    )
    with pytest.raises(IntegrityError) as exc_user_gist:
        await db_session.commit()
    assert exc_user_gist.value.orig.pgcode == "23P01"
    await db_session.rollback()

    # 2. Niveau DB direct : GiST sur chambre_id (u2 dans c1 sur période qui chevauche u1) -> 23P01
    db_session.add(
        AffectationAgentChambre(
            user_id=u2_id,
            chambre_id=c1_id,
            date_debut=date(2026, 6, 15),
            date_fin=date(2026, 6, 30),
        )
    )
    with pytest.raises(IntegrityError) as exc_room_gist:
        await db_session.commit()
    assert exc_room_gist.value.orig.pgcode == "23P01"
    await db_session.rollback()

    # 3. API : chevauchement agent -> 409 CONFLICT_OVERLAP
    r_ov_user = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u1_id,
            "chambre_id": c2_id,
            "date_debut": "2026-06-15",
            "date_fin": "2026-06-25",
        },
    )
    assert r_ov_user.status_code == 409
    assert r_ov_user.json()["code"] == "CONFLICT_OVERLAP"

    # 4. API : chevauchement chambre -> 409 CONFLICT_OVERLAP
    r_ov_room = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u2_id,
            "chambre_id": c1_id,
            "date_debut": "2026-06-05",
            "date_fin": "2026-06-12",
        },
    )
    assert r_ov_room.status_code == 409
    assert r_ov_room.json()["code"] == "CONFLICT_OVERLAP"

    # 5. API : contiguïté acceptée (fin 2026-06-15, début 2026-06-16)
    r_contig_user = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u1_id,
            "chambre_id": c2_id,
            "date_debut": "2026-06-16",
            "date_fin": "2026-06-30",
        },
    )
    assert r_contig_user.status_code == 201

    r_contig_room = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u2_id,
            "chambre_id": c1_id,
            "date_debut": "2026-06-16",
        },
    )
    assert r_contig_room.status_code == 201
    aff_u2_id = r_contig_room.json()["id"]

    # 6. Rejet POSTE_VACANT -> 422 VACANT_AGENT_NOT_ALLOWED
    r_vacant = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": vacant_id,
            "chambre_id": c2_id,
            "date_debut": "2026-07-01",
        },
    )
    assert r_vacant.status_code == 422
    assert r_vacant.json()["code"] == "VACANT_AGENT_NOT_ALLOWED"

    # 7. date_fin < date_debut -> 422
    r_bad_dates = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u1_id,
            "chambre_id": c2_id,
            "date_debut": "2026-07-10",
            "date_fin": "2026-07-05",
        },
    )
    assert r_bad_dates.status_code == 422

    # 8. PUT + filtre status (past) + DELETE (clôturer aff_u2_id libère c1_id après 2026-07-15)
    put_aff = await api_client.put(
        f"/api/v1/admin/affectations/agent-chambre/{aff_u2_id}",
        headers=admin_auth_headers,
        json={"date_fin": "2026-07-15"},
    )
    assert put_aff.status_code == 200
    assert put_aff.json()["date_fin"] == "2026-07-15"

    today = date.today()
    past_aff = await api_client.post(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        json={
            "user_id": u1_id,
            "chambre_id": c1_id,
            "date_debut": (today - timedelta(days=20)).isoformat(),
            "date_fin": (today - timedelta(days=10)).isoformat(),
        },
    )
    assert past_aff.status_code == 201

    list_past = await api_client.get(
        "/api/v1/admin/affectations/agent-chambre",
        headers=admin_auth_headers,
        params={"status": "past", "user_id": u1_id},
    )
    assert list_past.status_code == 200
    assert any(it["id"] == past_aff.json()["id"] for it in list_past.json()["items"])

    del_aff = await api_client.delete(
        f"/api/v1/admin/affectations/agent-chambre/{aff_u2_id}",
        headers=admin_auth_headers,
    )
    assert del_aff.status_code == 204


@pytest.mark.asyncio
async def test_base_vie_generation_logic_dry_run_idempotence_and_manual_preservation(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste la génération des mises à blanc : veille d'arrivée, bord date_fin+1, séjour continu, skipped_no_chambre, dry_run, idempotence et préservation manuelle."""
    env = await _seed_base_vie_env(db_session)
    s1 = env["s1"]
    t1 = env["t1"]
    t1_b = env["t1_b"]
    a1 = env["agent_1"]
    a2 = env["agent_2"]
    a_no_ch = env["agent_no_chambre"]
    st_jt = env["st_jt"]
    st_cp = env["st_cp"]

    # Période testée : 2026-09-01 .. 2026-09-10
    # Agent 1 (Chambre 101) :
    # - travaille le 2026-09-01 (arrivée 09-01 -> veille 08-31 hors plage => pas générée)
    # - travaille 09-04, 09-05, 09-06 (séjour continu -> une seule arrivée le 09-04 => nettoyage le 09-03)
    # - CP (repos) le 09-08, travaille le 09-11 (bord date_fin + 1 !) -> arrivée le 09-11 => nettoyage le 09-10 !
    # - un créneau annulé le 09-09 ignoré
    # Agent 2 (Chambre 102, équipe t1_b) :
    # - travaille le 09-02 => arrivée 09-02 => nettoyage le 09-01
    # Agent 3 (sans chambre) :
    # - travaille le 09-05 => arrivée 09-05 => veille 09-04 comptée dans total_targeted & skipped_no_chambre
    # Vacant placeholder : ignoré
    db_session.add_all(
        [
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 6),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.realise,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_cp.id,
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 9),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.annule,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 9, 11),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=a2.id,
                equipe_id=t1_b.id,
                date=date(2026, 9, 2),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=a_no_ch.id,
                equipe_id=t1.id,
                date=date(2026, 9, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=env["vacant"].id,
                equipe_id=t1.id,
                date=date(2026, 9, 7),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.planifie,
            ),
        ]
    )
    await db_session.commit()

    headers = _auth_headers(env["admin"])
    gen_payload = {
        "service_id": s1.id,
        "date_debut": "2026-09-01",
        "date_fin": "2026-09-10",
    }

    # 1. Dry-run : aucune écriture en base
    dry_resp = await api_client.post(
        "/api/v1/base-vie/generate",
        headers=headers,
        json={**gen_payload, "dry_run": True},
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True
    assert dry_data["total_targeted"] == 4  # a1(09-03, 09-10), a2(09-01), a_no_ch(09-04)
    assert dry_data["skipped_no_chambre"] == 1
    assert dry_data["to_create"] == 3
    assert dry_data["to_update"] == 0
    assert dry_data["to_delete"] == 0
    assert dry_data["preserved"] == 0

    count_after_dry = int(
        (await db_session.execute(select(func.count(MiseABlanc.id)))).scalar_one()
    )
    assert count_after_dry == 0

    # 2. Génération réelle
    gen_resp = await api_client.post(
        "/api/v1/base-vie/generate",
        headers=headers,
        json=gen_payload,
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["dry_run"] is False
    assert gen_data["to_create"] == 3
    assert gen_data["skipped_no_chambre"] == 1
    assert gen_data["total_targeted"] == 4

    list_resp = await api_client.get(
        "/api/v1/base-vie/mises-a-blanc",
        headers=headers,
        params={
            "service_id": s1.id,
            "date_debut": "2026-09-01",
            "date_fin": "2026-09-10",
        },
    )
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 3
    assert [(it["date"], it["chambre_nom"], it["user_id"]) for it in items] == [
        ("2026-09-01", "Chambre 102", a2.id),
        ("2026-09-03", "Chambre 101", a1.id),
        ("2026-09-10", "Chambre 101", a1.id),
    ]
    assert all(it["statut"] == "planifie" and it["is_manual"] is False for it in items)

    # 3. Idempotence
    idem_resp = await api_client.post(
        "/api/v1/base-vie/generate",
        headers=headers,
        json=gen_payload,
    )
    assert idem_resp.status_code == 200
    idem = idem_resp.json()
    assert idem["to_create"] == 0
    assert idem["to_update"] == 0
    assert idem["to_delete"] == 0

    # 4. Modification manuelle sur 2026-09-03 -> is_manual=True
    mab_03_id = items[1]["id"]
    upd_resp = await api_client.put(
        f"/api/v1/base-vie/mises-a-blanc/{mab_03_id}",
        headers=headers,
        json={"statut": "realise", "commentaire": "Nettoyage fait à 14h"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["is_manual"] is True
    assert upd_resp.json()["statut"] == "realise"

    # Régénération avec conserver_modifications=True -> preserved=1
    pres_resp = await api_client.post(
        "/api/v1/base-vie/generate",
        headers=headers,
        json={**gen_payload, "conserver_modifications": True},
    )
    assert pres_resp.status_code == 200
    assert pres_resp.json()["preserved"] == 1
    assert pres_resp.json()["to_update"] == 0

    # Régénération avec conserver_modifications=False -> réinitialise la ligne manuelle
    ovw_resp = await api_client.post(
        "/api/v1/base-vie/generate",
        headers=headers,
        json={**gen_payload, "conserver_modifications": False},
    )
    assert ovw_resp.status_code == 200
    assert ovw_resp.json()["preserved"] == 0
    assert ovw_resp.json()["to_update"] == 1

    # Vérifie que la ligne 2026-09-03 est repassée en planifie + is_manual=False
    check_resp = await api_client.get(
        "/api/v1/base-vie/mises-a-blanc",
        headers=headers,
        params={
            "service_id": s1.id,
            "date_debut": "2026-09-03",
            "date_fin": "2026-09-03",
        },
    )
    assert check_resp.status_code == 200
    assert check_resp.json()[0]["statut"] == "planifie"
    assert check_resp.json()[0]["is_manual"] is False


@pytest.mark.asyncio
async def test_mise_a_blanc_manual_crud_and_duplicate_conflict(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste le CRUD manuel des mises à blanc : 201, 409 doublon (chambre_id, date), PUT statuts, DELETE."""
    env = await _seed_base_vie_env(db_session)
    s1_id = env["s1"].id
    ch1_id = env["ch_101"].id
    a1_id = env["agent_1"].id
    headers = _auth_headers(env["admin"])

    c_resp = await api_client.post(
        "/api/v1/base-vie/mises-a-blanc",
        headers=headers,
        json={
            "chambre_id": ch1_id,
            "service_id": s1_id,
            "date": "2026-10-05",
            "user_id": a1_id,
            "statut": "planifie",
            "commentaire": "  Prévoir draps neufs  ",
        },
    )
    assert c_resp.status_code == 201
    created = c_resp.json()
    assert created["is_manual"] is True
    assert created["commentaire"] == "Prévoir draps neufs"
    assert created["chambre_nom"] == "Chambre 101"
    assert created["user_matricule"] == "BV_AG1"

    # Doublon (chambre_id, date) -> 409 CONFLICT_DUPLICATE
    dup_resp = await api_client.post(
        "/api/v1/base-vie/mises-a-blanc",
        headers=headers,
        json={
            "chambre_id": ch1_id,
            "service_id": s1_id,
            "date": "2026-10-05",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"

    # PUT vers annule + user_id=None
    put_resp = await api_client.put(
        f"/api/v1/base-vie/mises-a-blanc/{created['id']}",
        headers=headers,
        json={"statut": "annule", "user_id": None, "commentaire": "Séjour reporté"},
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert updated["statut"] == "annule"
    assert updated["user_id"] is None
    assert updated["user_matricule"] is None
    assert updated["is_manual"] is True

    # Filtre statut=annule
    filt_resp = await api_client.get(
        "/api/v1/base-vie/mises-a-blanc",
        headers=headers,
        params={
            "service_id": s1_id,
            "statut": "annule",
            "date_debut": "2026-10-01",
            "date_fin": "2026-10-31",
        },
    )
    assert filt_resp.status_code == 200
    assert len(filt_resp.json()) == 1
    assert filt_resp.json()[0]["id"] == created["id"]

    # DELETE -> 204
    del_resp = await api_client.delete(
        f"/api/v1/base-vie/mises-a-blanc/{created['id']}",
        headers=headers,
    )
    assert del_resp.status_code == 204


@pytest.mark.asyncio
async def test_base_vie_rbac_strict(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste le RBAC strict (401/403) sur l'admin Base Vie et les endpoints métier."""
    env = await _seed_base_vie_env(db_session)
    s1_id = env["s1"].id
    s2_id = env["s2"].id
    t1_id = env["t1"].id
    t1_b_id = env["t1_b"].id
    ch_101_id = env["ch_101"].id
    ch_102_id = env["ch_102"].id
    a1_id = env["agent_1"].id
    a2_id = env["agent_2"].id

    mab_a1 = MiseABlanc(
        chambre_id=ch_101_id,
        service_id=s1_id,
        user_id=a1_id,
        date=date(2026, 9, 10),
        statut=MiseABlancStatut.planifie,
    )
    mab_a2 = MiseABlanc(
        chambre_id=ch_102_id,
        service_id=s1_id,
        user_id=a2_id,
        date=date(2026, 9, 11),
        statut=MiseABlancStatut.planifie,
    )
    db_session.add_all([mab_a1, mab_a2])
    await db_session.commit()
    mab_a1_id, mab_a2_id = mab_a1.id, mab_a2.id

    # Non authentifié -> 401
    assert (await api_client.get("/api/v1/admin/chambres")).status_code == 401
    assert (await api_client.get("/api/v1/base-vie/mises-a-blanc")).status_code == 401

    # Agent : interdit sur admin, interdit en écriture/génération, lecture soi-même uniquement
    ag_headers = _auth_headers(env["agent_1"])
    assert (
        await api_client.get("/api/v1/admin/chambres", headers=ag_headers)
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/base-vie/generate",
            headers=ag_headers,
            json={"service_id": s1_id, "date_debut": "2026-09-01", "date_fin": "2026-09-15"},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/base-vie/mises-a-blanc",
            headers=ag_headers,
            json={
                "chambre_id": ch_101_id,
                "service_id": s1_id,
                "date": "2026-09-20",
                "user_id": a1_id,
            },
        )
    ).status_code == 403
    assert (
        await api_client.put(
            f"/api/v1/base-vie/mises-a-blanc/{mab_a1_id}",
            headers=ag_headers,
            json={"statut": "realise"},
        )
    ).status_code == 403
    assert (
        await api_client.delete(
            f"/api/v1/base-vie/mises-a-blanc/{mab_a1_id}",
            headers=ag_headers,
        )
    ).status_code == 403
    assert (
        await api_client.get(
            "/api/v1/base-vie/mises-a-blanc",
            headers=ag_headers,
            params={"user_id": a2_id, "date_debut": "2026-09-01", "date_fin": "2026-09-30"},
        )
    ).status_code == 403

    r_ag_list = await api_client.get(
        "/api/v1/base-vie/mises-a-blanc",
        headers=ag_headers,
        params={"date_debut": "2026-09-01", "date_fin": "2026-09-30"},
    )
    assert r_ag_list.status_code == 200
    assert [it["id"] for it in r_ag_list.json()] == [mab_a1_id]

    # Manager : limité à son équipe t1
    mgr_headers = _auth_headers(env["mgr_t1"])
    r_mgr_list = await api_client.get(
        "/api/v1/base-vie/mises-a-blanc",
        headers=mgr_headers,
        params={"date_debut": "2026-09-01", "date_fin": "2026-09-30"},
    )
    assert r_mgr_list.status_code == 200
    assert [it["id"] for it in r_mgr_list.json()] == [mab_a1_id]

    assert (
        await api_client.put(
            f"/api/v1/base-vie/mises-a-blanc/{mab_a2_id}",
            headers=mgr_headers,
            json={"statut": "realise"},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/base-vie/generate",
            headers=mgr_headers,
            json={
                "service_id": s1_id,
                "date_debut": "2026-09-01",
                "date_fin": "2026-09-10",
                "equipe_ids": [t1_b_id],
            },
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/base-vie/generate",
            headers=mgr_headers,
            json={
                "service_id": s1_id,
                "date_debut": "2026-09-01",
                "date_fin": "2026-09-10",
                "equipe_ids": [t1_id],
            },
        )
    ).status_code == 200

    # Cadre : limité à son service s1
    cad_headers = _auth_headers(env["cadre_s1"])
    assert (
        await api_client.get(
            "/api/v1/base-vie/mises-a-blanc",
            headers=cad_headers,
            params={"service_id": s2_id},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/base-vie/generate",
            headers=cad_headers,
            json={"service_id": s2_id, "date_debut": "2026-09-01", "date_fin": "2026-09-10"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_export_pdf_base_vie_with_real_chambre_and_persisted_mise_a_blanc(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste l'export PDF type=base-vie avec AffectationAgentChambre, MiseABlanc persistée et fallback."""
    env = await _seed_base_vie_env(db_session)
    a1 = env["agent_1"]
    a_no_ch = env["agent_no_chambre"]
    t1 = env["t1"]
    st_jt = env["st_jt"]

    db_session.add_all(
        [
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                poste_id=env["poste_op"].id,
                date=date(2026, 9, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a_no_ch.id,
                equipe_id=t1.id,
                poste_id=env["poste_op"].id,
                date=date(2026, 9, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            MiseABlanc(
                chambre_id=env["ch_101"].id,
                service_id=env["s1"].id,
                user_id=a1.id,
                date=date(2026, 9, 9),
                statut=MiseABlancStatut.realise,
            ),
        ]
    )
    await db_session.commit()

    _scope, rows = await _fetch_base_vie_rows(
        db_session,
        env["admin"],
        start_date=date(2026, 9, 9),
        end_date=date(2026, 9, 10),
        service_id=env["s1"].id,
        departement_id=None,
        equipe_id=t1.id,
        poste_id=None,
        user_id=None,
    )
    mab_rows = [r for r in rows if "blanc" in r["statut"].lower()]
    pres_a1 = [
        r
        for r in rows
        if r["statut"] == "Présence" and r["agent"] == "Dupont Alice"
    ]
    pres_no_ch = [
        r
        for r in rows
        if r["statut"] == "Présence" and r["agent"] == "Bernard Luc"
    ]

    assert len(mab_rows) == 1
    assert mab_rows[0]["n_chambre"] == "Chambre 101"
    assert mab_rows[0]["statut"] == "Mise à blanc (Réalisée)"
    assert len(pres_a1) == 1
    assert pres_a1[0]["n_chambre"] == "Chambre 101"
    assert len(pres_no_ch) == 1
    assert pres_no_ch[0]["n_chambre"] is None  # fallback pdf_export -> "Non renseignée (Phase 6)"

    pdf_resp = await api_client.get(
        "/api/v1/export/pdf",
        headers=_auth_headers(env["admin"]),
        params={
            "type": "base-vie",
            "service_id": env["s1"].id,
            "equipe_id": t1.id,
            "start_date": "2026-09-09",
            "end_date": "2026-09-10",
        },
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_delete_service_and_agent_conflict_in_use_with_base_vie(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste 409 CONFLICT_IN_USE lors de la suppression d'un service ou agent lié à la Base Vie."""
    svc = Service(code="BV_DEL_S", nom="Service Base Vie")
    db_session.add(svc)
    await db_session.flush()

    ch = Chambre(nom="Chambre Liée", service_id=svc.id, actif=True)
    agent = User(matricule="BV_DEL_AG", nom="Test", prenom="User", role=UserRole.agent)
    admin = User(matricule="BV_DEL_ADM", nom="Adm", prenom="Root", role=UserRole.admin)
    db_session.add_all([ch, agent, admin])
    await db_session.flush()

    db_session.add(
        AffectationAgentChambre(
            user_id=agent.id,
            chambre_id=ch.id,
            date_debut=date(2026, 11, 1),
        )
    )
    db_session.add(
        MiseABlanc(
            chambre_id=ch.id,
            service_id=svc.id,
            user_id=agent.id,
            date=date(2026, 11, 2),
            statut=MiseABlancStatut.planifie,
        )
    )
    await db_session.commit()
    svc_id, agent_id = svc.id, agent.id
    headers = _auth_headers(admin)

    r_svc = await api_client.delete(
        f"/api/v1/admin/services/{svc_id}",
        headers=headers,
    )
    assert r_svc.status_code == 409
    assert r_svc.json()["code"] == "CONFLICT_IN_USE"
    svc_link_types = {grp["type"] for grp in r_svc.json()["context"]["links"]}
    assert {"chambres", "mises_a_blanc"}.issubset(svc_link_types)

    r_agent = await api_client.delete(
        f"/api/v1/admin/agents/{agent_id}",
        headers=headers,
    )
    assert r_agent.status_code == 409
    assert r_agent.json()["code"] == "CONFLICT_IN_USE"
    ag_link_types = {grp["type"] for grp in r_agent.json()["context"]["links"]}
    assert {"affectations_agent_chambre", "mises_a_blanc"}.issubset(ag_link_types)
