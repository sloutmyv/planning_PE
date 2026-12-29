"""Tests d'intégration pour la génération, l'API, la grille et l'export Transport (Bloc 6.2)."""
from datetime import date, time

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.seed import seed_vacant_agent
from app.models import (
    AffectationAgentArret,
    AffectationAgentPoste,
    ArretNavette,
    Assignment,
    AssignmentStatut,
    DemiJournee,
    Departement,
    DirectionTrajet,
    EquipePoste,
    Poste,
    Service,
    ShiftType,
    Team,
    Trajet,
    Transport,
    TransportStatut,
    TypeTransport,
    User,
    UserRole,
)
from app.routers.export import _fetch_transport_rows


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_transport_env(db_session: AsyncSession) -> dict:
    """Construit un environnement complet multi-services / multi-équipes pour le Bloc 6.2."""
    s1 = Service(code="TR_S1", nom="Centrale Nord")
    s2 = Service(code="TR_S2", nom="Centrale Sud")
    db_session.add_all([s1, s2])
    await db_session.flush()

    d1 = Departement(code="TR_D1", nom="Exploitation", service_id=s1.id, ordre=1)
    d2 = Departement(code="TR_D2", nom="Maintenance", service_id=s2.id, ordre=1)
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

    admin = User(matricule="TG_ADM", nom="Admin", prenom="Root", role=UserRole.admin)
    cadre_s1 = User(
        matricule="TG_CAD1",
        nom="Cadre",
        prenom="Nord",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr_t1 = User(
        matricule="TG_MGR1",
        nom="Manager",
        prenom="QuartA",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_1 = User(
        matricule="TG_AG1",
        nom="Dupont",
        prenom="Alice",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_2 = User(
        matricule="TG_AG2",
        nom="Martin",
        prenom="Bob",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1_b.id,
    )
    agent_no_arret = User(
        matricule="TG_AG3",
        nom="Bernard",
        prenom="Luc",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent_s2 = User(
        matricule="TG_AG_S2",
        nom="Durand",
        prenom="Claire",
        role=UserRole.agent,
        service_id=s2.id,
        departement_id=d2.id,
        equipe_id=t2.id,
    )
    db_session.add_all(
        [admin, cadre_s1, mgr_t1, agent_1, agent_2, agent_no_arret, agent_s2]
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

    arret_moselle = ArretNavette(nom="Moselle", service_id=s1.id, actif=True)
    arret_vata = ArretNavette(nom="Anse Vata", service_id=s1.id, actif=True)
    arret_s2 = ArretNavette(nom="Prony Village", service_id=s2.id, actif=True)
    db_session.add_all([arret_moselle, arret_vata, arret_s2])
    await db_session.flush()

    trajet_aller = Trajet(
        nom="Navette Matin",
        direction=DirectionTrajet.vers_centrale,
        arrets_ordonnes=[arret_moselle.id],
        heure_depart=time(5, 45),
        service_id=s1.id,
        actif=True,
    )
    trajet_retour = Trajet(
        nom="Navette Soir",
        direction=DirectionTrajet.vers_domicile,
        arrets_ordonnes=[arret_moselle.id],
        heure_depart=time(19, 30),
        service_id=s1.id,
        actif=True,
    )
    db_session.add_all([trajet_aller, trajet_retour])
    await db_session.flush()

    ep_op = EquipePoste(equipe_id=t1.id, poste_id=poste_op.id, ordre=10)
    db_session.add(ep_op)
    await db_session.flush()

    db_session.add_all(
        [
            AffectationAgentArret(
                user_id=agent_1.id,
                arret_navette_id=arret_moselle.id,
                date_debut=date(2026, 5, 1),
            ),
            AffectationAgentArret(
                user_id=agent_2.id,
                arret_navette_id=arret_vata.id,
                date_debut=date(2026, 5, 1),
            ),
            AffectationAgentPoste(
                user_id=agent_1.id,
                equipe_poste_id=ep_op.id,
                equipe_id=t1.id,
                poste_id=poste_op.id,
                date_debut=date(2026, 5, 1),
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
        "poste_op": poste_op,
        "admin": admin,
        "cadre_s1": cadre_s1,
        "mgr_t1": mgr_t1,
        "agent_1": agent_1,
        "agent_2": agent_2,
        "agent_no_arret": agent_no_arret,
        "agent_s2": agent_s2,
        "vacant": vacant,
        "st_jt": st_jt,
        "st_cp": st_cp,
        "arret_moselle": arret_moselle,
        "arret_vata": arret_vata,
        "arret_s2": arret_s2,
        "trajet_aller": trajet_aller,
        "trajet_retour": trajet_retour,
    }


@pytest.mark.asyncio
async def test_generate_transports_rules_borders_rest_and_skipped(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste les règles aller/retour, séjours multi-jours, bords D-1/D+1, repos/CP et skipped_no_arret."""
    env = await _seed_transport_env(db_session)
    st_jt = env["st_jt"]
    st_cp = env["st_cp"]
    a1 = env["agent_1"]
    a2 = env["agent_2"]
    a_no = env["agent_no_arret"]
    vacant = env["vacant"]
    t1 = env["t1"]
    t1_b = env["t1_b"]

    # Période générée : [2026-05-05, 2026-05-12]
    # agent_1 (arret_moselle avec trajets 05:45 / 19:30):
    # - 2026-05-04 (D-1 avant période) + 2026-05-05 + 2026-05-06 -> 05 pas d'aller (D-1 travaillé), 06 retour
    # - 2026-05-07 : CP (repos -> coupe le séjour)
    # - 2026-05-08 + 2026-05-09 + 2026-05-10 : 08 aller, 09 rien, 10 retour
    # - 2026-05-12 + 2026-05-13 (D+1 après période) : 12 aller, pas de retour (D+1 travaillé)
    # => agent_1 attendu : (06 retour), (08 aller), (10 retour), (12 aller) = 4 trajets
    # agent_2 (arret_vata SANS trajet -> fallback heure du créneau):
    # - 2026-05-08 : créneau 08:00-16:00 -> aller 08:00, retour 16:00 (2 trajets)
    # - 2026-05-09 : créneau annulé -> ignoré
    # agent_no_arret (sans AffectationAgentArret):
    # - 2026-05-08 : 1 jour travaillé isolé -> 2 trajets manqués (aller + retour) => skipped_no_arret = 2
    # POSTE_VACANT : ignoré
    db_session.add_all(
        [
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 4),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 5),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 6),
                demi_journee=DemiJournee.nuit,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 7),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_cp.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 9),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 10),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 12),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a1.id,
                equipe_id=t1.id,
                date=date(2026, 5, 13),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=a2.id,
                equipe_id=t1_b.id,
                date=date(2026, 5, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(8, 0),
                heure_fin=time(16, 0),
            ),
            Assignment(
                user_id=a2.id,
                equipe_id=t1_b.id,
                date=date(2026, 5, 9),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                statut=AssignmentStatut.annule,
            ),
            Assignment(
                user_id=a_no.id,
                equipe_id=t1.id,
                date=date(2026, 5, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
            Assignment(
                user_id=vacant.id,
                equipe_id=t1.id,
                date=date(2026, 5, 8),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
            ),
        ]
    )
    await db_session.commit()

    headers = _auth_headers(env["admin"])
    payload = {
        "service_id": env["s1"].id,
        "date_debut": "2026-05-05",
        "date_fin": "2026-05-12",
    }

    # 1. Dry-run : 0 écriture en base
    dry_resp = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={**payload, "dry_run": True},
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["dry_run"] is True
    assert dry_data["to_create"] == 6
    assert dry_data["to_update"] == 0
    assert dry_data["to_delete"] == 0
    assert dry_data["preserved"] == 0
    assert dry_data["skipped_no_arret"] == 2
    assert dry_data["total_targeted"] == 8

    count_after_dry = int(
        (await db_session.execute(select(func.count(Transport.id)))).scalar_one()
    )
    assert count_after_dry == 0

    # 2. Génération réelle
    gen_resp = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={**payload, "dry_run": False},
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["dry_run"] is False
    assert gen_data["to_create"] == 6
    assert gen_data["skipped_no_arret"] == 2
    assert gen_data["total_targeted"] == 8

    # 3. Idempotence : 2e appel sans changement -> 0 create/update/delete
    idem_resp = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json=payload,
    )
    assert idem_resp.status_code == 200
    idem_data = idem_resp.json()
    assert idem_data["to_create"] == 0
    assert idem_data["to_update"] == 0
    assert idem_data["to_delete"] == 0
    assert idem_data["preserved"] == 0
    assert idem_data["total_targeted"] == 8

    # Vérification détaillée des trajets générés via GET /api/v1/transport
    list_resp = await api_client.get(
        "/api/v1/transport",
        headers=headers,
        params={
            "service_id": env["s1"].id,
            "date_debut": "2026-05-05",
            "date_fin": "2026-05-12",
        },
    )
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 6

    a1_items = [i for i in items if i["user_id"] == a1.id]
    assert [(i["date"], i["type"]) for i in a1_items] == [
        ("2026-05-07", "retour"),
        ("2026-05-08", "aller"),
        ("2026-05-10", "retour"),
        ("2026-05-12", "aller"),
    ]
    assert a1_items[0]["display_date"] == "2026-05-06"
    assert a1_items[0]["display_demi_journee"] == "19-07"
    assert a1_items[0]["trajet_id"] == env["trajet_retour"].id
    assert a1_items[0]["heure_estimee"] == "19:30:00"
    assert a1_items[1]["trajet_id"] == env["trajet_aller"].id
    assert a1_items[1]["heure_estimee"] == "05:45:00"

    a2_items = [i for i in items if i["user_id"] == a2.id]
    assert [(i["date"], i["type"], i["trajet_id"], i["heure_estimee"]) for i in a2_items] == [
        ("2026-05-08", "aller", None, "08:00:00"),
        ("2026-05-08", "retour", None, "16:00:00"),
    ]


@pytest.mark.asyncio
async def test_generate_reconciliation_preserve_manual_update_and_delete(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste la réconciliation : préservation is_manual=True, mise à jour auto et suppression obsolète."""
    env = await _seed_transport_env(db_session)
    headers = _auth_headers(env["admin"])
    a1 = env["agent_1"]
    t1 = env["t1"]
    st_jt = env["st_jt"]

    assign_d1 = Assignment(
        user_id=a1.id,
        equipe_id=t1.id,
        date=date(2026, 6, 1),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
    )
    assign_d2 = Assignment(
        user_id=a1.id,
        equipe_id=t1.id,
        date=date(2026, 6, 3),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
    )
    db_session.add_all([assign_d1, assign_d2])
    await db_session.commit()

    # Génération initiale : 06-01 (aller, retour), 06-03 (aller, retour) -> 4 transports
    r1 = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={
            "service_id": env["s1"].id,
            "date_debut": "2026-06-01",
            "date_fin": "2026-06-05",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["to_create"] == 4

    # Modification manuelle de 06-01 aller via PUT
    items = (
        await api_client.get(
            "/api/v1/transport",
            headers=headers,
            params={
                "service_id": env["s1"].id,
                "date_debut": "2026-06-01",
                "date_fin": "2026-06-05",
            },
        )
    ).json()
    aller_d1 = next(
        i for i in items if i["date"] == "2026-06-01" and i["type"] == "aller"
    )
    put_resp = await api_client.put(
        f"/api/v1/transport/{aller_d1['id']}",
        headers=headers,
        json={
            "arret_navette_id": env["arret_vata"].id,
            "statut": "confirme",
            "heure_estimee": "06:15:00",
            "commentaire": "Prise en charge spéciale",
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["is_manual"] is True
    assert put_resp.json()["statut"] == "confirme"

    # Changement planning et horaire trajet :
    # - assign_d2 annulé -> ses 2 transports non-manuels (06-03 aller/retour) deviennent obsolètes
    # - trajet_aller change d'heure_depart (05:45 -> 06:00) -> 06-01 retour inchangé, 06-01 aller est manuel -> préservé
    # - ajout assign le 2026-06-05 -> 2 nouveaux transports à créer
    assign_d2.statut = AssignmentStatut.annule
    env["trajet_retour"].heure_depart = time(19, 45)
    db_session.add(
        Assignment(
            user_id=a1.id,
            equipe_id=t1.id,
            date=date(2026, 6, 5),
            demi_journee=DemiJournee.jour,
            type_horaire_id=st_jt.id,
        )
    )
    await db_session.commit()

    # Régénération avec conserver_modifications=True
    r2 = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={
            "service_id": env["s1"].id,
            "date_debut": "2026-06-01",
            "date_fin": "2026-06-05",
            "conserver_modifications": True,
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["preserved"] == 1
    assert d2["to_update"] == 1
    assert d2["to_delete"] == 2
    assert d2["to_create"] == 2

    # Vérifie que le manuel est bien préservé
    items_after = (
        await api_client.get(
            "/api/v1/transport",
            headers=headers,
            params={
                "service_id": env["s1"].id,
                "date_debut": "2026-06-01",
                "date_fin": "2026-06-05",
            },
        )
    ).json()
    aller_d1_after = next(
        i for i in items_after if i["date"] == "2026-06-01" and i["type"] == "aller"
    )
    assert aller_d1_after["is_manual"] is True
    assert aller_d1_after["arret_navette_id"] == env["arret_vata"].id
    assert aller_d1_after["statut"] == "confirme"

    # Régénération avec conserver_modifications=False -> écrase le manuel
    r3 = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={
            "service_id": env["s1"].id,
            "date_debut": "2026-06-01",
            "date_fin": "2026-06-05",
            "conserver_modifications": False,
        },
    )
    assert r3.status_code == 200
    assert r3.json()["preserved"] == 0
    assert r3.json()["to_update"] == 1


@pytest.mark.asyncio
async def test_manual_crud_uniqueness_and_validation(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste le CRUD manuel (POST, GET, PUT, DELETE), l'unicité 409 et les validations 422."""
    env = await _seed_transport_env(db_session)
    headers = _auth_headers(env["admin"])
    agent_1_id = env["agent_1"].id
    vacant_id = env["vacant"].id
    s1_id = env["s1"].id
    arret_moselle_id = env["arret_moselle"].id
    arret_s2_id = env["arret_s2"].id
    trajet_aller_id = env["trajet_aller"].id

    # POST /api/v1/transport -> 201 is_manual=True
    c_resp = await api_client.post(
        "/api/v1/transport",
        headers=headers,
        json={
            "user_id": agent_1_id,
            "service_id": s1_id,
            "date": "2026-07-10",
            "type": "aller",
            "arret_navette_id": arret_moselle_id,
            "trajet_id": trajet_aller_id,
            "statut": "confirme",
            "heure_estimee": "06:00:00",
            "commentaire": "  Navette confirmée  ",
        },
    )
    assert c_resp.status_code == 201
    created = c_resp.json()
    assert created["is_manual"] is True
    assert created["commentaire"] == "Navette confirmée"
    assert created["arret_navette_nom"] == "Moselle"
    assert created["trajet_nom"] == "Navette Matin"

    # Doublon (user_id, date, type) -> 409 CONFLICT_DUPLICATE
    dup_resp = await api_client.post(
        "/api/v1/transport",
        headers=headers,
        json={
            "user_id": agent_1_id,
            "service_id": s1_id,
            "date": "2026-07-10",
            "type": "aller",
            "arret_navette_id": arret_moselle_id,
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "CONFLICT_DUPLICATE"

    # POSTE_VACANT refusé -> 422
    vac_resp = await api_client.post(
        "/api/v1/transport",
        headers=headers,
        json={
            "user_id": vacant_id,
            "service_id": s1_id,
            "date": "2026-07-10",
            "type": "aller",
            "arret_navette_id": arret_moselle_id,
        },
    )
    assert vac_resp.status_code == 422

    # Arrêt d'un autre service -> 422 ARRET_SERVICE_MISMATCH
    mismatch_resp = await api_client.post(
        "/api/v1/transport",
        headers=headers,
        json={
            "user_id": agent_1_id,
            "service_id": s1_id,
            "date": "2026-07-11",
            "type": "aller",
            "arret_navette_id": arret_s2_id,
        },
    )
    assert mismatch_resp.status_code == 422
    assert mismatch_resp.json()["code"] == "ARRET_SERVICE_MISMATCH"

    # PUT avec arrêt d'un autre service -> 422
    bad_put = await api_client.put(
        f"/api/v1/transport/{created['id']}",
        headers=headers,
        json={"arret_navette_id": arret_s2_id},
    )
    assert bad_put.status_code == 422

    # DELETE -> 204
    del_resp = await api_client.delete(
        f"/api/v1/transport/{created['id']}",
        headers=headers,
    )
    assert del_resp.status_code == 204


@pytest.mark.asyncio
async def test_transport_rbac_strict(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste le cloisonnement RBAC 401/403 sur lecture, génération et CRUD manuel."""
    env = await _seed_transport_env(db_session)

    t_ag1 = Transport(
        user_id=env["agent_1"].id,
        service_id=env["s1"].id,
        date=date(2026, 8, 3),
        type=TypeTransport.aller,
        arret_navette_id=env["arret_moselle"].id,
        statut=TransportStatut.planifie,
    )
    t_ag2 = Transport(
        user_id=env["agent_2"].id,
        service_id=env["s1"].id,
        date=date(2026, 8, 3),
        type=TypeTransport.aller,
        arret_navette_id=env["arret_vata"].id,
        statut=TransportStatut.planifie,
    )
    t_s2 = Transport(
        user_id=env["agent_s2"].id,
        service_id=env["s2"].id,
        date=date(2026, 8, 3),
        type=TypeTransport.aller,
        arret_navette_id=env["arret_s2"].id,
        statut=TransportStatut.planifie,
    )
    db_session.add_all([t_ag1, t_ag2, t_s2])
    await db_session.commit()

    # Non authentifié -> 401
    assert (await api_client.get("/api/v1/transport")).status_code == 401
    assert (
        await api_client.post(
            "/api/v1/transport/generate",
            json={
                "service_id": env["s1"].id,
                "date_debut": "2026-08-01",
                "date_fin": "2026-08-10",
            },
        )
    ).status_code == 401

    # Agent : lecture soi-même 200, autre user/équipe/service 403, écriture/génération 403
    ag_headers = _auth_headers(env["agent_1"])
    r_ag_own = await api_client.get(
        "/api/v1/transport",
        headers=ag_headers,
        params={"date_debut": "2026-08-01", "date_fin": "2026-08-10"},
    )
    assert r_ag_own.status_code == 200
    assert [r["id"] for r in r_ag_own.json()] == [t_ag1.id]

    assert (
        await api_client.get(
            "/api/v1/transport",
            headers=ag_headers,
            params={
                "user_id": env["agent_2"].id,
                "date_debut": "2026-08-01",
                "date_fin": "2026-08-10",
            },
        )
    ).status_code == 403
    assert (
        await api_client.get(
            "/api/v1/transport",
            headers=ag_headers,
            params={"service_id": env["s2"].id},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/transport/generate",
            headers=ag_headers,
            json={
                "service_id": env["s1"].id,
                "date_debut": "2026-08-01",
                "date_fin": "2026-08-10",
            },
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/transport",
            headers=ag_headers,
            json={
                "user_id": env["agent_1"].id,
                "service_id": env["s1"].id,
                "date": "2026-08-04",
                "type": "aller",
                "arret_navette_id": env["arret_moselle"].id,
            },
        )
    ).status_code == 403
    assert (
        await api_client.put(
            f"/api/v1/transport/{t_ag1.id}",
            headers=ag_headers,
            json={"statut": "confirme"},
        )
    ).status_code == 403
    assert (
        await api_client.delete(
            f"/api/v1/transport/{t_ag1.id}",
            headers=ag_headers,
        )
    ).status_code == 403

    # Manager (t1) : voit t1, bloqué sur t1_b et s2
    mgr_headers = _auth_headers(env["mgr_t1"])
    r_mgr_own = await api_client.get(
        "/api/v1/transport",
        headers=mgr_headers,
        params={"date_debut": "2026-08-01", "date_fin": "2026-08-10"},
    )
    assert r_mgr_own.status_code == 200
    assert [r["id"] for r in r_mgr_own.json()] == [t_ag1.id]

    assert (
        await api_client.get(
            "/api/v1/transport",
            headers=mgr_headers,
            params={"equipe_id": env["t1_b"].id},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/transport/generate",
            headers=mgr_headers,
            json={
                "service_id": env["s1"].id,
                "equipe_ids": [env["t1_b"].id],
                "date_debut": "2026-08-01",
                "date_fin": "2026-08-10",
            },
        )
    ).status_code == 403
    assert (
        await api_client.put(
            f"/api/v1/transport/{t_ag2.id}",
            headers=mgr_headers,
            json={"statut": "confirme"},
        )
    ).status_code == 403

    # Cadre (s1) : voit tout s1, bloqué sur s2
    cad_headers = _auth_headers(env["cadre_s1"])
    r_cad_own = await api_client.get(
        "/api/v1/transport",
        headers=cad_headers,
        params={"date_debut": "2026-08-01", "date_fin": "2026-08-10"},
    )
    assert r_cad_own.status_code == 200
    assert {r["id"] for r in r_cad_own.json()} == {t_ag1.id, t_ag2.id}

    assert (
        await api_client.get(
            "/api/v1/transport",
            headers=cad_headers,
            params={"service_id": env["s2"].id},
        )
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/transport/generate",
            headers=cad_headers,
            json={
                "service_id": env["s2"].id,
                "date_debut": "2026-08-01",
                "date_fin": "2026-08-10",
            },
        )
    ).status_code == 403
    assert (
        await api_client.delete(
            f"/api/v1/transport/{t_s2.id}",
            headers=cad_headers,
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_planning_grid_transport_indicator_and_pdf_export(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste l'indicateur transports sur la grille planning (sans annulés) et l'export PDF transport."""
    env = await _seed_transport_env(db_session)
    a1 = env["agent_1"]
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
            Transport(
                user_id=a1.id,
                service_id=env["s1"].id,
                date=date(2026, 9, 10),
                type=TypeTransport.aller,
                arret_navette_id=env["arret_moselle"].id,
                trajet_id=env["trajet_aller"].id,
                statut=TransportStatut.planifie,
                heure_estimee=time(5, 45),
            ),
            Transport(
                user_id=a1.id,
                service_id=env["s1"].id,
                date=date(2026, 9, 10),
                type=TypeTransport.retour,
                arret_navette_id=env["arret_moselle"].id,
                trajet_id=env["trajet_retour"].id,
                statut=TransportStatut.annule,
                heure_estimee=time(19, 30),
            ),
        ]
    )
    await db_session.commit()

    # 1. Grille planning : inclut aller planifié, exclut retour annulé
    grid_resp = await api_client.get(
        "/api/v1/planning/departement",
        headers=_auth_headers(env["admin"]),
        params={
            "date": "2026-09-10",
            "period": "1w",
            "service_id": env["s1"].id,
            "equipe_id": t1.id,
        },
    )
    assert grid_resp.status_code == 200
    rows = grid_resp.json()["rows"]
    a1_row = next(r for r in rows if r["user_id"] == a1.id)
    assert len(a1_row["transports"]) == 1
    assert a1_row["transports"][0]["type"] == "aller"
    assert a1_row["transports"][0]["arret_navette_nom"] == "Moselle"
    assert a1_row["transports"][0]["trajet_nom"] == "Navette Matin"
    assert a1_row["transports"][0]["heure_estimee"] == "05:45:00"

    # 2. Export PDF transport : données persistées (exclut annulé)
    _scope, exported_rows = await _fetch_transport_rows(
        db_session,
        env["admin"],
        start_date=date(2026, 9, 10),
        end_date=date(2026, 9, 10),
        service_id=env["s1"].id,
        departement_id=None,
        equipe_id=t1.id,
        poste_id=None,
        user_id=None,
    )
    assert len(exported_rows) == 1
    assert exported_rows[0]["creneau"] == "Aller"
    assert exported_rows[0]["arret_navette"] == "Moselle"
    assert exported_rows[0]["trajet"] == "Navette Matin"
    assert exported_rows[0]["heure"] == "05:45"

    pdf_resp = await api_client.get(
        "/api/v1/export/pdf",
        headers=_auth_headers(env["admin"]),
        params={
            "type": "transport",
            "service_id": env["s1"].id,
            "equipe_id": t1.id,
            "start_date": "2026-09-10",
            "end_date": "2026-09-10",
        },
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    # 3. Fallback AffectationAgentArret quand aucun Transport persisté sur une autre période
    db_session.add(
        Assignment(
            user_id=a1.id,
            equipe_id=t1.id,
            poste_id=env["poste_op"].id,
            date=date(2026, 10, 10),
            demi_journee=DemiJournee.jour,
            type_horaire_id=st_jt.id,
        )
    )
    await db_session.commit()
    _scope2, fallback_rows = await _fetch_transport_rows(
        db_session,
        env["admin"],
        start_date=date(2026, 10, 10),
        end_date=date(2026, 10, 10),
        service_id=env["s1"].id,
        departement_id=None,
        equipe_id=t1.id,
        poste_id=None,
        user_id=a1.id,
    )
    assert len(fallback_rows) == 1
    assert fallback_rows[0]["arret_navette"] == "Moselle"


@pytest.mark.asyncio
async def test_delete_arret_service_agent_conflict_in_use_with_transport(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste 409 CONFLICT_IN_USE lors de la suppression d'un arrêt, service ou agent lié à un Transport."""
    svc = Service(code="DEL_S", nom="Service Suppr")
    db_session.add(svc)
    await db_session.flush()

    arret = ArretNavette(nom="Arrêt Lié", service_id=svc.id, actif=True)
    agent = User(matricule="DEL_AG", nom="Test", prenom="User", role=UserRole.agent)
    admin = User(matricule="DEL_ADM", nom="Adm", prenom="Root", role=UserRole.admin)
    db_session.add_all([arret, agent, admin])
    await db_session.flush()

    db_session.add(
        Transport(
            user_id=agent.id,
            service_id=svc.id,
            date=date(2026, 11, 2),
            type=TypeTransport.aller,
            arret_navette_id=arret.id,
            statut=TransportStatut.planifie,
        )
    )
    await db_session.commit()

    headers = _auth_headers(admin)

    r_arret = await api_client.delete(
        f"/api/v1/admin/arrets-navette/{arret.id}",
        headers=headers,
    )
    assert r_arret.status_code == 409
    assert r_arret.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "transports"
        for grp in r_arret.json()["context"]["links"]
    )

    r_svc = await api_client.delete(
        f"/api/v1/admin/services/{svc.id}",
        headers=headers,
    )
    assert r_svc.status_code == 409
    assert r_svc.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "transports"
        for grp in r_svc.json()["context"]["links"]
    )

    r_agent = await api_client.delete(
        f"/api/v1/admin/agents/{agent.id}",
        headers=headers,
    )
    assert r_agent.status_code == 409
    assert r_agent.json()["code"] == "CONFLICT_IN_USE"
    assert any(
        grp["type"] == "transports"
        for grp in r_agent.json()["context"]["links"]
    )


@pytest.mark.asyncio
async def test_generate_transports_exact_match_and_child_chain(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste la correspondance exacte (A4) et le chaînage parent → fille en génération auto."""
    from app.models.trajet import TrajetArret, TrajetHoraire

    svc = Service(code="EX_S1", nom="Service Exact")
    db_session.add(svc)
    await db_session.flush()

    dept = Departement(code="EX_D1", nom="Exploit", service_id=svc.id, ordre=1)
    db_session.add(dept)
    await db_session.flush()

    team = Team(nom="Quart X", departement_id=dept.id, ordre=1, couleur="#2563EB")
    db_session.add(team)
    await db_session.flush()

    admin = User(matricule="EX_ADM", nom="Adm", prenom="X", role=UserRole.admin)
    u_match_parent = User(
        matricule="EX_U1",
        nom="Parent",
        prenom="Alice",
        role=UserRole.agent,
        service_id=svc.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    u_match_child = User(
        matricule="EX_U2",
        nom="Fille",
        prenom="Bob",
        role=UserRole.agent,
        service_id=svc.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    u_no_match = User(
        matricule="EX_U3",
        nom="Decale",
        prenom="Cara",
        role=UserRole.agent,
        service_id=svc.id,
        departement_id=dept.id,
        equipe_id=team.id,
    )
    st_jt = ShiftType(
        code="JT_EX",
        nom="Jour",
        couleur="#2563EB",
        utilisable_dans_roulement=True,
        est_heure_repos=False,
    )
    a_p1 = ArretNavette(nom="Parent1", service_id=svc.id, actif=True)
    a_f1 = ArretNavette(nom="Fille1", service_id=svc.id, actif=True)
    db_session.add_all([admin, u_match_parent, u_match_child, u_no_match, st_jt, a_p1, a_f1])
    await db_session.flush()

    # Aller : Parent1 (06:30) -> (30m service) -> Site 07:00 ; Fille1 en relais part à l'arrivée du parent (07:00)
    p_aller = Trajet(
        nom="P Aller",
        direction=DirectionTrajet.vers_centrale,
        arrets_ordonnes=[a_p1.id],
        temps_vers_service_minutes=30,
        service_id=svc.id,
        actif=True,
    )
    # Retour : Service -> (25m) -> Parent1 -> (15m relais) -> Fille1 ; Site 19:00 => Parent1 19:25, Fille1 19:40
    p_retour = Trajet(
        nom="P Retour",
        direction=DirectionTrajet.vers_domicile,
        arrets_ordonnes=[a_p1.id],
        temps_vers_service_minutes=25,
        service_id=svc.id,
        actif=True,
    )
    db_session.add_all([p_aller, p_retour])
    await db_session.flush()

    f_aller = Trajet(
        nom="F Aller",
        direction=DirectionTrajet.vers_centrale,
        parent_trajet_id=p_aller.id,
        arrets_ordonnes=[a_f1.id],
        temps_vers_service_minutes=20,
        service_id=svc.id,
        actif=True,
    )
    f_retour = Trajet(
        nom="F Retour",
        direction=DirectionTrajet.vers_domicile,
        parent_trajet_id=p_retour.id,
        arrets_ordonnes=[a_f1.id],
        temps_vers_service_minutes=15,
        service_id=svc.id,
        actif=True,
    )
    db_session.add_all([f_aller, f_retour])
    await db_session.flush()

    db_session.add_all(
        [
            TrajetArret(trajet_id=p_aller.id, arret_navette_id=a_p1.id, ordre=1, temps_precedent_minutes=0),
            TrajetHoraire(trajet_id=p_aller.id, heure_sur_site=time(7, 0)),
            TrajetArret(trajet_id=p_retour.id, arret_navette_id=a_p1.id, ordre=1, temps_precedent_minutes=0),
            TrajetHoraire(trajet_id=p_retour.id, heure_sur_site=time(19, 0)),
            TrajetArret(trajet_id=f_aller.id, arret_navette_id=a_f1.id, ordre=1, temps_precedent_minutes=0),
            TrajetArret(trajet_id=f_retour.id, arret_navette_id=a_f1.id, ordre=1, temps_precedent_minutes=0),
            AffectationAgentArret(user_id=u_match_parent.id, arret_navette_id=a_p1.id, date_debut=date(2026, 1, 1)),
            AffectationAgentArret(user_id=u_match_child.id, arret_navette_id=a_f1.id, date_debut=date(2026, 1, 1)),
            AffectationAgentArret(user_id=u_no_match.id, arret_navette_id=a_p1.id, date_debut=date(2026, 1, 1)),
            # u_match_parent : 07:00-19:00 -> correspondance exacte parent
            Assignment(
                user_id=u_match_parent.id,
                equipe_id=team.id,
                date=date(2026, 12, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            ),
            # u_match_child : 07:00-19:00 -> correspondance exacte fille (héritée)
            Assignment(
                user_id=u_match_child.id,
                equipe_id=team.id,
                date=date(2026, 12, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(7, 0),
                heure_fin=time(19, 0),
            ),
            # u_no_match : 08:00-16:00 -> AUCUNE correspondance exacte (pas de fallback)
            Assignment(
                user_id=u_no_match.id,
                equipe_id=team.id,
                date=date(2026, 12, 1),
                demi_journee=DemiJournee.jour,
                type_horaire_id=st_jt.id,
                heure_debut=time(8, 0),
                heure_fin=time(16, 0),
            ),
        ]
    )
    await db_session.commit()

    p_aller_id, p_retour_id = p_aller.id, p_retour.id
    f_aller_id, f_retour_id = f_aller.id, f_retour.id
    u1_id, u2_id, u3_id = u_match_parent.id, u_match_child.id, u_no_match.id

    gen = await api_client.post(
        "/api/v1/transport/generate",
        headers=_auth_headers(admin),
        json={
            "service_id": svc.id,
            "date_debut": "2026-12-01",
            "date_fin": "2026-12-01",
            "dry_run": False,
        },
    )
    assert gen.status_code == 200, gen.text
    gen_data = gen.json()
    assert gen_data["to_create"] == 4
    assert gen_data["skipped_no_trajet"] == 2
    assert len(gen_data["unmatched_samples"]) == 2
    assert gen_data["total_targeted"] == 6

    rows = (
        await db_session.execute(
            select(Transport).where(Transport.service_id == svc.id)
        )
    ).scalars().all()
    by_user_type = {(r.user_id, r.type): r for r in rows}

    assert by_user_type[(u1_id, TypeTransport.aller)].trajet_id == p_aller_id
    assert by_user_type[(u1_id, TypeTransport.aller)].heure_estimee == time(6, 30)
    assert by_user_type[(u1_id, TypeTransport.retour)].trajet_id == p_retour_id
    assert by_user_type[(u1_id, TypeTransport.retour)].heure_estimee == time(19, 25)

    assert by_user_type[(u2_id, TypeTransport.aller)].trajet_id == f_aller_id
    assert by_user_type[(u2_id, TypeTransport.aller)].heure_estimee == time(7, 0)
    assert by_user_type[(u2_id, TypeTransport.retour)].trajet_id == f_retour_id
    assert by_user_type[(u2_id, TypeTransport.retour)].heure_estimee == time(19, 40)

    assert (u3_id, TypeTransport.aller) not in by_user_type
    assert (u3_id, TypeTransport.retour) not in by_user_type


@pytest.mark.asyncio
async def test_generate_transports_quart_vs_hors_quart_as_ad_ns_and_daily_lists(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Couvre QUART vs hors QUART, AS/NS/AD/JTT/FE/MI, priorité relais MACDO Koutio, daily-lists et PDF."""
    from app.models.affectation_agent_poste import AffectationAgentPoste
    from app.models.affectation_plan_poste import AffectationPlanPoste
    from app.models.equipe_poste import EquipePoste
    from app.models.plan_roulement import PlanRoulement
    from app.models.poste import Poste
    from app.models.trajet import (
        DirectionTrajet,
        Trajet,
        TrajetArret,
        TrajetHoraire,
        TrajetParent,
    )

    svc = Service(code="TRQ", nom="Centrale Prony")
    db_session.add(svc)
    await db_session.flush()
    dept = Departement(code="DQ", nom="Exploit", service_id=svc.id)
    db_session.add(dept)
    await db_session.flush()
    t_quart = Team(nom="QUART A", departement_id=dept.id)
    t_day = Team(nom="TECH", departement_id=dept.id)
    poste = Poste(nom="Operateur")
    db_session.add_all([t_quart, t_day, poste])
    await db_session.flush()

    ep_quart = EquipePoste(equipe_id=t_quart.id, poste_id=poste.id, ordre=10)
    ep_day = EquipePoste(equipe_id=t_day.id, poste_id=poste.id, ordre=10)
    plan_quart = PlanRoulement(
        nom="QUART EXP", duree_semaines=1, est_quart=True, sequence=[], service_id=svc.id
    )
    plan_day = PlanRoulement(
        nom="4/3 TECH", duree_semaines=1, est_quart=False, sequence=[], service_id=svc.id
    )
    admin = User(
        matricule="TRQ_ADM", nom="Admin", prenom="Root", role=UserRole.admin, service_id=svc.id
    )
    u_quart = User(
        matricule="TRQ_Q", nom="Quart", prenom="Alice", role=UserRole.agent,
        service_id=svc.id, departement_id=dept.id, equipe_id=t_quart.id,
    )
    u_day = User(
        matricule="TRQ_D", nom="Tech", prenom="Bob", role=UserRole.agent,
        service_id=svc.id, departement_id=dept.id, equipe_id=t_day.id,
    )
    u_relais = User(
        matricule="TRQ_R", nom="Relais", prenom="Chloe", role=UserRole.agent,
        service_id=svc.id, departement_id=dept.id, equipe_id=t_quart.id,
    )

    st_jt = ShiftType(code="JT", nom="Jour", couleur="#2563EB", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)
    st_jtc = ShiftType(code="JTC", nom="Jour conduite", couleur="#1D4ED8", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)
    st_ntc = ShiftType(code="NTC", nom="Nuit conduite", couleur="#1E293B", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)
    st_as = ShiftType(code="AS", nom="Astreinte site", couleur="#059669", utilisable_dans_roulement=True, categorie="astreinte", est_heure_repos=False)
    st_ns = ShiftType(code="NS", nom="Nuit sup", couleur="#047857", utilisable_dans_roulement=True, categorie="astreinte", est_heure_repos=False)
    st_ad = ShiftType(code="AD", nom="Astreinte dom", couleur="#D97706", utilisable_dans_roulement=True, categorie="astreinte", est_heure_repos=False)
    st_jtt = ShiftType(code="JTT", nom="Télétravail", couleur="#64748B", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)
    st_fe = ShiftType(code="FE", nom="Formation ext", couleur="#64748B", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)
    st_mi = ShiftType(code="MI", nom="Mission ext", couleur="#64748B", utilisable_dans_roulement=True, categorie="travail", est_heure_repos=False)

    a_ferry = ArretNavette(nom="QUAI FERRY", service_id=svc.id, actif=True)
    a_macdo = ArretNavette(nom="MACDO Koutio", service_id=svc.id, actif=True)
    a_prony = ArretNavette(nom="PRONY", service_id=svc.id, actif=True)

    db_session.add_all([
        ep_quart, ep_day, plan_quart, plan_day,
        admin, u_quart, u_day, u_relais,
        st_jt, st_jtc, st_ntc, st_as, st_ns, st_ad, st_jtt, st_fe, st_mi,
        a_ferry, a_macdo, a_prony,
    ])
    await db_session.flush()

    ep_relais = EquipePoste(equipe_id=t_quart.id, poste_id=poste.id, ordre=20)
    db_session.add(ep_relais)
    await db_session.flush()

    db_session.add_all([
        AffectationAgentPoste(user_id=u_quart.id, equipe_id=t_quart.id, equipe_poste_id=ep_quart.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationPlanPoste(plan_roulement_id=plan_quart.id, equipe_id=t_quart.id, equipe_poste_id=ep_quart.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationAgentPoste(user_id=u_relais.id, equipe_id=t_quart.id, equipe_poste_id=ep_relais.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationPlanPoste(plan_roulement_id=plan_quart.id, equipe_id=t_quart.id, equipe_poste_id=ep_relais.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationAgentPoste(user_id=u_day.id, equipe_id=t_day.id, equipe_poste_id=ep_day.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationPlanPoste(plan_roulement_id=plan_day.id, equipe_id=t_day.id, equipe_poste_id=ep_day.id, poste_id=poste.id, date_debut=date(2026, 1, 1)),
        AffectationAgentArret(user_id=u_quart.id, arret_navette_id=a_ferry.id, date_debut=date(2026, 1, 1)),
        AffectationAgentArret(user_id=u_day.id, arret_navette_id=a_ferry.id, date_debut=date(2026, 1, 1)),
        AffectationAgentArret(user_id=u_relais.id, arret_navette_id=a_macdo.id, date_debut=date(2026, 1, 1)),
    ])

    # Trajets : NOUMEA-KOUTIO (parent) -> KOUTIO-PE (fille) en aller ; PE-KOUTIO (parent) -> KOUTIO-NOUMEA (fille) en retour
    p_aller = Trajet(nom="NOUMEA-KOUTIO", direction=DirectionTrajet.vers_centrale, arrets_ordonnes=[a_ferry.id, a_macdo.id], service_id=svc.id, actif=True)
    p_retour = Trajet(nom="PE-KOUTIO", direction=DirectionTrajet.vers_domicile, arrets_ordonnes=[a_prony.id, a_macdo.id], service_id=svc.id, actif=True)
    db_session.add_all([p_aller, p_retour])
    await db_session.flush()

    f_aller = Trajet(nom="KOUTIO-PE", direction=DirectionTrajet.vers_centrale, parent_trajet_id=p_aller.id, arrets_ordonnes=[a_macdo.id, a_prony.id], service_id=svc.id, actif=True)
    f_retour = Trajet(nom="KOUTIO-NOUMEA", direction=DirectionTrajet.vers_domicile, parent_trajet_id=p_retour.id, arrets_ordonnes=[a_macdo.id, a_ferry.id], service_id=svc.id, actif=True)
    db_session.add_all([f_aller, f_retour])
    await db_session.flush()

    db_session.add_all([
        TrajetParent(enfant_trajet_id=f_aller.id, parent_trajet_id=p_aller.id),
        TrajetParent(enfant_trajet_id=f_retour.id, parent_trajet_id=p_retour.id),
        TrajetArret(trajet_id=p_aller.id, arret_navette_id=a_ferry.id, ordre=1, temps_precedent_minutes=0),
        TrajetArret(trajet_id=p_aller.id, arret_navette_id=a_macdo.id, ordre=2, temps_precedent_minutes=20),
        TrajetHoraire(trajet_id=p_aller.id, heure_sur_site=time(7, 0), heure_depart_theorique=time(4, 45)),
        TrajetHoraire(trajet_id=p_aller.id, heure_sur_site=time(7, 45), heure_depart_theorique=time(5, 45)),
        TrajetHoraire(trajet_id=p_aller.id, heure_sur_site=time(19, 0), heure_depart_theorique=time(16, 45)),
        TrajetArret(trajet_id=f_aller.id, arret_navette_id=a_macdo.id, ordre=1, temps_precedent_minutes=0),
        TrajetArret(trajet_id=f_aller.id, arret_navette_id=a_prony.id, ordre=2, temps_precedent_minutes=90),
        TrajetArret(trajet_id=p_retour.id, arret_navette_id=a_prony.id, ordre=1, temps_precedent_minutes=0),
        TrajetArret(trajet_id=p_retour.id, arret_navette_id=a_macdo.id, ordre=2, temps_precedent_minutes=90),
        TrajetHoraire(trajet_id=p_retour.id, heure_sur_site=time(7, 0), heure_depart_theorique=time(7, 15)),
        TrajetHoraire(trajet_id=p_retour.id, heure_sur_site=time(16, 15), heure_depart_theorique=time(16, 30)),
        TrajetHoraire(trajet_id=p_retour.id, heure_sur_site=time(19, 0), heure_depart_theorique=time(19, 15)),
        TrajetArret(trajet_id=f_retour.id, arret_navette_id=a_macdo.id, ordre=1, temps_precedent_minutes=0),
        TrajetArret(trajet_id=f_retour.id, arret_navette_id=a_ferry.id, ordre=2, temps_precedent_minutes=20),
    ])

    # Planning :
    # u_quart (QUART) : JTC 01/01..03/01 (07-19), NTC 08/01..09/01 (19-07) -> Aller 01/01 07:00, Retour 03/01 19:00, Aller 08/01 19:00, Retour 10/01 07:00 (display 09/01 19-07)
    # u_relais (QUART, MACDO Koutio) : JTC 01/01 (07-19) -> Aller 01/01 07:00 sur KOUTIO-PE (fille!), Retour 01/01 19:00 sur PE-KOUTIO (parent!)
    # u_day (hors QUART) :
    #   - 05/01 : JT 07:45-18:45 + AS 18:45-07:00
    #   - 06/01 : JT 07:00-18:15 + AS 18:15-07:00
    #   - 07/01 : JT 07:00-16:15 + AD 16:15-07:45 (AD hors site !) -> Retour 07/01 16:15
    #   - 08/01 : JTT 07:00-16:15 (hors site), 09/01 FE, 10/01 MI -> exclus !
    #   - 12/01 : JT 07:00-19:00 + NS 19:00-07:00 -> Aller 12/01 07:00, Retour 13/01 07:00 (display 12/01 19-07)
    #   - 15/01 : JT 08:00-18:15 -> aucun trajet correspondant (skipped_no_trajet=2)
    db_session.add_all([
        Assignment(user_id=u_quart.id, equipe_id=t_quart.id, date=date(2026, 1, 1), demi_journee=DemiJournee.jour, type_horaire_id=st_jtc.id, heure_debut=time(7, 0), heure_fin=time(19, 0)),
        Assignment(user_id=u_quart.id, equipe_id=t_quart.id, date=date(2026, 1, 2), demi_journee=DemiJournee.jour, type_horaire_id=st_jtc.id, heure_debut=time(7, 0), heure_fin=time(19, 0)),
        Assignment(user_id=u_quart.id, equipe_id=t_quart.id, date=date(2026, 1, 3), demi_journee=DemiJournee.jour, type_horaire_id=st_jtc.id, heure_debut=time(7, 0), heure_fin=time(19, 0)),
        Assignment(user_id=u_quart.id, equipe_id=t_quart.id, date=date(2026, 1, 8), demi_journee=DemiJournee.nuit, type_horaire_id=st_ntc.id, heure_debut=time(19, 0), heure_fin=time(7, 0)),
        Assignment(user_id=u_quart.id, equipe_id=t_quart.id, date=date(2026, 1, 9), demi_journee=DemiJournee.nuit, type_horaire_id=st_ntc.id, heure_debut=time(19, 0), heure_fin=time(7, 0)),
        Assignment(user_id=u_relais.id, equipe_id=t_quart.id, date=date(2026, 1, 1), demi_journee=DemiJournee.jour, type_horaire_id=st_jtc.id, heure_debut=time(7, 0), heure_fin=time(19, 0)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 5), demi_journee=DemiJournee.jour, type_horaire_id=st_jt.id, heure_debut=time(7, 45), heure_fin=time(18, 45)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 5), demi_journee=DemiJournee.nuit, type_horaire_id=st_as.id, heure_debut=time(18, 45), heure_fin=time(7, 0)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 6), demi_journee=DemiJournee.jour, type_horaire_id=st_jt.id, heure_debut=time(7, 0), heure_fin=time(18, 15)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 6), demi_journee=DemiJournee.nuit, type_horaire_id=st_as.id, heure_debut=time(18, 15), heure_fin=time(7, 0)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 7), demi_journee=DemiJournee.jour, type_horaire_id=st_jt.id, heure_debut=time(7, 0), heure_fin=time(16, 15)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 7), demi_journee=DemiJournee.nuit, type_horaire_id=st_ad.id, heure_debut=time(16, 15), heure_fin=time(7, 45)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 8), demi_journee=DemiJournee.jour, type_horaire_id=st_jtt.id, heure_debut=time(7, 0), heure_fin=time(16, 15)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 9), demi_journee=DemiJournee.jour, type_horaire_id=st_fe.id, heure_debut=time(7, 0), heure_fin=time(16, 15)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 10), demi_journee=DemiJournee.jour, type_horaire_id=st_mi.id, heure_debut=time(7, 0), heure_fin=time(16, 15)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 12), demi_journee=DemiJournee.jour, type_horaire_id=st_jt.id, heure_debut=time(7, 0), heure_fin=time(19, 0)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 12), demi_journee=DemiJournee.nuit, type_horaire_id=st_ns.id, heure_debut=time(19, 0), heure_fin=time(7, 0)),
        Assignment(user_id=u_day.id, equipe_id=t_day.id, date=date(2026, 1, 15), demi_journee=DemiJournee.jour, type_horaire_id=st_jt.id, heure_debut=time(8, 0), heure_fin=time(18, 15)),
    ])
    await db_session.commit()

    p_aller_id, f_aller_id = p_aller.id, f_aller.id
    p_retour_id, f_retour_id = p_retour.id, f_retour.id
    uq_id, ur_id, ud_id = u_quart.id, u_relais.id, u_day.id
    svc_id = svc.id
    headers = _auth_headers(admin)

    gen = await api_client.post(
        "/api/v1/transport/generate",
        headers=headers,
        json={"service_id": svc_id, "date_debut": "2026-01-01", "date_fin": "2026-01-31", "dry_run": False},
    )
    assert gen.status_code == 200, gen.text
    g = gen.json()
    assert g["skipped_no_trajet"] == 2
    assert len(g["unmatched_samples"]) == 2
    assert g["to_create"] == 10

    rows = (await db_session.execute(select(Transport).where(Transport.service_id == svc_id))).scalars().all()
    by_key = {(r.user_id, r.date, r.type): r for r in rows}

    # u_quart
    assert by_key[(uq_id, date(2026, 1, 1), TypeTransport.aller)].trajet_id == p_aller_id
    assert by_key[(uq_id, date(2026, 1, 3), TypeTransport.retour)].trajet_id == f_retour_id
    assert by_key[(uq_id, date(2026, 1, 8), TypeTransport.aller)].display_demi_journee == DemiJournee.nuit
    r_q_nuit = by_key[(uq_id, date(2026, 1, 10), TypeTransport.retour)]
    assert r_q_nuit.display_date == date(2026, 1, 9)
    assert r_q_nuit.display_demi_journee == DemiJournee.nuit
    assert r_q_nuit.heure_sur_site == time(7, 0)

    # Priorité relais MACDO Koutio
    assert by_key[(ur_id, date(2026, 1, 1), TypeTransport.aller)].trajet_id == f_aller_id
    assert by_key[(ur_id, date(2026, 1, 1), TypeTransport.retour)].trajet_id == p_retour_id

    # u_day : AS maintient sur site, AD coupe le séjour, NS maintient la nuit, JTT/FE/MI exclus
    assert (ud_id, date(2026, 1, 5), TypeTransport.aller) in by_key
    assert (ud_id, date(2026, 1, 6), TypeTransport.aller) not in by_key
    assert by_key[(ud_id, date(2026, 1, 7), TypeTransport.retour)].heure_sur_site == time(16, 15)
    assert (ud_id, date(2026, 1, 12), TypeTransport.aller) in by_key
    r_ns = by_key[(ud_id, date(2026, 1, 13), TypeTransport.retour)]
    assert r_ns.display_date == date(2026, 1, 12)
    assert r_ns.display_demi_journee == DemiJournee.nuit

    # daily-lists : uniquement les jours avec navettes, arrêts non vides, indicateurs temporels & correspondance parent/fille
    dl_resp = await api_client.get(
        "/api/v1/transport/daily-lists",
        headers=headers,
        params={"service_id": svc_id, "date_debut": "2026-01-01", "date_fin": "2026-01-31"},
    )
    assert dl_resp.status_code == 200, dl_resp.text
    days = dl_resp.json()
    assert [d["date"] for d in days] == [
        "2026-01-01",
        "2026-01-03",
        "2026-01-05",
        "2026-01-07",
        "2026-01-08",
        "2026-01-10",
        "2026-01-12",
        "2026-01-13",
    ]
    for d in days:
        assert d["temporal_status"] in ("past", "today", "future")
        for c in d["creneaux"]:
            assert isinstance(c["is_past"], bool)
            for tr in c["trajets"]:
                assert all(len(a["passagers"]) > 0 for a in tr["arrets"])
    day1 = days[0]
    aller_slot = next(c for c in day1["creneaux"] if c["type"] == "aller")
    child_tr = next(t for t in aller_slot["trajets"] if t["trajet_id"] == f_aller_id)
    assert child_tr["correspondance_count"] == 1
    assert child_tr["total_passagers"] == 2
    assert "NOUMEA-KOUTIO (1)" in child_tr["correspondance_sources"]
    # Trajet fille : uniquement l'arrêt desservi par u_relais (MACDO Koutio)
    assert [a["arret_nom"] for a in child_tr["arrets"]] == ["MACDO Koutio"]

    # Export PDF structuré valide
    pdf_resp = await api_client.get(
        "/api/v1/export/pdf",
        headers=headers,
        params={"type": "transport", "service_id": svc_id, "start_date": "2026-01-01", "end_date": "2026-01-31"},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_auto_scheduler_purge_partial_config_and_planning_meta(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Teste transport_scheduler (due/purge M-1/préservation passé M+manuels), bypass API, PUT partiel et /planning/meta."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from app.models.transport_config import TransportConfig
    from app.services.transport_scheduler import (
        is_service_due,
        run_auto_generate_for_service,
    )

    tz = ZoneInfo("Pacific/Noumea")
    # 2026-12-28 01:00 local Nouméa (UTC+11) = 2026-12-27 14:00 UTC
    now_local = datetime(2026, 12, 28, 1, 0, tzinfo=tz)
    now_utc = now_local.astimezone(timezone.utc)

    # is_service_due : daily, every_12h, weekly
    cfg_daily = TransportConfig(
        service_id=1,
        actif=True,
        auto_generate_enabled=True,
        auto_generate_frequency="daily",
        auto_generate_time=time(0, 0),
        last_auto_generated_at=datetime(2026, 12, 27, 1, 0, tzinfo=tz).astimezone(timezone.utc),
    )
    assert is_service_due(cfg_daily, tz, now_utc) is True
    cfg_daily.last_auto_generated_at = datetime(2026, 12, 28, 0, 5, tzinfo=tz).astimezone(timezone.utc)
    assert is_service_due(cfg_daily, tz, now_utc) is False

    cfg_12h = TransportConfig(
        service_id=1,
        actif=True,
        auto_generate_enabled=True,
        auto_generate_frequency="every_12h",
        auto_generate_time=time(0, 0),
        last_auto_generated_at=datetime(2026, 12, 27, 13, 0, tzinfo=tz).astimezone(timezone.utc),
    )
    assert is_service_due(cfg_12h, tz, now_utc) is True

    cfg_weekly = TransportConfig(
        service_id=1,
        actif=True,
        auto_generate_enabled=True,
        auto_generate_frequency="weekly",
        auto_generate_time=time(0, 0),
        auto_generate_weekday=0,  # 2026-12-28 est un lundi
        last_auto_generated_at=datetime(2026, 12, 27, 23, 0, tzinfo=tz).astimezone(timezone.utc),
    )
    assert is_service_due(cfg_weekly, tz, now_utc) is True

    # Seed service, agent, arrêt, trajet, créneaux futurs + transports M-1 / passé M / manuel futur
    env = await _seed_transport_env(db_session)
    s1 = env["s1"]
    a1 = env["agent_1"]
    t1 = env["t1"]
    st_jt = env["st_jt"]
    arret_m = env["arret_moselle"]
    arret_v = env["arret_vata"]
    admin_headers = _auth_headers(env["admin"])
    agent_headers = _auth_headers(a1)

    # 1 transport M-1 (doit être purgé), 1 transport passé de M (doit rester), 1 manuel futur (doit être préservé)
    # (agent_1 a déjà une affectation arrêt Moselle ouverte depuis le 01/05/2026 via _seed_transport_env)
    db_session.add_all([
        Transport(
            user_id=a1.id,
            service_id=s1.id,
            date=date(2026, 11, 20),
            type=TypeTransport.aller,
            arret_navette_id=arret_m.id,
            statut=TransportStatut.planifie,
            is_manual=False,
        ),
        Transport(
            user_id=a1.id,
            service_id=s1.id,
            date=date(2026, 12, 10),
            type=TypeTransport.aller,
            arret_navette_id=arret_m.id,
            statut=TransportStatut.planifie,
            is_manual=False,
        ),
        Transport(
            user_id=a1.id,
            service_id=s1.id,
            date=date(2026, 12, 29),
            type=TypeTransport.aller,
            arret_navette_id=arret_v.id,
            statut=TransportStatut.confirme,
            is_manual=True,
        ),
        Assignment(
            user_id=a1.id,
            equipe_id=t1.id,
            date=date(2026, 12, 29),
            demi_journee=DemiJournee.jour,
            type_horaire_id=st_jt.id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
        Assignment(
            user_id=a1.id,
            equipe_id=t1.id,
            date=date(2027, 1, 15),
            demi_journee=DemiJournee.jour,
            type_horaire_id=st_jt.id,
            heure_debut=time(7, 0),
            heure_fin=time(19, 0),
        ),
    ])
    await db_session.commit()

    # PUT partiel : emails puis planification -> ne doivent pas s'écraser mutuellement
    p1 = await api_client.put(
        f"/api/v1/admin/transport/config/{s1.id}",
        headers=admin_headers,
        json={"email_transporteur": "bus@pe.nc", "email_interne": "ops@pe.nc", "actif": True},
    )
    assert p1.status_code == 200
    p2 = await api_client.put(
        f"/api/v1/admin/transport/config/{s1.id}",
        headers=admin_headers,
        json={
            "auto_generate_enabled": True,
            "auto_generate_frequency": "every_12h",
            "auto_generate_time": "05:30:00",
            "horizon_mois": 2,
            "purge_previous_months": True,
        },
    )
    assert p2.status_code == 200
    p2_data = p2.json()
    assert p2_data["email_transporteur"] == "bus@pe.nc"
    assert p2_data["email_interne"] == "ops@pe.nc"
    assert p2_data["auto_generate_frequency"] == "every_12h"

    cfg_db = (
        await db_session.execute(select(TransportConfig).where(TransportConfig.service_id == s1.id))
    ).scalar_one()
    res = await run_auto_generate_for_service(
        db_session, s1, cfg_db, now_utc=now_utc, conserver_modifications=True
    )
    assert res["purged_old"] == 1
    assert res["date_debut"] == date(2026, 12, 28)
    assert res["date_fin"] == date(2027, 1, 31)
    assert res["preserved"] == 1
    assert res["to_create"] == 3  # 29/12 retour + 15/01 aller & retour
    assert cfg_db.last_auto_generated_at is not None
    assert cfg_db.last_auto_generate_summary

    remaining_dates = sorted(
        (
            await db_session.execute(
                select(Transport.date, Transport.type, Transport.is_manual).where(
                    Transport.service_id == s1.id
                )
            )
        ).all()
    )
    assert (date(2026, 11, 20), TypeTransport.aller, False) not in remaining_dates
    assert (date(2026, 12, 10), TypeTransport.aller, False) in remaining_dates
    assert (date(2026, 12, 29), TypeTransport.aller, True) in remaining_dates
    assert (date(2027, 1, 15), TypeTransport.aller, False) in remaining_dates

    # Bypass API : 403 pour agent, 200 pour admin
    forbidden = await api_client.post(
        "/api/v1/admin/transport/auto-generate/run",
        headers=agent_headers,
        json={"service_id": s1.id},
    )
    assert forbidden.status_code == 403

    bypass = await api_client.post(
        "/api/v1/admin/transport/auto-generate/run",
        headers=admin_headers,
        json={"service_id": s1.id, "conserver_modifications": True},
    )
    assert bypass.status_code == 200, bypass.text
    assert len(bypass.json()["results"]) == 1

    # /api/v1/planning/meta expose arrets_navette, trajets et agent.arret_navette_id (cloisonné par service)
    meta_resp = await api_client.get("/api/v1/planning/meta", headers=agent_headers)
    assert meta_resp.status_code == 200, meta_resp.text
    meta = meta_resp.json()
    assert len(meta["arrets_navette"]) >= 2
    assert all(a["service_id"] == s1.id for a in meta["arrets_navette"])
    assert len(meta["trajets"]) >= 2
    assert all(t["service_id"] == s1.id for t in meta["trajets"])
    ag_meta = next(x for x in meta["agents"] if x["id"] == a1.id)
    assert ag_meta["arret_navette_id"] == arret_m.id
