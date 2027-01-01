"""Service d'export et d'import JSON sécurisé (Bloc 5.3)."""
from collections import defaultdict
import logging
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_chambre import AffectationAgentChambre
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment
from app.models.chambre import Chambre
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.equipe_poste_jour_ferie import EquipePosteJourFerie
from app.models.jour_ferie import JourFerie
from app.models.mise_a_blanc import MiseABlanc
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team, TeamManager
from app.models.trajet import Trajet, TrajetArret, TrajetHoraire, TrajetParent
from app.models.transport import Transport
from app.models.transport_config import TransportConfig
from app.models.user import User, UserRole
from app.schemas.json_export import (
    JsonExportAffectationAgentPoste,
    JsonExportAffectationPlanPoste,
    JsonExportAssignment,
    JsonExportConfig,
    JsonExportData,
    JsonExportDepartement,
    JsonExportDump,
    JsonExportEquipePoste,
    JsonExportEquipePosteJourFerie,
    JsonExportJourFerie,
    JsonExportPlanRoulement,
    JsonExportPlanRoulementJournalier,
    JsonExportPoste,
    JsonExportSequenceSemaine,
    JsonExportService,
    JsonExportShiftType,
    JsonExportTeam,
    JsonExportUser,
    JsonImportOut,
    JsonImportTableCount,
)

audit_logger = logging.getLogger("planning_pe.audit")

EXPORT_TABLES: tuple[str, ...] = (
    "services",
    "departements",
    "postes",
    "shift_types",
    "jours_feries",
    "teams",
    "users",
    "plans_roulement_journalier",
    "plans_roulement",
    "equipe_postes",
    "equipe_poste_jours_feries",
    "affectations_agent_poste",
    "affectations_plan_poste",
    "assignments",
)

_TABLE_MODELS: tuple[tuple[str, type[Any]], ...] = (
    ("services", Service),
    ("departements", Departement),
    ("postes", Poste),
    ("shift_types", ShiftType),
    ("jours_feries", JourFerie),
    ("teams", Team),
    ("users", User),
    ("plans_roulement_journalier", PlanRoulementJournalier),
    ("plans_roulement", PlanRoulement),
    ("equipe_postes", EquipePoste),
    ("equipe_poste_jours_feries", EquipePosteJourFerie),
    ("affectations_agent_poste", AffectationAgentPoste),
    ("affectations_plan_poste", AffectationPlanPoste),
    ("assignments", Assignment),
)


class _DryRunRollback(Exception):
    """Signal interne pour annuler proprement un savepoint en mode dry_run."""


def _normalize_sequence_from_db(raw_sequence: Any) -> list[dict[str, Any]]:
    if not raw_sequence:
        return []
    return [
        JsonExportSequenceSemaine.model_validate(item).model_dump()
        for item in raw_sequence
    ]


def _remap_sequence(
    sequence: list[JsonExportSequenceSemaine],
    plan_j_id_map: dict[int, int],
) -> list[dict[str, Any]]:
    return [
        {
            "semaine": sem.semaine,
            "jours": [
                {
                    "jour": jour.jour,
                    "plan_journalier_ids": [
                        plan_j_id_map[pid] for pid in jour.plan_journalier_ids
                    ],
                }
                for jour in sem.jours
            ],
        }
        for sem in sequence
    ]


def _apply_updates(obj: Any, updates: dict[str, Any]) -> bool:
    changed = False
    for field_name, new_value in updates.items():
        if getattr(obj, field_name) != new_value:
            setattr(obj, field_name, new_value)
            changed = True
    return changed


def _empty_table_counts() -> dict[str, JsonImportTableCount]:
    return {table_name: JsonImportTableCount() for table_name in EXPORT_TABLES}


def _resolve_export_team_manager_ids(row: Any) -> list[int]:
    if row.manager_ids:
        return list(dict.fromkeys(row.manager_ids))
    if row.manager_id is not None:
        return [row.manager_id]
    return []


def _collect_unique_ids(
    rows: list[Any],
    table_name: str,
    errors: list[str],
) -> set[int]:
    ids: set[int] = set()
    for row in rows:
        if row.id in ids:
            errors.append(f"{table_name}: identifiant en double ({row.id})")
        else:
            ids.add(row.id)
    return ids


def _validate_import_references(payload: JsonExportDump) -> None:
    """Valide l'intégrité référentielle interne du dump avant toute écriture."""
    data = payload.data
    errors: list[str] = []

    service_ids = _collect_unique_ids(data.services, "services", errors)
    departement_ids = _collect_unique_ids(data.departements, "departements", errors)
    poste_ids = _collect_unique_ids(data.postes, "postes", errors)
    shift_type_ids = _collect_unique_ids(data.shift_types, "shift_types", errors)
    jour_ferie_ids = _collect_unique_ids(data.jours_feries, "jours_feries", errors)
    team_ids = _collect_unique_ids(data.teams, "teams", errors)
    user_ids = _collect_unique_ids(data.users, "users", errors)
    plan_j_ids = _collect_unique_ids(
        data.plans_roulement_journalier, "plans_roulement_journalier", errors
    )
    plan_r_ids = _collect_unique_ids(data.plans_roulement, "plans_roulement", errors)
    equipe_poste_ids = _collect_unique_ids(data.equipe_postes, "equipe_postes", errors)
    _collect_unique_ids(
        data.equipe_poste_jours_feries, "equipe_poste_jours_feries", errors
    )
    _collect_unique_ids(
        data.affectations_agent_poste, "affectations_agent_poste", errors
    )
    _collect_unique_ids(
        data.affectations_plan_poste, "affectations_plan_poste", errors
    )
    _collect_unique_ids(data.assignments, "assignments", errors)

    for row in data.departements:
        if row.service_id not in service_ids:
            errors.append(
                f"departements[{row.id}]: service_id={row.service_id} introuvable dans services"
            )

    for row in data.jours_feries:
        if row.service_id is not None and row.service_id not in service_ids:
            errors.append(
                f"jours_feries[{row.id}]: service_id={row.service_id} introuvable dans services"
            )

    for row in data.teams:
        if row.departement_id not in departement_ids:
            errors.append(
                f"teams[{row.id}]: departement_id={row.departement_id} introuvable dans departements"
            )
        if row.manager_id is not None and row.manager_id not in user_ids:
            errors.append(
                f"teams[{row.id}]: manager_id={row.manager_id} introuvable dans users"
            )
        for mid in row.manager_ids:
            if mid not in user_ids:
                errors.append(
                    f"teams[{row.id}]: manager_ids contient user_id={mid} introuvable dans users"
                )

    for row in data.users:
        if row.service_id is not None and row.service_id not in service_ids:
            errors.append(
                f"users[{row.id}]: service_id={row.service_id} introuvable dans services"
            )
        if row.departement_id is not None and row.departement_id not in departement_ids:
            errors.append(
                f"users[{row.id}]: departement_id={row.departement_id} introuvable dans departements"
            )
        if row.equipe_id is not None and row.equipe_id not in team_ids:
            errors.append(
                f"users[{row.id}]: equipe_id={row.equipe_id} introuvable dans teams"
            )

    for row in data.plans_roulement_journalier:
        if row.type_horaire_id not in shift_type_ids:
            errors.append(
                f"plans_roulement_journalier[{row.id}]: type_horaire_id={row.type_horaire_id} introuvable dans shift_types"
            )
        if row.service_id not in service_ids:
            errors.append(
                f"plans_roulement_journalier[{row.id}]: service_id={row.service_id} introuvable dans services"
            )

    for row in data.plans_roulement:
        if row.service_id not in service_ids:
            errors.append(
                f"plans_roulement[{row.id}]: service_id={row.service_id} introuvable dans services"
            )
        for sem in row.sequence:
            for jour in sem.jours:
                for pid in jour.plan_journalier_ids:
                    if pid not in plan_j_ids:
                        errors.append(
                            f"plans_roulement[{row.id}]: sequence semaine={sem.semaine} jour={jour.jour} référence plan_journalier_id={pid} introuvable dans plans_roulement_journalier"
                        )

    for row in data.equipe_postes:
        if row.equipe_id not in team_ids:
            errors.append(
                f"equipe_postes[{row.id}]: equipe_id={row.equipe_id} introuvable dans teams"
            )
        if row.poste_id not in poste_ids:
            errors.append(
                f"equipe_postes[{row.id}]: poste_id={row.poste_id} introuvable dans postes"
            )

    for row in data.equipe_poste_jours_feries:
        if row.equipe_poste_id not in equipe_poste_ids:
            errors.append(
                f"equipe_poste_jours_feries[{row.id}]: equipe_poste_id={row.equipe_poste_id} introuvable dans equipe_postes"
            )
        if row.jour_ferie_id not in jour_ferie_ids:
            errors.append(
                f"equipe_poste_jours_feries[{row.id}]: jour_ferie_id={row.jour_ferie_id} introuvable dans jours_feries"
            )

    for row in data.affectations_agent_poste:
        if row.user_id not in user_ids:
            errors.append(
                f"affectations_agent_poste[{row.id}]: user_id={row.user_id} introuvable dans users"
            )
        if row.equipe_poste_id is not None and row.equipe_poste_id not in equipe_poste_ids:
            errors.append(
                f"affectations_agent_poste[{row.id}]: equipe_poste_id={row.equipe_poste_id} introuvable dans equipe_postes"
            )
        if row.poste_id not in poste_ids:
            errors.append(
                f"affectations_agent_poste[{row.id}]: poste_id={row.poste_id} introuvable dans postes"
            )
        if row.equipe_id not in team_ids:
            errors.append(
                f"affectations_agent_poste[{row.id}]: equipe_id={row.equipe_id} introuvable dans teams"
            )

    for row in data.affectations_plan_poste:
        if row.plan_roulement_id not in plan_r_ids:
            errors.append(
                f"affectations_plan_poste[{row.id}]: plan_roulement_id={row.plan_roulement_id} introuvable dans plans_roulement"
            )
        if row.equipe_poste_id is not None and row.equipe_poste_id not in equipe_poste_ids:
            errors.append(
                f"affectations_plan_poste[{row.id}]: equipe_poste_id={row.equipe_poste_id} introuvable dans equipe_postes"
            )
        if row.poste_id not in poste_ids:
            errors.append(
                f"affectations_plan_poste[{row.id}]: poste_id={row.poste_id} introuvable dans postes"
            )
        if row.equipe_id not in team_ids:
            errors.append(
                f"affectations_plan_poste[{row.id}]: equipe_id={row.equipe_id} introuvable dans teams"
            )

    for row in data.assignments:
        if row.user_id not in user_ids:
            errors.append(
                f"assignments[{row.id}]: user_id={row.user_id} introuvable dans users"
            )
        if row.equipe_id is not None and row.equipe_id not in team_ids:
            errors.append(
                f"assignments[{row.id}]: equipe_id={row.equipe_id} introuvable dans teams"
            )
        if row.equipe_poste_id is not None and row.equipe_poste_id not in equipe_poste_ids:
            errors.append(
                f"assignments[{row.id}]: equipe_poste_id={row.equipe_poste_id} introuvable dans equipe_postes"
            )
        if row.poste_id is not None and row.poste_id not in poste_ids:
            errors.append(
                f"assignments[{row.id}]: poste_id={row.poste_id} introuvable dans postes"
            )
        if row.type_horaire_id not in shift_type_ids:
            errors.append(
                f"assignments[{row.id}]: type_horaire_id={row.type_horaire_id} introuvable dans shift_types"
            )
        if row.plan_journalier_id is not None and row.plan_journalier_id not in plan_j_ids:
            errors.append(
                f"assignments[{row.id}]: plan_journalier_id={row.plan_journalier_id} introuvable dans plans_roulement_journalier"
            )
        if row.override_by is not None and row.override_by not in user_ids:
            errors.append(
                f"assignments[{row.id}]: override_by={row.override_by} introuvable dans users"
            )
        if row.created_by is not None and row.created_by not in user_ids:
            errors.append(
                f"assignments[{row.id}]: created_by={row.created_by} introuvable dans users"
            )
        if row.updated_by is not None and row.updated_by not in user_ids:
            errors.append(
                f"assignments[{row.id}]: updated_by={row.updated_by} introuvable dans users"
            )

    if errors:
        raise AppError(
            422,
            "Références internes invalides dans le fichier d'import",
            "INVALID_IMPORT_REFERENCES",
            context={"errors": errors[:50], "total_errors": len(errors)},
        )


def _translate_integrity_error(exc: IntegrityError) -> AppError:
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
    detail = str(orig) if orig is not None else str(exc)

    if pgcode in {"23505", "23P01"}:
        return AppError(
            409,
            "Conflit d'unicité ou de chevauchement lors de l'import JSON",
            "IMPORT_CONFLICT",
            context={"pgcode": pgcode, "detail": detail[:500]},
        )
    return AppError(
        422,
        "Violation de contrainte d'intégrité lors de l'import JSON",
        "IMPORT_INTEGRITY_ERROR",
        context={"pgcode": pgcode, "detail": detail[:500]},
    )


async def build_json_dump(db: AsyncSession, current_user: User) -> JsonExportDump:
    """Extrait l'intégralité des 14 tables dans l'ordre topologique sans aucun secret."""
    services = (
        await db.execute(select(Service).order_by(Service.id.asc()))
    ).scalars().all()
    departements = (
        await db.execute(select(Departement).order_by(Departement.id.asc()))
    ).scalars().all()
    postes = (
        await db.execute(select(Poste).order_by(Poste.id.asc()))
    ).scalars().all()
    shift_types = (
        await db.execute(select(ShiftType).order_by(ShiftType.id.asc()))
    ).scalars().all()
    jours_feries = (
        await db.execute(select(JourFerie).order_by(JourFerie.id.asc()))
    ).scalars().all()
    teams = (
        await db.execute(select(Team).order_by(Team.id.asc()))
    ).scalars().all()
    team_manager_rows = (
        await db.execute(
            select(TeamManager).order_by(
                TeamManager.team_id.asc(), TeamManager.id.asc()
            )
        )
    ).scalars().all()
    manager_ids_by_team: dict[int, list[int]] = defaultdict(list)
    for tm in team_manager_rows:
        if tm.user_id not in manager_ids_by_team[tm.team_id]:
            manager_ids_by_team[tm.team_id].append(tm.user_id)
    for t in teams:
        if t.manager_id is not None and t.manager_id not in manager_ids_by_team[t.id]:
            manager_ids_by_team[t.id].insert(0, t.manager_id)
    users = (
        await db.execute(select(User).order_by(User.id.asc()))
    ).scalars().all()
    plans_j = (
        await db.execute(
            select(PlanRoulementJournalier).order_by(PlanRoulementJournalier.id.asc())
        )
    ).scalars().all()
    plans_r = (
        await db.execute(select(PlanRoulement).order_by(PlanRoulement.id.asc()))
    ).scalars().all()
    equipe_postes = (
        await db.execute(select(EquipePoste).order_by(EquipePoste.id.asc()))
    ).scalars().all()
    equipe_poste_jfs = (
        await db.execute(
            select(EquipePosteJourFerie).order_by(
                EquipePosteJourFerie.equipe_poste_id.asc(),
                EquipePosteJourFerie.jour_ferie_id.asc(),
                EquipePosteJourFerie.id.asc(),
            )
        )
    ).scalars().all()
    aff_agents = (
        await db.execute(
            select(AffectationAgentPoste).order_by(AffectationAgentPoste.id.asc())
        )
    ).scalars().all()
    aff_plans = (
        await db.execute(
            select(AffectationPlanPoste).order_by(AffectationPlanPoste.id.asc())
        )
    ).scalars().all()
    assignments = (
        await db.execute(select(Assignment).order_by(Assignment.id.asc()))
    ).scalars().all()

    data = JsonExportData(
        services=[
            JsonExportService(
                id=s.id,
                code=s.code,
                nom=s.nom,
                fuseau_horaire=s.fuseau_horaire,
                adresse=s.adresse,
            )
            for s in services
        ],
        departements=[
            JsonExportDepartement(
                id=d.id,
                code=d.code,
                nom=d.nom,
                service_id=d.service_id,
                ordre=d.ordre,
                date_cloture=d.date_cloture,
            )
            for d in departements
        ],
        postes=[
            JsonExportPoste(id=p.id, nom=p.nom, description=p.description)
            for p in postes
        ],
        shift_types=[
            JsonExportShiftType(
                id=st.id,
                code=st.code,
                nom=st.nom,
                couleur=st.couleur,
                utilisable_dans_roulement=st.utilisable_dans_roulement,
                categorie=st.categorie,
                est_heure_repos=st.est_heure_repos,
            )
            for st in shift_types
        ],
        jours_feries=[
            JsonExportJourFerie(
                id=jf.id,
                nom=jf.nom,
                jour=jf.jour,
                mois=jf.mois,
                date=jf.date,
                type=jf.type,
                service_id=jf.service_id,
            )
            for jf in jours_feries
        ],
        teams=[
            JsonExportTeam(
                id=t.id,
                nom=t.nom,
                description=t.description,
                departement_id=t.departement_id,
                couleur=t.couleur,
                ordre=t.ordre,
                manager_id=(
                    manager_ids_by_team[t.id][0]
                    if manager_ids_by_team.get(t.id)
                    else None
                ),
                manager_ids=list(manager_ids_by_team.get(t.id, [])),
                effectif_cible=t.effectif_cible,
            )
            for t in teams
        ],
        users=[
            JsonExportUser(
                id=u.id,
                matricule=u.matricule,
                nom=u.nom,
                prenom=u.prenom,
                email=u.email,
                role=u.role,
                statut=u.statut,
                type_agent=u.type_agent,
                date_depart=u.date_depart,
                photo_url=u.photo_url,
                telephone=u.telephone,
                service_id=u.service_id,
                departement_id=u.departement_id,
                equipe_id=u.equipe_id,
                is_local_account=u.is_local_account,
                is_active=u.is_active,
                is_vacant_placeholder=u.is_vacant_placeholder,
            )
            for u in users
        ],
        plans_roulement_journalier=[
            JsonExportPlanRoulementJournalier(
                id=pj.id,
                nom=pj.nom,
                description=pj.description,
                type_horaire_id=pj.type_horaire_id,
                heure_debut=pj.heure_debut,
                heure_fin=pj.heure_fin,
                pause_debut=pj.pause_debut,
                pause_fin=pj.pause_fin,
                service_id=pj.service_id,
            )
            for pj in plans_j
        ],
        plans_roulement=[
            JsonExportPlanRoulement(
                id=pr.id,
                nom=pr.nom,
                description=pr.description,
                duree_semaines=pr.duree_semaines,
                est_quart=pr.est_quart,
                sequence=[
                    JsonExportSequenceSemaine.model_validate(item)
                    for item in (pr.sequence or [])
                ],
                service_id=pr.service_id,
            )
            for pr in plans_r
        ],
        equipe_postes=[
            JsonExportEquipePoste(
                id=ep.id,
                equipe_id=ep.equipe_id,
                poste_id=ep.poste_id,
                ordre=ep.ordre,
                appliquer_jours_feries=ep.appliquer_jours_feries,
            )
            for ep in equipe_postes
        ],
        equipe_poste_jours_feries=[
            JsonExportEquipePosteJourFerie(
                id=epjf.id,
                equipe_poste_id=epjf.equipe_poste_id,
                jour_ferie_id=epjf.jour_ferie_id,
            )
            for epjf in equipe_poste_jfs
        ],
        affectations_agent_poste=[
            JsonExportAffectationAgentPoste(
                id=aff.id,
                user_id=aff.user_id,
                equipe_poste_id=aff.equipe_poste_id,
                poste_id=aff.poste_id,
                equipe_id=aff.equipe_id,
                date_debut=aff.date_debut,
                date_fin=aff.date_fin,
                allow_multi_poste=aff.allow_multi_poste,
            )
            for aff in aff_agents
        ],
        affectations_plan_poste=[
            JsonExportAffectationPlanPoste(
                id=aff.id,
                plan_roulement_id=aff.plan_roulement_id,
                equipe_poste_id=aff.equipe_poste_id,
                poste_id=aff.poste_id,
                equipe_id=aff.equipe_id,
                date_debut=aff.date_debut,
                date_fin=aff.date_fin,
            )
            for aff in aff_plans
        ],
        assignments=[
            JsonExportAssignment(
                id=a.id,
                user_id=a.user_id,
                equipe_id=a.equipe_id,
                equipe_poste_id=a.equipe_poste_id,
                poste_id=a.poste_id,
                date=a.date,
                demi_journee=a.demi_journee,
                type_horaire_id=a.type_horaire_id,
                plan_journalier_id=a.plan_journalier_id,
                custom_group_id=a.custom_group_id,
                heure_debut=a.heure_debut,
                heure_fin=a.heure_fin,
                statut=a.statut,
                is_manual=a.is_manual,
                description=a.description,
                override_reason=a.override_reason,
                override_by=a.override_by,
                created_by=a.created_by,
                updated_by=a.updated_by,
            )
            for a in assignments
        ],
    )

    dump = JsonExportDump(
        format_version="1.0",
        exported_at=datetime.now(timezone.utc),
        exported_by=current_user.matricule,
        config=JsonExportConfig(
            app_env=settings.APP_ENV,
            seuil_hebdo_heures=settings.SEUIL_HEBDO_HS_HEURES,
        ),
        data=data,
    )

    counts = {name: len(getattr(data, name)) for name in EXPORT_TABLES}
    audit_logger.info(
        "EXPORT_JSON user_id=%s matricule=%s total_rows=%s counts=%s",
        current_user.id,
        current_user.matricule,
        sum(counts.values()),
        counts,
    )
    return dump


async def _run_merge_import(
    db: AsyncSession,
    data: JsonExportData,
    tables: dict[str, JsonImportTableCount],
) -> None:
    # 1. services (clé naturelle : code)
    existing_services = {
        s.code: s for s in (await db.execute(select(Service))).scalars().all()
    }
    service_id_map: dict[int, int] = {}
    for row in data.services:
        obj = existing_services.get(row.code)
        if obj is None:
            obj = Service(
                code=row.code,
                nom=row.nom,
                fuseau_horaire=row.fuseau_horaire,
                adresse=row.adresse,
            )
            db.add(obj)
            await db.flush()
            existing_services[row.code] = obj
            tables["services"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "nom": row.nom,
                    "fuseau_horaire": row.fuseau_horaire,
                    "adresse": row.adresse,
                },
            )
            if changed:
                tables["services"].updated += 1
            else:
                tables["services"].skipped += 1
        service_id_map[row.id] = obj.id
    await db.flush()

    # 2. departements (clé naturelle : (service_id, code))
    existing_depts = {
        (d.service_id, d.code): d
        for d in (await db.execute(select(Departement))).scalars().all()
    }
    departement_id_map: dict[int, int] = {}
    for row in data.departements:
        target_svc_id = service_id_map[row.service_id]
        key = (target_svc_id, row.code)
        obj = existing_depts.get(key)
        if obj is None:
            obj = Departement(
                code=row.code,
                nom=row.nom,
                service_id=target_svc_id,
                ordre=row.ordre,
                date_cloture=row.date_cloture,
            )
            db.add(obj)
            await db.flush()
            existing_depts[key] = obj
            tables["departements"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "nom": row.nom,
                    "ordre": row.ordre,
                    "date_cloture": row.date_cloture,
                },
            )
            if changed:
                tables["departements"].updated += 1
            else:
                tables["departements"].skipped += 1
        departement_id_map[row.id] = obj.id
    await db.flush()

    # 3. postes (clé naturelle : nom)
    existing_postes = {
        p.nom: p for p in (await db.execute(select(Poste))).scalars().all()
    }
    poste_id_map: dict[int, int] = {}
    for row in data.postes:
        obj = existing_postes.get(row.nom)
        if obj is None:
            obj = Poste(nom=row.nom, description=row.description)
            db.add(obj)
            await db.flush()
            existing_postes[row.nom] = obj
            tables["postes"].created += 1
        else:
            if _apply_updates(obj, {"description": row.description}):
                tables["postes"].updated += 1
            else:
                tables["postes"].skipped += 1
        poste_id_map[row.id] = obj.id
    await db.flush()

    # 4. shift_types (clé naturelle : code)
    existing_shift_types = {
        st.code: st for st in (await db.execute(select(ShiftType))).scalars().all()
    }
    shift_type_id_map: dict[int, int] = {}
    for row in data.shift_types:
        target_cat = (
            row.categorie
            if row.categorie is not None
            else ("repos" if row.est_heure_repos else "travail")
        )
        target_repos = target_cat == "repos"
        obj = existing_shift_types.get(row.code)
        if obj is None:
            obj = ShiftType(
                code=row.code,
                nom=row.nom,
                couleur=row.couleur,
                utilisable_dans_roulement=row.utilisable_dans_roulement,
                categorie=target_cat,
                est_heure_repos=target_repos,
            )
            db.add(obj)
            await db.flush()
            existing_shift_types[row.code] = obj
            tables["shift_types"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "nom": row.nom,
                    "couleur": row.couleur,
                    "utilisable_dans_roulement": row.utilisable_dans_roulement,
                    "categorie": target_cat,
                    "est_heure_repos": target_repos,
                },
            )
            if changed:
                tables["shift_types"].updated += 1
            else:
                tables["shift_types"].skipped += 1
        shift_type_id_map[row.id] = obj.id
    await db.flush()

    # 5. jours_feries (clé naturelle : (service_id, type, mois, jour, date))
    jf_queues: dict[tuple[Any, ...], list[JourFerie]] = defaultdict(list)
    for jf in (
        await db.execute(select(JourFerie).order_by(JourFerie.id.asc()))
    ).scalars().all():
        jf_queues[(jf.service_id, jf.type, jf.mois, jf.jour, jf.date)].append(jf)

    jour_ferie_id_map: dict[int, int] = {}
    for row in data.jours_feries:
        target_svc_id = (
            service_id_map[row.service_id] if row.service_id is not None else None
        )
        key = (target_svc_id, row.type, row.mois, row.jour, row.date)
        queue = jf_queues.get(key, [])
        obj: JourFerie | None = None
        if queue:
            exact_idx = next(
                (idx for idx, item in enumerate(queue) if item.nom == row.nom), 0
            )
            obj = queue.pop(exact_idx)
        if obj is None:
            obj = JourFerie(
                nom=row.nom,
                jour=row.jour,
                mois=row.mois,
                date=row.date,
                type=row.type,
                service_id=target_svc_id,
            )
            db.add(obj)
            await db.flush()
            tables["jours_feries"].created += 1
        else:
            if _apply_updates(obj, {"nom": row.nom}):
                tables["jours_feries"].updated += 1
            else:
                tables["jours_feries"].skipped += 1
        jour_ferie_id_map[row.id] = obj.id
    await db.flush()

    # 6. teams — Passe 1 (manager_id différé après users)
    existing_teams = {
        (t.departement_id, t.nom): t
        for t in (await db.execute(select(Team))).scalars().all()
    }
    team_id_map: dict[int, int] = {}
    team_pass1_state: dict[int, tuple[Team, str]] = {}
    for row in data.teams:
        target_dept_id = departement_id_map[row.departement_id]
        key = (target_dept_id, row.nom)
        obj = existing_teams.get(key)
        if obj is None:
            obj = Team(
                nom=row.nom,
                description=row.description,
                departement_id=target_dept_id,
                couleur=row.couleur,
                ordre=row.ordre,
                manager_id=None,
                effectif_cible=row.effectif_cible,
            )
            db.add(obj)
            await db.flush()
            existing_teams[key] = obj
            tables["teams"].created += 1
            team_pass1_state[row.id] = (obj, "created")
        else:
            changed = _apply_updates(
                obj,
                {
                    "description": row.description,
                    "couleur": row.couleur,
                    "ordre": row.ordre,
                    "effectif_cible": row.effectif_cible,
                },
            )
            if changed:
                tables["teams"].updated += 1
                team_pass1_state[row.id] = (obj, "updated")
            else:
                tables["teams"].skipped += 1
                team_pass1_state[row.id] = (obj, "skipped")
        team_id_map[row.id] = obj.id
    await db.flush()

    # 7. users (clé naturelle : matricule ; préserve password_hash existant)
    existing_users = {
        u.matricule: u for u in (await db.execute(select(User))).scalars().all()
    }
    user_id_map: dict[int, int] = {}
    user_is_vacant_by_db_id: dict[int, bool] = {
        u.id: u.is_vacant_placeholder for u in existing_users.values()
    }
    for row in data.users:
        target_svc_id = (
            service_id_map[row.service_id] if row.service_id is not None else None
        )
        target_dept_id = (
            departement_id_map[row.departement_id]
            if row.departement_id is not None
            else None
        )
        target_eq_id = (
            team_id_map[row.equipe_id] if row.equipe_id is not None else None
        )
        obj = existing_users.get(row.matricule)
        if obj is None:
            obj = User(
                matricule=row.matricule,
                nom=row.nom,
                prenom=row.prenom,
                email=row.email,
                role=row.role,
                statut=row.statut,
                type_agent=row.type_agent,
                date_depart=row.date_depart,
                photo_url=row.photo_url,
                telephone=row.telephone,
                service_id=target_svc_id,
                departement_id=target_dept_id,
                equipe_id=target_eq_id,
                password_hash=None,
                is_local_account=row.is_local_account,
                is_active=row.is_active,
                is_vacant_placeholder=row.is_vacant_placeholder,
            )
            db.add(obj)
            await db.flush()
            existing_users[row.matricule] = obj
            tables["users"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "nom": row.nom,
                    "prenom": row.prenom,
                    "email": row.email,
                    "role": row.role,
                    "statut": row.statut,
                    "type_agent": row.type_agent,
                    "date_depart": row.date_depart,
                    "photo_url": row.photo_url,
                    "telephone": row.telephone,
                    "service_id": target_svc_id,
                    "departement_id": target_dept_id,
                    "equipe_id": target_eq_id,
                    "is_local_account": row.is_local_account,
                    "is_active": row.is_active,
                    "is_vacant_placeholder": row.is_vacant_placeholder,
                },
            )
            if changed:
                tables["users"].updated += 1
            else:
                tables["users"].skipped += 1
        user_id_map[row.id] = obj.id
        user_is_vacant_by_db_id[obj.id] = obj.is_vacant_placeholder
    await db.flush()

    # Passe 2 pour teams.manager_id et team_managers
    existing_tm_by_team: dict[int, list[int]] = defaultdict(list)
    for tm in (
        await db.execute(
            select(TeamManager).order_by(
                TeamManager.team_id.asc(), TeamManager.id.asc()
            )
        )
    ).scalars().all():
        existing_tm_by_team[tm.team_id].append(tm.user_id)

    for row in data.teams:
        obj, pass1_status = team_pass1_state[row.id]
        target_mgr_ids = [
            user_id_map[mid] for mid in _resolve_export_team_manager_ids(row)
        ]
        target_mgr_id = target_mgr_ids[0] if target_mgr_ids else None
        current_mgr_ids = existing_tm_by_team.get(obj.id, [])
        if obj.manager_id != target_mgr_id or current_mgr_ids != target_mgr_ids:
            obj.manager_id = target_mgr_id
            await db.execute(
                delete(TeamManager).where(TeamManager.team_id == obj.id)
            )
            if target_mgr_ids:
                await db.execute(
                    insert(TeamManager),
                    [{"team_id": obj.id, "user_id": uid} for uid in target_mgr_ids],
                )
            existing_tm_by_team[obj.id] = list(target_mgr_ids)
            if pass1_status == "skipped":
                tables["teams"].skipped -= 1
                tables["teams"].updated += 1
    await db.flush()

    # 8. plans_roulement_journalier (clé naturelle : (service_id, nom))
    existing_plans_j = {
        (pj.service_id, pj.nom): pj
        for pj in (await db.execute(select(PlanRoulementJournalier))).scalars().all()
    }
    plan_j_id_map: dict[int, int] = {}
    for row in data.plans_roulement_journalier:
        target_svc_id = service_id_map[row.service_id]
        target_st_id = shift_type_id_map[row.type_horaire_id]
        key = (target_svc_id, row.nom)
        obj = existing_plans_j.get(key)
        if obj is None:
            obj = PlanRoulementJournalier(
                nom=row.nom,
                description=row.description,
                type_horaire_id=target_st_id,
                heure_debut=row.heure_debut,
                heure_fin=row.heure_fin,
                pause_debut=row.pause_debut,
                pause_fin=row.pause_fin,
                service_id=target_svc_id,
            )
            db.add(obj)
            await db.flush()
            existing_plans_j[key] = obj
            tables["plans_roulement_journalier"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "description": row.description,
                    "type_horaire_id": target_st_id,
                    "heure_debut": row.heure_debut,
                    "heure_fin": row.heure_fin,
                    "pause_debut": row.pause_debut,
                    "pause_fin": row.pause_fin,
                },
            )
            if changed:
                tables["plans_roulement_journalier"].updated += 1
            else:
                tables["plans_roulement_journalier"].skipped += 1
        plan_j_id_map[row.id] = obj.id
    await db.flush()

    # 9. plans_roulement (clé naturelle : (service_id, nom) + remapping JSON sequence)
    existing_plans_r = {
        (pr.service_id, pr.nom): pr
        for pr in (await db.execute(select(PlanRoulement))).scalars().all()
    }
    plan_r_id_map: dict[int, int] = {}
    for row in data.plans_roulement:
        target_svc_id = service_id_map[row.service_id]
        remapped_seq = _remap_sequence(row.sequence, plan_j_id_map)
        key = (target_svc_id, row.nom)
        obj = existing_plans_r.get(key)
        if obj is None:
            obj = PlanRoulement(
                nom=row.nom,
                description=row.description,
                duree_semaines=row.duree_semaines,
                est_quart=row.est_quart,
                sequence=remapped_seq,
                service_id=target_svc_id,
            )
            db.add(obj)
            await db.flush()
            existing_plans_r[key] = obj
            tables["plans_roulement"].created += 1
        else:
            changed = False
            if obj.description != row.description:
                obj.description = row.description
                changed = True
            if obj.duree_semaines != row.duree_semaines:
                obj.duree_semaines = row.duree_semaines
                changed = True
            if obj.est_quart != row.est_quart:
                obj.est_quart = row.est_quart
                changed = True
            if _normalize_sequence_from_db(obj.sequence) != remapped_seq:
                obj.sequence = remapped_seq
                changed = True
            if changed:
                tables["plans_roulement"].updated += 1
            else:
                tables["plans_roulement"].skipped += 1
        plan_r_id_map[row.id] = obj.id
    await db.flush()

    # 10. equipe_postes (multi-instances possibles : appariement séquentiel par (equipe_id, poste_id, ordre))
    legacy_jf_ep_ids = {row.equipe_poste_id for row in data.equipe_poste_jours_feries}
    existing_ep_pools: dict[tuple[int, int, int], list[EquipePoste]] = defaultdict(list)
    existing_ep_by_pair: dict[tuple[int, int], int] = {}
    for ep in (
        await db.execute(select(EquipePoste).order_by(EquipePoste.id.asc()))
    ).scalars().all():
        existing_ep_pools[(ep.equipe_id, ep.poste_id, ep.ordre)].append(ep)
        existing_ep_by_pair.setdefault((ep.equipe_id, ep.poste_id), ep.id)

    equipe_poste_id_map: dict[int, int] = {}
    ep_id_by_pair_map: dict[tuple[int, int], int] = {}
    for row in data.equipe_postes:
        target_eq_id = team_id_map[row.equipe_id]
        target_poste_id = poste_id_map[row.poste_id]
        target_jf_flag = bool(
            row.appliquer_jours_feries or (row.id in legacy_jf_ep_ids)
        )
        pool = existing_ep_pools.get((target_eq_id, target_poste_id, row.ordre), [])
        obj = pool.pop(0) if pool else None
        if obj is None:
            obj = EquipePoste(
                equipe_id=target_eq_id,
                poste_id=target_poste_id,
                ordre=row.ordre,
                appliquer_jours_feries=target_jf_flag,
            )
            db.add(obj)
            await db.flush()
            tables["equipe_postes"].created += 1
        else:
            if target_jf_flag and not obj.appliquer_jours_feries:
                obj.appliquer_jours_feries = True
                tables["equipe_postes"].updated += 1
            else:
                tables["equipe_postes"].skipped += 1
        equipe_poste_id_map[row.id] = obj.id
        ep_id_by_pair_map.setdefault((target_eq_id, target_poste_id), obj.id)
    await db.flush()

    # 11. equipe_poste_jours_feries (compatibilité historique — migré vers appliquer_jours_feries)
    existing_epjf = {
        (link.equipe_poste_id, link.jour_ferie_id): link
        for link in (await db.execute(select(EquipePosteJourFerie))).scalars().all()
    }
    for row in data.equipe_poste_jours_feries:
        target_ep_id = equipe_poste_id_map[row.equipe_poste_id]
        target_jf_id = jour_ferie_id_map[row.jour_ferie_id]
        key = (target_ep_id, target_jf_id)
        if key in existing_epjf:
            tables["equipe_poste_jours_feries"].skipped += 1
        else:
            link = EquipePosteJourFerie(
                equipe_poste_id=target_ep_id,
                jour_ferie_id=target_jf_id,
            )
            db.add(link)
            await db.flush()
            existing_epjf[key] = link
            tables["equipe_poste_jours_feries"].created += 1

    # 12. affectations_agent_poste (clé naturelle : (user_id, equipe_poste_id, date_debut))
    existing_aff_agent = {
        (a.user_id, a.equipe_poste_id, a.date_debut): a
        for a in (await db.execute(select(AffectationAgentPoste))).scalars().all()
    }
    pending_aff_agent_inserts: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for row in data.affectations_agent_poste:
        target_uid = user_id_map[row.user_id]
        target_eq_id = team_id_map[row.equipe_id]
        target_poste_id = poste_id_map[row.poste_id]
        if row.equipe_poste_id is not None:
            target_ep_id = equipe_poste_id_map[row.equipe_poste_id]
        else:
            fallback_ep_id = ep_id_by_pair_map.get(
                (target_eq_id, target_poste_id)
            ) or existing_ep_by_pair.get((target_eq_id, target_poste_id))
            if fallback_ep_id is None:
                new_ep = EquipePoste(
                    equipe_id=target_eq_id,
                    poste_id=target_poste_id,
                    ordre=10,
                    appliquer_jours_feries=False,
                )
                db.add(new_ep)
                await db.flush()
                fallback_ep_id = new_ep.id
                ep_id_by_pair_map[(target_eq_id, target_poste_id)] = fallback_ep_id
                existing_ep_by_pair[(target_eq_id, target_poste_id)] = fallback_ep_id
            target_ep_id = fallback_ep_id
        target_allow_multi = bool(
            row.allow_multi_poste or user_is_vacant_by_db_id.get(target_uid, False)
        )
        key = (target_uid, target_ep_id, row.date_debut)
        obj = existing_aff_agent.get(key)
        if obj is None:
            pending_aff_agent_inserts.append(
                (
                    key,
                    {
                        "user_id": target_uid,
                        "equipe_poste_id": target_ep_id,
                        "poste_id": target_poste_id,
                        "equipe_id": target_eq_id,
                        "date_debut": row.date_debut,
                        "date_fin": row.date_fin,
                        "allow_multi_poste": target_allow_multi,
                    },
                )
            )
        else:
            changed = _apply_updates(
                obj,
                {
                    "date_fin": row.date_fin,
                    "allow_multi_poste": target_allow_multi,
                },
            )
            if changed:
                tables["affectations_agent_poste"].updated += 1
            else:
                tables["affectations_agent_poste"].skipped += 1
    await db.flush()

    for key, values in pending_aff_agent_inserts:
        obj = AffectationAgentPoste(**values)
        db.add(obj)
        await db.flush()
        existing_aff_agent[key] = obj
        tables["affectations_agent_poste"].created += 1

    # 13. affectations_plan_poste (clé naturelle : (plan_roulement_id, equipe_poste_id, date_debut))
    existing_aff_plan = {
        (a.plan_roulement_id, a.equipe_poste_id, a.date_debut): a
        for a in (await db.execute(select(AffectationPlanPoste))).scalars().all()
    }
    pending_aff_plan_inserts: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for row in data.affectations_plan_poste:
        target_pr_id = plan_r_id_map[row.plan_roulement_id]
        target_eq_id = team_id_map[row.equipe_id]
        target_poste_id = poste_id_map[row.poste_id]
        if row.equipe_poste_id is not None:
            target_ep_id = equipe_poste_id_map[row.equipe_poste_id]
        else:
            fallback_ep_id = ep_id_by_pair_map.get(
                (target_eq_id, target_poste_id)
            ) or existing_ep_by_pair.get((target_eq_id, target_poste_id))
            if fallback_ep_id is None:
                new_ep = EquipePoste(
                    equipe_id=target_eq_id,
                    poste_id=target_poste_id,
                    ordre=10,
                    appliquer_jours_feries=False,
                )
                db.add(new_ep)
                await db.flush()
                fallback_ep_id = new_ep.id
                ep_id_by_pair_map[(target_eq_id, target_poste_id)] = fallback_ep_id
                existing_ep_by_pair[(target_eq_id, target_poste_id)] = fallback_ep_id
            target_ep_id = fallback_ep_id
        key = (target_pr_id, target_ep_id, row.date_debut)
        obj = existing_aff_plan.get(key)
        if obj is None:
            pending_aff_plan_inserts.append(
                (
                    key,
                    {
                        "plan_roulement_id": target_pr_id,
                        "equipe_poste_id": target_ep_id,
                        "poste_id": target_poste_id,
                        "equipe_id": target_eq_id,
                        "date_debut": row.date_debut,
                        "date_fin": row.date_fin,
                    },
                )
            )
        else:
            if _apply_updates(obj, {"date_fin": row.date_fin}):
                tables["affectations_plan_poste"].updated += 1
            else:
                tables["affectations_plan_poste"].skipped += 1
    await db.flush()

    for key, values in pending_aff_plan_inserts:
        obj = AffectationPlanPoste(**values)
        db.add(obj)
        await db.flush()
        existing_aff_plan[key] = obj
        tables["affectations_plan_poste"].created += 1

    # 14. assignments (clé naturelle : (user_id, date, demi_journee, type_horaire_id, heure_debut, heure_fin, equipe_id, equipe_poste_id, poste_id))
    assign_queues: dict[tuple[Any, ...], list[Assignment]] = defaultdict(list)
    for a in (
        await db.execute(select(Assignment).order_by(Assignment.id.asc()))
    ).scalars().all():
        assign_queues[
            (
                a.user_id,
                a.date,
                a.demi_journee,
                a.type_horaire_id,
                a.heure_debut,
                a.heure_fin,
                a.equipe_id,
                a.equipe_poste_id,
                a.poste_id,
            )
        ].append(a)

    for row in data.assignments:
        target_uid = user_id_map[row.user_id]
        target_eq_id = (
            team_id_map[row.equipe_id] if row.equipe_id is not None else None
        )
        target_poste_id = (
            poste_id_map[row.poste_id] if row.poste_id is not None else None
        )
        if row.equipe_poste_id is not None:
            target_ep_id: int | None = equipe_poste_id_map[row.equipe_poste_id]
        elif target_eq_id is not None and target_poste_id is not None:
            target_ep_id = ep_id_by_pair_map.get(
                (target_eq_id, target_poste_id)
            ) or existing_ep_by_pair.get((target_eq_id, target_poste_id))
        else:
            target_ep_id = None
        target_st_id = shift_type_id_map[row.type_horaire_id]
        target_pj_id = (
            plan_j_id_map[row.plan_journalier_id]
            if row.plan_journalier_id is not None
            else None
        )
        target_override_by = (
            user_id_map[row.override_by] if row.override_by is not None else None
        )
        target_created_by = (
            user_id_map[row.created_by] if row.created_by is not None else None
        )
        target_updated_by = (
            user_id_map[row.updated_by] if row.updated_by is not None else None
        )
        key = (
            target_uid,
            row.date,
            row.demi_journee,
            target_st_id,
            row.heure_debut,
            row.heure_fin,
            target_eq_id,
            target_ep_id,
            target_poste_id,
        )
        queue = assign_queues.get(key, [])
        obj = queue.pop(0) if queue else None
        if obj is None:
            obj = Assignment(
                user_id=target_uid,
                equipe_id=target_eq_id,
                equipe_poste_id=target_ep_id,
                poste_id=target_poste_id,
                date=row.date,
                demi_journee=row.demi_journee,
                type_horaire_id=target_st_id,
                plan_journalier_id=target_pj_id,
                custom_group_id=row.custom_group_id,
                heure_debut=row.heure_debut,
                heure_fin=row.heure_fin,
                statut=row.statut,
                is_manual=row.is_manual,
                description=row.description,
                override_reason=row.override_reason,
                override_by=target_override_by,
                created_by=target_created_by,
                updated_by=target_updated_by,
            )
            db.add(obj)
            tables["assignments"].created += 1
        else:
            changed = _apply_updates(
                obj,
                {
                    "plan_journalier_id": target_pj_id,
                    "custom_group_id": row.custom_group_id,
                    "statut": row.statut,
                    "is_manual": row.is_manual,
                    "description": row.description,
                    "override_reason": row.override_reason,
                    "override_by": target_override_by,
                    "created_by": target_created_by,
                    "updated_by": target_updated_by,
                },
            )
            if changed:
                tables["assignments"].updated += 1
            else:
                tables["assignments"].skipped += 1
    await db.flush()


async def _run_replace_import(
    db: AsyncSession,
    data: JsonExportData,
    tables: dict[str, JsonImportTableCount],
) -> None:
    # Sauvegarde des password_hash existants indexés par matricule avant suppression
    pw_rows = (await db.execute(select(User.matricule, User.password_hash))).all()
    preserved_hashes: dict[str, str] = {
        matricule: pw_hash
        for matricule, pw_hash in pw_rows
        if pw_hash is not None
    }

    # Rupture de la circularité teams.manager_id -> users.id et trajets.parent_trajet_id -> trajets.id
    await db.execute(update(Team).values(manager_id=None))
    await db.execute(delete(TeamManager))
    await db.execute(update(Trajet).values(parent_trajet_id=None))

    # Nettoyage des tables base vie & transport hors EXPORT_TABLES en ordre inverse des FK
    for model in (
        MiseABlanc,
        AffectationAgentChambre,
        Chambre,
        Transport,
        AffectationAgentArret,
        TrajetHoraire,
        TrajetArret,
        TrajetParent,
        Trajet,
        ArretNavette,
        TransportConfig,
    ):
        await db.execute(delete(model))

    # Suppression dans l'ordre inverse des clés étrangères
    for _table_name, model in reversed(_TABLE_MODELS):
        await db.execute(delete(model))

    # Insertion topologique en conservant les IDs du dump (Core insert pour éviter
    # tout conflit avec l'identity_map de la session).
    if data.services:
        await db.execute(
            insert(Service),
            [
                {
                    "id": r.id,
                    "code": r.code,
                    "nom": r.nom,
                    "fuseau_horaire": r.fuseau_horaire,
                    "adresse": r.adresse,
                }
                for r in data.services
            ],
        )
        tables["services"].created = len(data.services)

    if data.departements:
        await db.execute(
            insert(Departement),
            [
                {
                    "id": r.id,
                    "code": r.code,
                    "nom": r.nom,
                    "service_id": r.service_id,
                    "ordre": r.ordre,
                    "date_cloture": r.date_cloture,
                }
                for r in data.departements
            ],
        )
        tables["departements"].created = len(data.departements)

    if data.postes:
        await db.execute(
            insert(Poste),
            [
                {"id": r.id, "nom": r.nom, "description": r.description}
                for r in data.postes
            ],
        )
        tables["postes"].created = len(data.postes)

    if data.shift_types:
        await db.execute(
            insert(ShiftType),
            [
                {
                    "id": r.id,
                    "code": r.code,
                    "nom": r.nom,
                    "couleur": r.couleur,
                    "utilisable_dans_roulement": r.utilisable_dans_roulement,
                    "categorie": (
                        r.categorie
                        if r.categorie is not None
                        else ("repos" if r.est_heure_repos else "travail")
                    ),
                    "est_heure_repos": (
                        r.categorie == "repos"
                        if r.categorie is not None
                        else r.est_heure_repos
                    ),
                }
                for r in data.shift_types
            ],
        )
        tables["shift_types"].created = len(data.shift_types)

    if data.jours_feries:
        await db.execute(
            insert(JourFerie),
            [
                {
                    "id": r.id,
                    "nom": r.nom,
                    "jour": r.jour,
                    "mois": r.mois,
                    "date": r.date,
                    "type": r.type,
                    "service_id": r.service_id,
                }
                for r in data.jours_feries
            ],
        )
        tables["jours_feries"].created = len(data.jours_feries)

    # Passe 1 teams : manager_id=None
    if data.teams:
        await db.execute(
            insert(Team),
            [
                {
                    "id": r.id,
                    "nom": r.nom,
                    "description": r.description,
                    "departement_id": r.departement_id,
                    "couleur": r.couleur,
                    "ordre": r.ordre,
                    "manager_id": None,
                    "effectif_cible": r.effectif_cible,
                }
                for r in data.teams
            ],
        )
        tables["teams"].created = len(data.teams)

    if data.users:
        await db.execute(
            insert(User),
            [
                {
                    "id": r.id,
                    "matricule": r.matricule,
                    "nom": r.nom,
                    "prenom": r.prenom,
                    "email": r.email,
                    "role": r.role,
                    "statut": r.statut,
                    "type_agent": r.type_agent,
                    "date_depart": r.date_depart,
                    "photo_url": r.photo_url,
                    "telephone": r.telephone,
                    "service_id": r.service_id,
                    "departement_id": r.departement_id,
                    "equipe_id": r.equipe_id,
                    "password_hash": preserved_hashes.get(r.matricule),
                    "is_local_account": r.is_local_account,
                    "is_active": r.is_active,
                    "is_vacant_placeholder": r.is_vacant_placeholder,
                }
                for r in data.users
            ],
        )
        tables["users"].created = len(data.users)

    # Passe 2 teams : restauration des manager_id et team_managers
    team_manager_inserts: list[dict[str, int]] = []
    for r in data.teams:
        mids = _resolve_export_team_manager_ids(r)
        if mids:
            await db.execute(
                update(Team).where(Team.id == r.id).values(manager_id=mids[0])
            )
            for mid in mids:
                team_manager_inserts.append({"team_id": r.id, "user_id": mid})
    if team_manager_inserts:
        await db.execute(insert(TeamManager), team_manager_inserts)

    if data.plans_roulement_journalier:
        await db.execute(
            insert(PlanRoulementJournalier),
            [
                {
                    "id": r.id,
                    "nom": r.nom,
                    "description": r.description,
                    "type_horaire_id": r.type_horaire_id,
                    "heure_debut": r.heure_debut,
                    "heure_fin": r.heure_fin,
                    "pause_debut": r.pause_debut,
                    "pause_fin": r.pause_fin,
                    "service_id": r.service_id,
                }
                for r in data.plans_roulement_journalier
            ],
        )
        tables["plans_roulement_journalier"].created = len(
            data.plans_roulement_journalier
        )

    if data.plans_roulement:
        identity_plan_j = {r.id: r.id for r in data.plans_roulement_journalier}
        await db.execute(
            insert(PlanRoulement),
            [
                {
                    "id": r.id,
                    "nom": r.nom,
                    "description": r.description,
                    "duree_semaines": r.duree_semaines,
                    "est_quart": r.est_quart,
                    "sequence": _remap_sequence(r.sequence, identity_plan_j),
                    "service_id": r.service_id,
                }
                for r in data.plans_roulement
            ],
        )
        tables["plans_roulement"].created = len(data.plans_roulement)

    legacy_jf_ep_ids = {r.equipe_poste_id for r in data.equipe_poste_jours_feries}
    ep_pair_to_id: dict[tuple[int, int], int] = {}
    ep_inserts: list[dict[str, Any]] = []
    max_ep_id = max((r.id for r in data.equipe_postes), default=0)
    for r in data.equipe_postes:
        ep_inserts.append(
            {
                "id": r.id,
                "equipe_id": r.equipe_id,
                "poste_id": r.poste_id,
                "ordre": r.ordre,
                "appliquer_jours_feries": bool(
                    r.appliquer_jours_feries or (r.id in legacy_jf_ep_ids)
                ),
            }
        )
        ep_pair_to_id.setdefault((r.equipe_id, r.poste_id), r.id)

    # Backfill défensif : allouer une instance EquipePoste synthétique si un dump legacy
    # contient des affectations sans equipe_poste_id et sans couple correspondant.
    for r in data.affectations_agent_poste:
        if r.equipe_poste_id is None and (r.equipe_id, r.poste_id) not in ep_pair_to_id:
            max_ep_id += 1
            ep_inserts.append(
                {
                    "id": max_ep_id,
                    "equipe_id": r.equipe_id,
                    "poste_id": r.poste_id,
                    "ordre": 10,
                    "appliquer_jours_feries": False,
                }
            )
            ep_pair_to_id[(r.equipe_id, r.poste_id)] = max_ep_id
    for r in data.affectations_plan_poste:
        if r.equipe_poste_id is None and (r.equipe_id, r.poste_id) not in ep_pair_to_id:
            max_ep_id += 1
            ep_inserts.append(
                {
                    "id": max_ep_id,
                    "equipe_id": r.equipe_id,
                    "poste_id": r.poste_id,
                    "ordre": 10,
                    "appliquer_jours_feries": False,
                }
            )
            ep_pair_to_id[(r.equipe_id, r.poste_id)] = max_ep_id

    if ep_inserts:
        await db.execute(insert(EquipePoste), ep_inserts)
        tables["equipe_postes"].created = len(ep_inserts)

    if data.equipe_poste_jours_feries:
        await db.execute(
            insert(EquipePosteJourFerie),
            [
                {
                    "id": r.id,
                    "equipe_poste_id": r.equipe_poste_id,
                    "jour_ferie_id": r.jour_ferie_id,
                }
                for r in data.equipe_poste_jours_feries
            ],
        )
        tables["equipe_poste_jours_feries"].created = len(
            data.equipe_poste_jours_feries
        )

    if data.affectations_agent_poste:
        vacant_user_ids = {
            r.id for r in data.users if r.is_vacant_placeholder
        }
        await db.execute(
            insert(AffectationAgentPoste),
            [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "equipe_poste_id": r.equipe_poste_id
                    if r.equipe_poste_id is not None
                    else ep_pair_to_id[(r.equipe_id, r.poste_id)],
                    "poste_id": r.poste_id,
                    "equipe_id": r.equipe_id,
                    "date_debut": r.date_debut,
                    "date_fin": r.date_fin,
                    "allow_multi_poste": bool(
                        r.allow_multi_poste or (r.user_id in vacant_user_ids)
                    ),
                }
                for r in data.affectations_agent_poste
            ],
        )
        tables["affectations_agent_poste"].created = len(
            data.affectations_agent_poste
        )

    if data.affectations_plan_poste:
        await db.execute(
            insert(AffectationPlanPoste),
            [
                {
                    "id": r.id,
                    "plan_roulement_id": r.plan_roulement_id,
                    "equipe_poste_id": r.equipe_poste_id
                    if r.equipe_poste_id is not None
                    else ep_pair_to_id[(r.equipe_id, r.poste_id)],
                    "poste_id": r.poste_id,
                    "equipe_id": r.equipe_id,
                    "date_debut": r.date_debut,
                    "date_fin": r.date_fin,
                }
                for r in data.affectations_plan_poste
            ],
        )
        tables["affectations_plan_poste"].created = len(data.affectations_plan_poste)

    if data.assignments:
        await db.execute(
            insert(Assignment),
            [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "equipe_id": r.equipe_id,
                    "equipe_poste_id": (
                        r.equipe_poste_id
                        if r.equipe_poste_id is not None
                        else (
                            ep_pair_to_id.get((r.equipe_id, r.poste_id))
                            if r.equipe_id is not None and r.poste_id is not None
                            else None
                        )
                    ),
                    "poste_id": r.poste_id,
                    "date": r.date,
                    "demi_journee": r.demi_journee,
                    "type_horaire_id": r.type_horaire_id,
                    "plan_journalier_id": r.plan_journalier_id,
                    "custom_group_id": r.custom_group_id,
                    "heure_debut": r.heure_debut,
                    "heure_fin": r.heure_fin,
                    "statut": r.statut,
                    "is_manual": r.is_manual,
                    "description": r.description,
                    "override_reason": r.override_reason,
                    "override_by": r.override_by,
                    "created_by": r.created_by,
                    "updated_by": r.updated_by,
                }
                for r in data.assignments
            ],
        )
        tables["assignments"].created = len(data.assignments)

    # Réinitialisation des séquences PostgreSQL sur toutes les tables à PK id
    for table_name, model in _TABLE_MODELS:
        seq_name = (
            await db.execute(
                text("SELECT pg_get_serial_sequence(:tbl, 'id')"),
                {"tbl": table_name},
            )
        ).scalar_one_or_none()
        if not seq_name:
            continue
        max_id = (await db.execute(select(func.max(model.id)))).scalar_one_or_none()
        if max_id is None:
            await db.execute(text("SELECT setval(:seq, 1, false)"), {"seq": seq_name})
        else:
            await db.execute(
                text("SELECT setval(:seq, :val, true)"),
                {"seq": seq_name, "val": int(max_id)},
            )


async def import_json_dump(
    db: AsyncSession,
    payload: JsonExportDump,
    current_user: User,
    *,
    mode: Literal["merge", "replace"],
    dry_run: bool,
) -> JsonImportOut:
    """Valide et importe un dump JSON de façon atomique (savepoint + dry_run)."""
    _validate_import_references(payload)

    if mode == "replace":
        has_active_admin = any(
            u.is_active and u.role == UserRole.admin and not u.is_vacant_placeholder
            for u in payload.data.users
        )
        if not has_active_admin:
            raise AppError(
                422,
                "Le mode 'replace' exige au moins un administrateur actif dans le dump",
                "IMPORT_NO_ADMIN",
                field="data.users",
            )

    actor_id = current_user.id
    actor_matricule = current_user.matricule
    tables = _empty_table_counts()

    try:
        async with db.begin_nested():
            if mode == "merge":
                await _run_merge_import(db, payload.data, tables)
            else:
                await _run_replace_import(db, payload.data, tables)

            if dry_run:
                raise _DryRunRollback()
    except _DryRunRollback:
        await db.rollback()
    except IntegrityError as exc:
        await db.rollback()
        raise _translate_integrity_error(exc) from exc

    if not dry_run:
        await db.commit()

    result = JsonImportOut(
        mode=mode,
        dry_run=dry_run,
        total_created=sum(c.created for c in tables.values()),
        total_updated=sum(c.updated for c in tables.values()),
        total_skipped=sum(c.skipped for c in tables.values()),
        tables=tables,
    )

    audit_logger.info(
        "IMPORT_JSON mode=%s dry_run=%s user_id=%s matricule=%s total_created=%s total_updated=%s total_skipped=%s tables=%s",
        mode,
        dry_run,
        actor_id,
        actor_matricule,
        result.total_created,
        result.total_updated,
        result.total_skipped,
        {name: count.model_dump() for name, count in tables.items()},
    )
    return result
