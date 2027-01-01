"""Tests unitaires et d'intégration pour l'export et l'import JSON sécurisé (Bloc 5.3)."""
from datetime import date, time

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.core.seed import VACANT_AGENT_MATRICULE, seed_vacant_agent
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
from app.services.json_export import EXPORT_TABLES


def _auth_headers(user: User) -> dict[str, str]:
    token, _, _ = create_access_token(user.id, user.matricule, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _seed_full_json_env(
    db_session: AsyncSession,
    *,
    admin_password: str = "AdminPass99!",
) -> dict:
    """Peuple les 14 tables avec circularité manager_id, POSTE_VACANT et séquence roulement."""
    s1 = Service(
        code="JSVC1",
        nom="Centrale Nord",
        fuseau_horaire="Pacific/Noumea",
        adresse="BP 123 Nouméa",
    )
    db_session.add(s1)
    await db_session.flush()

    d1 = Departement(code="JDEP1", nom="Conduite", service_id=s1.id, ordre=1)
    db_session.add(d1)
    await db_session.flush()

    p1 = Poste(nom="Chef de quart", description="Responsable quart")
    p2 = Poste(nom="Opérateur", description="Opérateur salle")
    db_session.add_all([p1, p2])
    await db_session.flush()

    st_jt = ShiftType(
        code="JT",
        nom="Jour travaillé",
        couleur="#2563EB",
        utilisable_dans_roulement=True,
        est_heure_repos=False,
    )
    st_repos = ShiftType(
        code="REPOS",
        nom="Repos",
        couleur="#6B7280",
        utilisable_dans_roulement=True,
        est_heure_repos=True,
    )
    db_session.add_all([st_jt, st_repos])
    await db_session.flush()

    jf1 = JourFerie(
        nom="Noël",
        type=TypeJourFerie.date_annuel,
        jour=25,
        mois=12,
        service_id=s1.id,
    )
    db_session.add(jf1)
    await db_session.flush()

    t1 = Team(
        nom="Quart A",
        description="Équipe A",
        departement_id=d1.id,
        couleur="#2563EB",
        ordre=1,
        effectif_cible=4,
    )
    db_session.add(t1)
    await db_session.flush()

    admin = User(
        matricule="J_ADM",
        nom="Admin",
        prenom="Root",
        email="admin.json@enercal.nc",
        role=UserRole.admin,
        service_id=s1.id,
        departement_id=d1.id,
        password_hash=hash_password(admin_password),
        is_local_account=True,
        is_active=True,
    )
    cadre = User(
        matricule="J_CAD",
        nom="Cadre",
        prenom="Paul",
        role=UserRole.cadre,
        service_id=s1.id,
        departement_id=d1.id,
    )
    mgr = User(
        matricule="J_MGR",
        nom="Manager",
        prenom="Luc",
        role=UserRole.manager,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    agent = User(
        matricule="J_AG1",
        nom="Dupont",
        prenom="Alice",
        role=UserRole.agent,
        service_id=s1.id,
        departement_id=d1.id,
        equipe_id=t1.id,
    )
    db_session.add_all([admin, cadre, mgr, agent])
    await db_session.flush()

    # Circularité teams.manager_id <-> users.equipe_id
    t1.manager_id = mgr.id

    vacant = await seed_vacant_agent(db_session)

    pj1 = PlanRoulementJournalier(
        nom="Matin 07-19",
        description="Poste de jour",
        type_horaire_id=st_jt.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        service_id=s1.id,
    )
    pj2 = PlanRoulementJournalier(
        nom="Repos 24h",
        type_horaire_id=st_repos.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        service_id=s1.id,
    )
    db_session.add_all([pj1, pj2])
    await db_session.flush()

    pr1 = PlanRoulement(
        nom="Cycle 2 semaines",
        description="Roulement standard",
        duree_semaines=2,
        sequence=[
            {
                "semaine": 1,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj1.id]},
                    {"jour": 2, "plan_journalier_ids": [pj2.id]},
                ],
            },
            {
                "semaine": 2,
                "jours": [
                    {"jour": 1, "plan_journalier_ids": [pj1.id, pj2.id]},
                ],
            },
        ],
        service_id=s1.id,
    )
    db_session.add(pr1)
    await db_session.flush()

    ep1 = EquipePoste(equipe_id=t1.id, poste_id=p1.id, ordre=1)
    ep2 = EquipePoste(equipe_id=t1.id, poste_id=p2.id, ordre=2)
    db_session.add_all([ep1, ep2])
    await db_session.flush()

    epjf1 = EquipePosteJourFerie(equipe_poste_id=ep1.id, jour_ferie_id=jf1.id)
    db_session.add(epjf1)
    await db_session.flush()

    # Affectations : agent sur p1, POSTE_VACANT sur p2 (et p1 ultérieur) avec allow_multi_poste=True
    aff_ag = AffectationAgentPoste(
        user_id=agent.id,
        equipe_poste_id=ep1.id,
        equipe_id=t1.id,
        poste_id=p1.id,
        date_debut=date(2026, 5, 1),
        date_fin=date(2026, 5, 31),
        allow_multi_poste=False,
    )
    aff_vac_1 = AffectationAgentPoste(
        user_id=vacant.id,
        equipe_poste_id=ep2.id,
        equipe_id=t1.id,
        poste_id=p2.id,
        date_debut=date(2026, 5, 1),
        date_fin=None,
        allow_multi_poste=True,
    )
    aff_vac_2 = AffectationAgentPoste(
        user_id=vacant.id,
        equipe_poste_id=ep1.id,
        equipe_id=t1.id,
        poste_id=p1.id,
        date_debut=date(2026, 6, 1),
        date_fin=None,
        allow_multi_poste=True,
    )
    aff_plan = AffectationPlanPoste(
        plan_roulement_id=pr1.id,
        equipe_poste_id=ep1.id,
        equipe_id=t1.id,
        poste_id=p1.id,
        date_debut=date(2026, 5, 1),
        date_fin=None,
    )
    db_session.add_all([aff_ag, aff_vac_1, aff_vac_2, aff_plan])
    await db_session.flush()

    assign1 = Assignment(
        user_id=agent.id,
        equipe_id=t1.id,
        equipe_poste_id=ep1.id,
        poste_id=p1.id,
        date=date(2026, 5, 4),
        demi_journee=DemiJournee.jour,
        type_horaire_id=st_jt.id,
        plan_journalier_id=pj1.id,
        heure_debut=time(7, 0),
        heure_fin=time(19, 0),
        statut=AssignmentStatut.planifie,
        is_manual=False,
        created_by=admin.id,
    )
    db_session.add(assign1)
    await db_session.commit()

    return {
        "s1": s1,
        "d1": d1,
        "p1": p1,
        "p2": p2,
        "st_jt": st_jt,
        "st_repos": st_repos,
        "jf1": jf1,
        "t1": t1,
        "admin": admin,
        "cadre": cadre,
        "mgr": mgr,
        "agent": agent,
        "vacant": vacant,
        "pj1": pj1,
        "pj2": pj2,
        "pr1": pr1,
        "ep1": ep1,
        "ep2": ep2,
        "epjf1": epjf1,
        "assign1": assign1,
    }


def _minimal_valid_payload(*, include_active_admin: bool = True) -> dict:
    users = []
    if include_active_admin:
        users.append(
            {
                "id": 1,
                "matricule": "MIN_ADM",
                "nom": "Admin",
                "prenom": "Min",
                "role": "admin",
                "statut": "encadrant",
                "type_agent": "enercal",
                "is_local_account": True,
                "is_active": True,
                "is_vacant_placeholder": False,
            }
        )
    return {
        "format_version": "1.0",
        "exported_at": "2026-05-01T10:00:00Z",
        "exported_by": "MIN_ADM",
        "config": {"app_env": "test", "seuil_hebdo_heures": 39.0},
        "data": {
            "services": [],
            "departements": [],
            "postes": [],
            "shift_types": [],
            "jours_feries": [],
            "teams": [],
            "users": users,
            "plans_roulement_journalier": [],
            "plans_roulement": [],
            "equipe_postes": [],
            "equipe_poste_jours_feries": [],
            "affectations_agent_poste": [],
            "affectations_plan_poste": [],
            "assignments": [],
        },
    }


@pytest.mark.asyncio
async def test_export_import_json_rbac(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie 401 sans auth et 403 pour agent, manager et cadre sur GET /json et POST /json/import."""
    env = await _seed_full_json_env(db_session)
    payload = _minimal_valid_payload()

    assert (await api_client.get("/api/v1/export/json")).status_code == 401
    assert (
        await api_client.post("/api/v1/export/json/import", json=payload)
    ).status_code == 401

    for role_key in ("agent", "mgr", "cadre"):
        headers = _auth_headers(env[role_key])
        r_get = await api_client.get("/api/v1/export/json", headers=headers)
        assert r_get.status_code == 403

        r_post = await api_client.post(
            "/api/v1/export/json/import",
            json=payload,
            headers=headers,
        )
        assert r_post.status_code == 403


@pytest.mark.asyncio
async def test_export_json_structure_headers_and_no_secrets(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie les 14 tables, les headers sécurisés, et l'absence totale de secrets."""
    secret_sentinels = {
        "LDAP_BIND_PASSWORD": "SUPER_SECRET_LDAP_PASSWORD_XYZ",
        "SECRET_KEY": "SUPER_SECRET_JWT_KEY_MIN_32_CHARS_XYZ",
        "DATABASE_URL": "postgresql+asyncpg://secretuser:secretpass@db:5432/planning_pe",
        "REDIS_URL": "redis://:secretredis@redis:6379/1",
        "LDAP_BIND_DN": "cn=secret-bind,dc=enercal,dc=nc",
    }
    for attr, val in secret_sentinels.items():
        monkeypatch.setattr(settings, attr, val)

    env = await _seed_full_json_env(db_session, admin_password="MyRawPassword123!")
    headers = _auth_headers(env["admin"])

    # Vérifie aussi X-Content-Type-Options: nosniff sur GET /pdf (Bloc 5.2)
    r_pdf = await api_client.get(
        "/api/v1/export/pdf",
        params={"type": "planning", "start_date": "2026-05-01", "end_date": "2026-05-07"},
        headers=headers,
    )
    assert r_pdf.status_code == 200
    assert r_pdf.headers.get("x-content-type-options") == "nosniff"

    resp = await api_client.get("/api/v1/export/json", headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json; charset=utf-8"
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("cache-control") == "no-store"
    disposition = resp.headers.get("content-disposition", "")
    assert 'attachment; filename="planning_pe_export_' in disposition
    assert disposition.endswith('.json"')

    body = resp.json()
    assert body["format_version"] == "1.0"
    assert body["exported_by"] == env["admin"].matricule
    assert list(body["data"].keys()) == list(EXPORT_TABLES)
    for table_name in EXPORT_TABLES:
        assert len(body["data"][table_name]) >= 1, f"Table {table_name} vide"

    raw_text = resp.text
    for forbidden_key in (
        "password_hash",
        "ldap_bind_password",
        "LDAP_BIND_PASSWORD",
        "SECRET_KEY",
        "DATABASE_URL",
        "REDIS_URL",
        "LDAP_BIND_DN",
    ):
        assert forbidden_key not in raw_text

    for secret_val in secret_sentinels.values():
        assert secret_val not in raw_text
    assert env["admin"].password_hash not in raw_text


@pytest.mark.asyncio
async def test_import_json_validation_errors(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie les erreurs 422 : format_version, champs secrets/inconnus, FK orphelines, replace sans admin."""
    env = await _seed_full_json_env(db_session)
    headers = _auth_headers(env["admin"])

    # 1. Mauvaise format_version
    bad_ver = _minimal_valid_payload()
    bad_ver["format_version"] = "2.0"
    r1 = await api_client.post(
        "/api/v1/export/json/import", json=bad_ver, headers=headers
    )
    assert r1.status_code == 422

    # 2. Champ secret dans users (password_hash) ou config (SECRET_KEY)
    bad_user_secret = _minimal_valid_payload()
    bad_user_secret["data"]["users"][0]["password_hash"] = "$2b$12$fake"
    r2 = await api_client.post(
        "/api/v1/export/json/import", json=bad_user_secret, headers=headers
    )
    assert r2.status_code == 422

    bad_cfg_secret = _minimal_valid_payload()
    bad_cfg_secret["config"]["SECRET_KEY"] = "leak"
    r3 = await api_client.post(
        "/api/v1/export/json/import", json=bad_cfg_secret, headers=headers
    )
    assert r3.status_code == 422

    # 3. FK orpheline + plan_journalier_id orphelin dans sequence -> INVALID_IMPORT_REFERENCES
    bad_fk = _minimal_valid_payload()
    bad_fk["data"]["services"] = [{"id": 1, "code": "S1", "nom": "Service 1"}]
    bad_fk["data"]["departements"] = [
        {"id": 1, "code": "D1", "nom": "Dept 1", "service_id": 999, "ordre": 1}
    ]
    bad_fk["data"]["plans_roulement"] = [
        {
            "id": 1,
            "nom": "Plan 1",
            "duree_semaines": 1,
            "service_id": 1,
            "sequence": [
                {"semaine": 1, "jours": [{"jour": 1, "plan_journalier_ids": [777]}]}
            ],
        }
    ]
    r4 = await api_client.post(
        "/api/v1/export/json/import", json=bad_fk, headers=headers
    )
    assert r4.status_code == 422
    assert r4.json()["code"] == "INVALID_IMPORT_REFERENCES"

    # 4. replace sans admin actif -> IMPORT_NO_ADMIN
    no_admin_payload = _minimal_valid_payload(include_active_admin=False)
    no_admin_payload["data"]["users"] = [
        {
            "id": 1,
            "matricule": "INACT_ADM",
            "nom": "Admin",
            "prenom": "Off",
            "role": "admin",
            "is_active": False,
            "is_vacant_placeholder": False,
        },
        {
            "id": 2,
            "matricule": "VAC_ADM",
            "nom": "Vacant",
            "prenom": "Admin",
            "role": "admin",
            "is_active": True,
            "is_vacant_placeholder": True,
        },
    ]
    r5 = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace"},
        json=no_admin_payload,
        headers=headers,
    )
    assert r5.status_code == 422
    assert r5.json()["code"] == "IMPORT_NO_ADMIN"


@pytest.mark.asyncio
async def test_import_json_dry_run_no_writes(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie que dry_run=true n'écrit rien en base en mode merge et replace."""
    env = await _seed_full_json_env(db_session)
    headers = _auth_headers(env["admin"])

    # Merge dry_run avec un nouveau service + nouveau poste
    merge_payload = _minimal_valid_payload(include_active_admin=False)
    merge_payload["data"]["services"] = [
        {"id": 500, "code": "DRY_SVC", "nom": "Service DryRun"}
    ]
    merge_payload["data"]["postes"] = [{"id": 500, "nom": "Poste DryRun"}]

    r_merge_dry = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "true"},
        json=merge_payload,
        headers=headers,
    )
    assert r_merge_dry.status_code == 200
    body_merge = r_merge_dry.json()
    assert body_merge["mode"] == "merge"
    assert body_merge["dry_run"] is True
    assert body_merge["total_created"] == 2

    svc_dry = (
        await db_session.execute(select(Service).where(Service.code == "DRY_SVC"))
    ).scalar_one_or_none()
    assert svc_dry is None

    # Replace dry_run avec seulement 1 admin minimal
    replace_payload = _minimal_valid_payload(include_active_admin=True)
    r_replace_dry = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "true"},
        json=replace_payload,
        headers=headers,
    )
    assert r_replace_dry.status_code == 200
    assert r_replace_dry.json()["dry_run"] is True

    # Les données initiales doivent être intactes
    svc_count = (await db_session.execute(select(func.count(Service.id)))).scalar_one()
    assign_count = (
        await db_session.execute(select(func.count(Assignment.id)))
    ).scalar_one()
    assert svc_count == 1
    assert assign_count == 1


@pytest.mark.asyncio
async def test_import_json_merge_remapping_and_idempotence(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le merge avec IDs décalés, remapping sequence JSON, préservation password_hash et idempotence."""
    # Pré-remplir la base avec des données existantes pour décaler tous les IDs
    other_svc = Service(code="OTHER_S", nom="Autre Service")
    other_poste = Poste(nom="Autre Poste")
    other_st = ShiftType(code="OTH", nom="Autre Shift", couleur="#111111")
    existing_admin = User(
        matricule="J_ADM",
        nom="OldAdmin",
        prenom="KeepHash",
        role=UserRole.admin,
        password_hash=hash_password("ExistingAdminSecret!"),
        is_local_account=True,
        is_active=True,
    )
    db_session.add_all([other_svc, other_poste, other_st, existing_admin])
    await db_session.flush()

    other_dept = Departement(
        code="OTHER_D", nom="Autre Dept", service_id=other_svc.id, ordre=1
    )
    db_session.add(other_dept)
    await db_session.flush()

    other_team = Team(nom="Autre Équipe", departement_id=other_dept.id)
    db_session.add(other_team)
    await db_session.commit()

    headers = _auth_headers(existing_admin)

    # Dump externe avec IDs élevés (9000+) et legacy plan_journalier_id dans sequence
    external_dump = {
        "format_version": "1.0",
        "exported_at": "2026-05-01T12:00:00Z",
        "exported_by": "EXT_ADMIN",
        "config": {"app_env": "prod", "seuil_hebdo_heures": 39.0},
        "data": {
            "services": [
                {
                    "id": 9001,
                    "code": "MRG_SVC",
                    "nom": "Service Mergé",
                    "fuseau_horaire": "Pacific/Noumea",
                    "adresse": None,
                }
            ],
            "departements": [
                {
                    "id": 9010,
                    "code": "MRG_DEP",
                    "nom": "Département Mergé",
                    "service_id": 9001,
                    "ordre": 5,
                    "date_cloture": None,
                }
            ],
            "postes": [
                {"id": 9020, "nom": "Poste Mergé A", "description": "Desc A"},
                {"id": 9021, "nom": "Poste Mergé B", "description": "Desc B"},
            ],
            "shift_types": [
                {
                    "id": 9030,
                    "code": "MRG_JT",
                    "nom": "Jour Mergé",
                    "couleur": "#2563EB",
                    "utilisable_dans_roulement": True,
                    "est_heure_repos": False,
                }
            ],
            "jours_feries": [
                {
                    "id": 9040,
                    "nom": "Férié Mergé",
                    "jour": 14,
                    "mois": 7,
                    "date": None,
                    "type": "date_annuel",
                    "service_id": 9001,
                }
            ],
            "teams": [
                {
                    "id": 9050,
                    "nom": "Équipe Mergée",
                    "description": None,
                    "departement_id": 9010,
                    "couleur": "#10B981",
                    "ordre": 1,
                    "manager_id": 9061,
                    "effectif_cible": 3,
                }
            ],
            "users": [
                {
                    "id": 9060,
                    "matricule": "J_ADM",
                    "nom": "Admin",
                    "prenom": "Merged",
                    "role": "admin",
                    "statut": "encadrant",
                    "type_agent": "enercal",
                    "service_id": 9001,
                    "departement_id": 9010,
                    "is_local_account": True,
                    "is_active": True,
                    "is_vacant_placeholder": False,
                },
                {
                    "id": 9061,
                    "matricule": "MRG_MGR",
                    "nom": "Chef",
                    "prenom": "Équipe",
                    "role": "manager",
                    "statut": "maitrise",
                    "type_agent": "enercal",
                    "service_id": 9001,
                    "departement_id": 9010,
                    "equipe_id": 9050,
                    "is_local_account": False,
                    "is_active": True,
                    "is_vacant_placeholder": False,
                },
                {
                    "id": 9062,
                    "matricule": VACANT_AGENT_MATRICULE,
                    "nom": "Vacant",
                    "prenom": "Poste",
                    "role": "agent",
                    "statut": "executant",
                    "type_agent": "enercal",
                    "is_local_account": False,
                    "is_active": True,
                    "is_vacant_placeholder": True,
                },
            ],
            "plans_roulement_journalier": [
                {
                    "id": 9070,
                    "nom": "PJ Mergé",
                    "description": None,
                    "type_horaire_id": 9030,
                    "heure_debut": "07:00:00",
                    "heure_fin": "19:00:00",
                    "pause_debut": None,
                    "pause_fin": None,
                    "service_id": 9001,
                }
            ],
            "plans_roulement": [
                {
                    "id": 9080,
                    "nom": "PR Mergé",
                    "description": None,
                    "duree_semaines": 1,
                    "sequence": [
                        {
                            "semaine": 1,
                            "jours": [{"jour": 1, "plan_journalier_id": 9070}],
                        }
                    ],
                    "service_id": 9001,
                }
            ],
            "equipe_postes": [
                {"id": 9090, "equipe_id": 9050, "poste_id": 9020, "ordre": 1}
            ],
            "equipe_poste_jours_feries": [
                {"id": 9100, "equipe_poste_id": 9090, "jour_ferie_id": 9040}
            ],
            "affectations_agent_poste": [
                {
                    "id": 9110,
                    "user_id": 9062,
                    "poste_id": 9020,
                    "equipe_id": 9050,
                    "date_debut": "2026-06-01",
                    "date_fin": None,
                    "allow_multi_poste": True,
                },
                {
                    "id": 9111,
                    "user_id": 9062,
                    "poste_id": 9021,
                    "equipe_id": 9050,
                    "date_debut": "2026-06-01",
                    "date_fin": None,
                    "allow_multi_poste": True,
                },
            ],
            "affectations_plan_poste": [
                {
                    "id": 9120,
                    "plan_roulement_id": 9080,
                    "poste_id": 9020,
                    "equipe_id": 9050,
                    "date_debut": "2026-06-01",
                    "date_fin": None,
                }
            ],
            "assignments": [
                {
                    "id": 9130,
                    "user_id": 9061,
                    "equipe_id": 9050,
                    "poste_id": 9020,
                    "date": "2026-06-02",
                    "demi_journee": "07-19",
                    "type_horaire_id": 9030,
                    "plan_journalier_id": 9070,
                    "statut": "planifie",
                    "is_manual": False,
                    "created_by": 9060,
                }
            ],
        },
    }

    r_merge_1 = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=external_dump,
        headers=headers,
    )
    assert r_merge_1.status_code == 200
    b1 = r_merge_1.json()
    assert b1["tables"]["users"]["updated"] == 1
    assert b1["tables"]["users"]["created"] == 2

    # Vérifier remapping des IDs, circularité et sequence JSON
    db_session.expire_all()
    reloaded_admin = (
        await db_session.execute(select(User).where(User.matricule == "J_ADM"))
    ).scalar_one()
    assert reloaded_admin.prenom == "Merged"
    assert verify_password("ExistingAdminSecret!", reloaded_admin.password_hash or "")

    merged_team = (
        await db_session.execute(select(Team).where(Team.nom == "Équipe Mergée"))
    ).scalar_one()
    merged_mgr = (
        await db_session.execute(select(User).where(User.matricule == "MRG_MGR"))
    ).scalar_one()
    assert merged_team.manager_id == merged_mgr.id
    assert merged_mgr.equipe_id == merged_team.id

    merged_pj = (
        await db_session.execute(
            select(PlanRoulementJournalier).where(PlanRoulementJournalier.nom == "PJ Mergé")
        )
    ).scalar_one()
    merged_pr = (
        await db_session.execute(
            select(PlanRoulement).where(PlanRoulement.nom == "PR Mergé")
        )
    ).scalar_one()
    assert merged_pj.id != 9070
    assert merged_pr.sequence == [
        {"semaine": 1, "jours": [{"jour": 1, "plan_journalier_ids": [merged_pj.id]}]}
    ]

    # Les données préexistantes n'ont pas été supprimées
    assert (
        await db_session.execute(select(Service).where(Service.code == "OTHER_S"))
    ).scalar_one_or_none() is not None

    # 2e merge identique -> idempotence stricte (0 créé, 0 mis à jour)
    r_merge_2 = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=external_dump,
        headers=headers,
    )
    assert r_merge_2.status_code == 200
    b2 = r_merge_2.json()
    assert b2["total_created"] == 0
    assert b2["total_updated"] == 0
    assert b2["total_skipped"] > 0


@pytest.mark.asyncio
async def test_import_json_replace_roundtrip_and_sequence_reset(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le roundtrip complet en mode replace, la préservation du password_hash et le reset des séquences."""
    env = await _seed_full_json_env(db_session, admin_password="ReplaceSecret42!")
    headers = _auth_headers(env["admin"])

    export_resp = await api_client.get("/api/v1/export/json", headers=headers)
    assert export_resp.status_code == 200
    exported_payload = export_resp.json()

    # Ajouter une donnée supplémentaire qui devra disparaître après replace
    extra_svc = Service(code="EXTRA_TMP", nom="À supprimer")
    db_session.add(extra_svc)
    await db_session.commit()

    r_replace = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=exported_payload,
        headers=headers,
    )
    assert r_replace.status_code == 200
    rep_body = r_replace.json()
    assert rep_body["mode"] == "replace"
    assert rep_body["dry_run"] is False
    assert rep_body["total_updated"] == 0
    assert rep_body["total_skipped"] == 0
    assert rep_body["total_created"] == sum(
        len(exported_payload["data"][tbl]) for tbl in EXPORT_TABLES
    )

    db_session.expire_all()
    assert (
        await db_session.execute(select(Service).where(Service.code == "EXTRA_TMP"))
    ).scalar_one_or_none() is None

    reloaded_admin = (
        await db_session.execute(select(User).where(User.matricule == "J_ADM"))
    ).scalar_one()
    assert verify_password("ReplaceSecret42!", reloaded_admin.password_hash or "")

    reloaded_team = (
        await db_session.execute(select(Team).where(Team.id == env["t1"].id))
    ).scalar_one()
    assert reloaded_team.manager_id == env["mgr"].id

    # Vérifier la réinitialisation des séquences PostgreSQL via de nouveaux INSERT sans ID explicite
    new_svc = Service(code="AFTER_REP", nom="Post Replace")
    db_session.add(new_svc)
    await db_session.flush()
    assert new_svc.id > env["s1"].id

    new_user = User(
        matricule="AFTER_USR",
        nom="Nouveau",
        prenom="PostReplace",
        role=UserRole.agent,
        service_id=new_svc.id,
    )
    db_session.add(new_user)
    await db_session.commit()
    assert new_user.id > env["vacant"].id


@pytest.mark.asyncio
async def test_json_import_replace_purges_trajet_hierarchy(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie que l'import replace purge des trajets parent/fille, trajet_arrets et trajet_horaires sans erreur FK."""
    from app.models.arret_navette import ArretNavette
    from app.models.trajet import (
        DirectionTrajet,
        Trajet,
        TrajetArret,
        TrajetHoraire,
        TrajetParent,
    )

    env = await _seed_full_json_env(db_session, admin_password="ReplaceSecret42!")
    headers = _auth_headers(env["admin"])

    export_resp = await api_client.get("/api/v1/export/json", headers=headers)
    assert export_resp.status_code == 200
    exported_payload = export_resp.json()

    arret = ArretNavette(nom="Arrêt Purge", service_id=env["s1"].id, actif=True)
    db_session.add(arret)
    await db_session.flush()

    parent = Trajet(
        nom="Parent Purge",
        direction=DirectionTrajet.vers_centrale,
        arrets_ordonnes=[arret.id],
        temps_vers_service_minutes=15,
        service_id=env["s1"].id,
        actif=True,
    )
    db_session.add(parent)
    await db_session.flush()

    child = Trajet(
        nom="Fille Purge",
        direction=DirectionTrajet.vers_centrale,
        parent_trajet_id=parent.id,
        arrets_ordonnes=[arret.id],
        temps_vers_service_minutes=10,
        service_id=env["s1"].id,
        actif=True,
    )
    db_session.add(child)
    await db_session.flush()

    db_session.add_all(
        [
            TrajetParent(enfant_trajet_id=child.id, parent_trajet_id=parent.id),
            TrajetArret(trajet_id=parent.id, arret_navette_id=arret.id, ordre=1, temps_precedent_minutes=0),
            TrajetHoraire(trajet_id=parent.id, heure_sur_site=time(7, 0)),
            TrajetArret(trajet_id=child.id, arret_navette_id=arret.id, ordre=1, temps_precedent_minutes=0),
            TrajetHoraire(trajet_id=child.id, heure_sur_site=time(7, 0), heure_depart_theorique=time(6, 30)),
        ]
    )
    await db_session.commit()

    r_replace = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=exported_payload,
        headers=headers,
    )
    assert r_replace.status_code == 200, r_replace.text
    assert (await db_session.execute(select(func.count(TrajetParent.id)))).scalar_one() == 0
    assert (await db_session.execute(select(func.count(Trajet.id)))).scalar_one() == 0
    assert (await db_session.execute(select(func.count(TrajetArret.id)))).scalar_one() == 0
    assert (await db_session.execute(select(func.count(TrajetHoraire.id)))).scalar_one() == 0


@pytest.mark.asyncio
async def test_json_export_import_duplicate_postes_and_appliquer_jours_feries(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le roundtrip multi-instances/appliquer_jours_feries et la migration des dumps historiques."""
    env = await _seed_full_json_env(db_session, admin_password="RoundtripSecret!")
    headers = _auth_headers(env["admin"])

    # Ajouter une 2e instance du même poste dans t1 avec appliquer_jours_feries opposé
    ep_existing = (
        await db_session.execute(
            select(EquipePoste).where(
                EquipePoste.equipe_id == env["t1"].id,
                EquipePoste.poste_id == env["p1"].id,
            )
        )
    ).scalar_one()
    ep_existing.appliquer_jours_feries = True
    ep_dup = EquipePoste(
        equipe_id=env["t1"].id,
        poste_id=env["p1"].id,
        ordre=ep_existing.ordre,
        appliquer_jours_feries=False,
    )
    db_session.add(ep_dup)
    await db_session.commit()

    # 1. Export -> replace : conserve les 2 instances et leurs flags appliquer_jours_feries
    export_resp = await api_client.get("/api/v1/export/json", headers=headers)
    assert export_resp.status_code == 200
    payload = export_resp.json()
    exported_matching = [
        ep
        for ep in payload["data"]["equipe_postes"]
        if ep["equipe_id"] == env["t1"].id and ep["poste_id"] == env["p1"].id
    ]
    assert len(exported_matching) == 2
    assert sorted(bool(ep["appliquer_jours_feries"]) for ep in exported_matching) == [
        False,
        True,
    ]

    r_replace = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=payload,
        headers=headers,
    )
    assert r_replace.status_code == 200, r_replace.text

    db_session.expire_all()
    t1_eps = (
        (
            await db_session.execute(
                select(EquipePoste)
                .where(
                    EquipePoste.equipe_id == env["t1"].id,
                    EquipePoste.poste_id == env["p1"].id,
                )
                .order_by(EquipePoste.id.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(t1_eps) == 2
    assert sorted(ep.appliquer_jours_feries for ep in t1_eps) == [False, True]

    # 2. Merge répété -> idempotence stricte
    r_merge = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=payload,
        headers=headers,
    )
    assert r_merge.status_code == 200, r_merge.text
    assert r_merge.json()["total_created"] == 0
    assert r_merge.json()["total_updated"] == 0

    # 3. Dump historique sans appliquer_jours_feries mais avec equipe_poste_jours_feries
    legacy_dump = {
        "format_version": "1.0",
        "exported_at": "2026-06-01T08:00:00Z",
        "exported_by": "LEGACY_ADMIN",
        "config": {"app_env": "test", "seuil_hebdo_heures": 39.0},
        "data": {
            "services": [{"id": 8001, "code": "LEG_S", "nom": "Service Legacy"}],
            "departements": [
                {"id": 8010, "code": "LEG_D", "nom": "Dept Legacy", "service_id": 8001, "ordre": 10}
            ],
            "postes": [{"id": 8020, "nom": "Poste Legacy"}],
            "shift_types": [],
            "jours_feries": [
                {"id": 8040, "nom": "Noël Legacy", "jour": 25, "mois": 12, "type": "date_annuel"}
            ],
            "teams": [
                {"id": 8050, "nom": "Equipe Legacy", "departement_id": 8010, "ordre": 10}
            ],
            "users": [
                {
                    "id": 8060,
                    "matricule": "J_ADM",
                    "nom": "Admin",
                    "prenom": "Json",
                    "role": "admin",
                    "is_active": True,
                }
            ],
            "plans_roulement_journalier": [],
            "plans_roulement": [],
            "equipe_postes": [
                {"id": 8090, "equipe_id": 8050, "poste_id": 8020, "ordre": 10}
            ],
            "equipe_poste_jours_feries": [
                {"id": 8100, "equipe_poste_id": 8090, "jour_ferie_id": 8040}
            ],
            "affectations_agent_poste": [],
            "affectations_plan_poste": [],
            "assignments": [],
        },
    }

    r_leg_merge = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=legacy_dump,
        headers=headers,
    )
    assert r_leg_merge.status_code == 200, r_leg_merge.text
    db_session.expire_all()
    leg_ep_merge = (
        await db_session.execute(
            select(EquipePoste)
            .join(Team, EquipePoste.equipe_id == Team.id)
            .where(Team.nom == "Equipe Legacy")
        )
    ).scalar_one()
    assert leg_ep_merge.appliquer_jours_feries is True

    r_leg_replace = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=legacy_dump,
        headers=headers,
    )
    assert r_leg_replace.status_code == 200, r_leg_replace.text
    db_session.expire_all()
    leg_ep_replace = (
        await db_session.execute(
            select(EquipePoste)
            .join(Team, EquipePoste.equipe_id == Team.id)
            .where(Team.nom == "Equipe Legacy")
        )
    ).scalar_one()
    assert leg_ep_replace.appliquer_jours_feries is True


@pytest.mark.asyncio
async def test_json_export_import_shift_type_categorie(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Vérifie le roundtrip JSON de shift_types.categorie et la rétrocompatibilité des dumps sans categorie."""
    env = await _seed_full_json_env(db_session, admin_password="CatSecret!")
    headers = _auth_headers(env["admin"])

    st_as = ShiftType(
        code="AS_EXP",
        nom="Astreinte Export",
        couleur="#F59E0B",
        utilisable_dans_roulement=True,
        categorie="astreinte",
    )
    db_session.add(st_as)
    await db_session.commit()

    exp = await api_client.get("/api/v1/export/json", headers=headers)
    assert exp.status_code == 200
    payload = exp.json()
    exported_as = next(
        st for st in payload["data"]["shift_types"] if st["code"] == "AS_EXP"
    )
    assert exported_as["categorie"] == "astreinte"
    assert exported_as["est_heure_repos"] is False

    # Replace roundtrip
    r_rep = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=payload,
        headers=headers,
    )
    assert r_rep.status_code == 200, r_rep.text
    db_session.expire_all()
    reloaded = (
        await db_session.execute(select(ShiftType).where(ShiftType.code == "AS_EXP"))
    ).scalar_one()
    assert reloaded.categorie == "astreinte"
    assert reloaded.est_heure_repos is False

    # Dump sans champ `categorie` : infère 'repos' si est_heure_repos=True, sinon 'travail'
    legacy_payload = {
        "format_version": "1.0",
        "exported_at": "2026-06-01T08:00:00Z",
        "exported_by": "LEG",
        "config": {"app_env": "test", "seuil_hebdo_heures": 39.0},
        "data": {
            "services": [],
            "departements": [],
            "postes": [],
            "shift_types": [
                {
                    "id": 7001,
                    "code": "LEG_R",
                    "nom": "Repos Legacy",
                    "couleur": "#10B981",
                    "utilisable_dans_roulement": False,
                    "est_heure_repos": True,
                },
                {
                    "id": 7002,
                    "code": "LEG_T",
                    "nom": "Travail Legacy",
                    "couleur": "#3B82F6",
                    "utilisable_dans_roulement": True,
                    "est_heure_repos": False,
                },
            ],
            "jours_feries": [],
            "teams": [],
            "users": [
                {
                    "id": 7010,
                    "matricule": "J_ADM",
                    "nom": "Admin",
                    "prenom": "Json",
                    "role": "admin",
                    "is_active": True,
                }
            ],
            "plans_roulement_journalier": [],
            "plans_roulement": [],
            "equipe_postes": [],
            "equipe_poste_jours_feries": [],
            "affectations_agent_poste": [],
            "affectations_plan_poste": [],
            "assignments": [],
        },
    }
    r_leg = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=legacy_payload,
        headers=headers,
    )
    assert r_leg.status_code == 200, r_leg.text
    db_session.expire_all()
    leg_r = (
        await db_session.execute(select(ShiftType).where(ShiftType.code == "LEG_R"))
    ).scalar_one()
    leg_t = (
        await db_session.execute(select(ShiftType).where(ShiftType.code == "LEG_T"))
    ).scalar_one()
    assert leg_r.categorie == "repos"
    assert leg_t.categorie == "travail"


async def test_export_import_json_multi_managers_merge_replace_and_legacy(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    from app.models.team import TeamManager

    env = await _seed_full_json_env(db_session)
    headers = _auth_headers(env["admin"])
    t1 = env["t1"]
    t1_id = t1.id
    mgr1 = env["mgr"]
    mgr1_id = mgr1.id
    mgr2 = User(
        matricule="J_MGR2",
        nom="CoManager",
        prenom="Julie",
        role=UserRole.manager,
        service_id=env["s1"].id,
        departement_id=env["d1"].id,
    )
    db_session.add(mgr2)
    await db_session.flush()
    mgr2_id = mgr2.id
    db_session.add_all(
        [
            TeamManager(team_id=t1_id, user_id=mgr1_id),
            TeamManager(team_id=t1_id, user_id=mgr2_id),
        ]
    )
    await db_session.commit()

    # 1. Export contient manager_ids = [mgr1_id, mgr2_id]
    exp_resp = await api_client.get("/api/v1/export/json", headers=headers)
    assert exp_resp.status_code == 200
    dump = exp_resp.json()
    team_entry = next(t for t in dump["data"]["teams"] if t["id"] == t1_id)
    assert team_entry["manager_id"] == mgr1_id
    assert team_entry["manager_ids"] == [mgr1_id, mgr2_id]

    # 2. Suppression de mgr2 dans team_managers puis import merge -> restaure [mgr1, mgr2]
    tm_to_del = (
        await db_session.execute(
            select(TeamManager).where(
                TeamManager.team_id == t1_id, TeamManager.user_id == mgr2_id
            )
        )
    ).scalar_one()
    await db_session.delete(tm_to_del)
    await db_session.commit()

    merge_resp = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=dump,
        headers=headers,
    )
    assert merge_resp.status_code == 200, merge_resp.text
    db_session.expire_all()
    tm_after_merge = (
        await db_session.execute(
            select(TeamManager.user_id)
            .where(TeamManager.team_id == t1_id)
            .order_by(TeamManager.id.asc())
        )
    ).scalars().all()
    assert len(tm_after_merge) == 2
    assert set(tm_after_merge) == {mgr1_id, mgr2_id}

    # 3. Import replace restaure aussi les 2 managers dans team_managers
    replace_resp = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "replace", "dry_run": "false"},
        json=dump,
        headers=headers,
    )
    assert replace_resp.status_code == 200, replace_resp.text
    db_session.expire_all()
    tm_after_replace = (
        await db_session.execute(
            select(TeamManager.user_id)
            .where(TeamManager.team_id == t1_id)
            .order_by(TeamManager.id.asc())
        )
    ).scalars().all()
    assert list(tm_after_replace) == [mgr1_id, mgr2_id]
    t1_reloaded = await db_session.get(Team, t1_id)
    assert t1_reloaded is not None and t1_reloaded.manager_id == mgr1_id

    # 4. Dump legacy (sans manager_ids, uniquement manager_id) reste 100% compatible
    legacy_dump = dict(dump)
    legacy_dump["data"] = dict(dump["data"])
    legacy_teams = []
    for t in dump["data"]["teams"]:
        t_copy = dict(t)
        t_copy.pop("manager_ids", None)
        legacy_teams.append(t_copy)
    legacy_dump["data"]["teams"] = legacy_teams
    leg_resp = await api_client.post(
        "/api/v1/export/json/import",
        params={"mode": "merge", "dry_run": "false"},
        json=legacy_dump,
        headers=headers,
    )
    assert leg_resp.status_code == 200, leg_resp.text
    db_session.expire_all()
    tm_after_legacy = (
        await db_session.execute(
            select(TeamManager.user_id).where(TeamManager.team_id == t1_id)
        )
    ).scalars().all()
    assert list(tm_after_legacy) == [mgr1_id]

