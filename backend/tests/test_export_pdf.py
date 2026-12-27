"""Tests unitaires et d'intégration pour l'export PDF (Bloc 5.2)."""
import re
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
    Poste,
    Service,
    ShiftType,
    Team,
    TypeJourFerie,
    User,
    UserRole,
)


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_export_env(db_session: AsyncSession) -> dict:
    """Construit un environnement multi-services pour tester les exports PDF."""
    s1 = Service(code="SVC1", nom="Production Nord")
    s2 = Service(code="SVC2", nom="Maintenance Sud")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="DEP1", nom="Conduite", service_id=s1.id, ordre=1)
    d2 = Departement(code="DEP2", nom="Électricité", service_id=s2.id, ordre=1)
    db_session.add_all([d1, d2])
    await db_session.flush()

    t1 = Team(nom="Quart A", departement_id=d1.id, ordre=1, couleur="#2563EB")
    t1_b = Team(nom="Quart B", departement_id=d1.id, ordre=2, couleur="#10B981")
    t2 = Team(nom="Équipe Sud", departement_id=d2.id, ordre=1, couleur="#EF4444")
    db_session.add_all([t1, t1_b, t2])
    await db_session.flush()

    poste_chef = Poste(nom="Chef de quart")
    db_session.add(poste_chef)
    await db_session.flush()

    admin = User(matricule="EXP_ADM", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="EXP_CAD1",
        nom="Cadre",
        prenom="Nord",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_t1 = User(
        matricule="EXP_MGR1",
        nom="Manager",
        prenom="QuartA",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_1 = User(
        matricule="EXP_AG1",
        nom="Dupont",
        prenom="Alice",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_2 = User(
        matricule="EXP_AG2",
        nom="Martin",
        prenom="Bob",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_b.id,
    )
    agent_s2 = User(
        matricule="EXP_AG3",
        nom="Durand",
        prenom="Claire",
        role=UserRole.agent,
        service_id=s2.id,
        departement_id=d2.id,
        equipe_id=t2.id,
    )
    db_session.add_all([admin, cadre_s1, mgr_t1, agent_1, agent_2, agent_s2])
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

    ep_chef = EquipePoste(equipe_id=t1.id, poste_id=poste_chef.id, ordre=10)
    db_session.add(ep_chef)
    await db_session.flush()

    db_session.add(
        AffectationAgentPoste(
            user_id=agent_1.id,
            equipe_poste_id=ep_chef.id,
            equipe_id=t1.id,
            poste_id=poste_chef.id,
            date_debut=date(2026, 4, 1),
        )
    )
    db_session.add(
        JourFerie(
            nom="Lundi de Pâques",
            type=TypeJourFerie.chome_specifique,
            date=date(2026, 4, 6),
            service_id=s1.id,
        )
    )

    # Deux blocs séparés pour agent_1 (4-5 avril, puis 8 avril -> mises à blanc 3 et 7 avril)
    # + multi-slot JT + HS sur 2026-04-04, + un créneau repos CP, + un créneau annulé exclu transport/base-vie
    db_session.add_all(
        [
            Assignment(
                user_id=agent_1.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(17, 0),
                statut=AssignmentStatut.realise,
            ),
            Assignment(
                user_id=agent_1.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_hs.id,
                heure_debut=time(17, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=agent_1.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 5),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=st_jt.id,
                heure_debut=time(19, 0),
                heure_fin=time(7, 0),
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=agent_1.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 6),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_cp.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.confirme,
            ),
            Assignment(
                user_id=agent_1.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=agent_2.id,
                equipe_id=t1_b.id,
                date=date(2026, 4, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.annule,
            ),
            Assignment(
                user_id=agent_s2.id,
                equipe_id=t2.id,
                date=date(2026, 4, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
                statut=AssignmentStatut.planifie,
            ),
            Assignment(
                user_id=vacant.id,
                equipe_id=t1.id,
                poste_id=poste_chef.id,
                date=date(2026, 4, 4),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=st_jt.id,
                heure_debut=time(19, 0),
                heure_fin=time(7, 0),
            ),
        ]
    )
    await db_session.commit()

    return {
        "s1": s1,
        "s2": s2,
        "d1": d1,
        "d2": d2,
        "t1": t1,
        "t1_b": t1_b,
        "t2": t2,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "mgr_t1": mgr_t1,
        "agent_1": agent_1,
        "agent_2": agent_2,
        "agent_s2": agent_s2,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("export_type", ["planning", "transport", "base-vie", "suivi"])
async def test_export_all_four_pdf_types(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    export_type: str,
) -> None:
    """Vérifie que les 4 types d'export PDF retournent un document PDF valide."""
    env = await _seed_export_env(db_session)

    resp = await api_client.get(
        "/api/v1/export/pdf",
        params={
            "type": export_type,
            "start_date": "2026-04-01",
            "end_date": "2026-04-14",
        },
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    expected_filename = f"planning_{export_type}_2026-04-01_2026-04-14.pdf"
    assert expected_filename in resp.headers.get("content-disposition", "")
    assert resp.content.startswith(b"%PDF-")
    assert len(resp.content) > 500


@pytest.mark.asyncio
async def test_export_planning_multipage_over_14_days(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le découpage multi-pages (> 14 jours/page) pour type=planning sur 20 jours."""
    env = await _seed_export_env(db_session)

    resp = await api_client.get(
        "/api/v1/export/pdf",
        params={
            "type": "planning",
            "start_date": "2026-04-01",
            "end_date": "2026-04-20",
        },
        headers=_auth_headers(env["admin"]),
    )
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF-")
    assert len(resp.content) > 500

    # 20 jours => au moins 2 pages (14 jours sur page 1, 6 jours sur page 2)
    pages = re.findall(rb"/Type\s*/Page\b(?!s)", resp.content)
    assert len(pages) >= 2


@pytest.mark.asyncio
async def test_export_equipe_filter_and_empty_period(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le filtre equipe_id et le rendu propre d'une période ou équipe vide."""
    env = await _seed_export_env(db_session)
    t_empty = Team(nom="Équipe Vide", departement_id=env["d1"].id, ordre=99)
    db_session.add(t_empty)
    await db_session.commit()

    headers = _auth_headers(env["admin"])

    for team_id in (env["t1"].id, t_empty.id):
        for export_type in ("planning", "transport", "base-vie", "suivi"):
            resp = await api_client.get(
                "/api/v1/export/pdf",
                params={
                    "type": export_type,
                    "equipe_id": team_id,
                    "start_date": "2027-01-01",
                    "end_date": "2027-01-10",
                },
                headers=headers,
            )
            assert resp.status_code == 200
            assert resp.headers["content-type"] == "application/pdf"
            assert resp.content.startswith(b"%PDF-")
            assert len(resp.content) > 500


@pytest.mark.asyncio
async def test_export_rbac_enforcement(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le RBAC strict : 401 non authentifié, 403 cadre/manager/agent hors périmètre."""
    env = await _seed_export_env(db_session)
    base_params = {
        "type": "planning",
        "start_date": "2026-04-01",
        "end_date": "2026-04-10",
    }

    r_unauth = await api_client.get("/api/v1/export/pdf", params=base_params)
    assert r_unauth.status_code == 401

    # Cadre S1 demandant S2 -> 403
    r_cadre_403 = await api_client.get(
        "/api/v1/export/pdf",
        params={**base_params, "service_id": env["s2"].id},
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cadre_403.status_code == 403

    # Cadre S1 sur son service -> 200
    r_cadre_200 = await api_client.get(
        "/api/v1/export/pdf",
        params={**base_params, "service_id": env["s1"].id},
        headers=_auth_headers(env["cadre_s1"]),
    )
    assert r_cadre_200.status_code == 200
    assert r_cadre_200.content.startswith(b"%PDF-")

    # Manager t1 demandant t1_b -> 403
    r_mgr_403 = await api_client.get(
        "/api/v1/export/pdf",
        params={**base_params, "equipe_id": env["t1_b"].id},
        headers=_auth_headers(env["mgr_t1"]),
    )
    assert r_mgr_403.status_code == 403

    # Agent 1 demandant Agent 2 -> 403
    r_ag_403 = await api_client.get(
        "/api/v1/export/pdf",
        params={**base_params, "user_id": env["agent_2"].id},
        headers=_auth_headers(env["agent_1"]),
    )
    assert r_ag_403.status_code == 403

    # Agent 1 pour lui-même sur type=planning -> 200
    r_ag_planning_200 = await api_client.get(
        "/api/v1/export/pdf",
        params={**base_params, "user_id": env["agent_1"].id},
        headers=_auth_headers(env["agent_1"]),
    )
    assert r_ag_planning_200.status_code == 200
    assert r_ag_planning_200.content.startswith(b"%PDF-")

    # Agent 1 sur type=suivi -> 403 SUIVI_ACCESS_DENIED
    suivi_params = {
        "type": "suivi",
        "start_date": "2026-04-01",
        "end_date": "2026-04-14",
    }
    r_ag_suivi_403 = await api_client.get(
        "/api/v1/export/pdf",
        params=suivi_params,
        headers=_auth_headers(env["agent_1"]),
    )
    assert r_ag_suivi_403.status_code == 403
    assert r_ag_suivi_403.json()["code"] == "SUIVI_ACCESS_DENIED"

    # Manager, cadre et admin sur type=suivi -> 200
    for user in (env["mgr_t1"], env["cadre_s1"], env["admin"]):
        r_suivi_200 = await api_client.get(
            "/api/v1/export/pdf",
            params=suivi_params,
            headers=_auth_headers(user),
        )
        assert r_suivi_200.status_code == 200
        assert r_suivi_200.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_export_validation_errors(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie les erreurs 422 sur les paramètres invalides."""
    env = await _seed_export_env(db_session)
    headers = _auth_headers(env["admin"])

    # end_date < start_date
    r_bad_dates = await api_client.get(
        "/api/v1/export/pdf",
        params={
            "type": "planning",
            "start_date": "2026-04-15",
            "end_date": "2026-04-01",
        },
        headers=headers,
    )
    assert r_bad_dates.status_code == 422

    # planning > 93 jours
    r_too_long_planning = await api_client.get(
        "/api/v1/export/pdf",
        params={
            "type": "planning",
            "start_date": "2026-01-01",
            "end_date": "2026-04-15",
        },
        headers=headers,
    )
    assert r_too_long_planning.status_code == 422

    # type invalide
    r_bad_type = await api_client.get(
        "/api/v1/export/pdf",
        params={
            "type": "inconnu",
            "start_date": "2026-04-01",
            "end_date": "2026-04-10",
        },
        headers=headers,
    )
    assert r_bad_type.status_code == 422
