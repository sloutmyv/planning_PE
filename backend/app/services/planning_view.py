"""Service de consultation du planning (métadonnées et grille par période)."""
import calendar
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import assert_service_access
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment, DemiJournee
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.trajet import Trajet
from app.models.transport import Transport, TransportStatut
from app.models.user import User, UserRole
from app.services.planning_rules import compute_deviations_for_users
from app.services.team_access import get_managed_team_ids
from app.services.time_utils import (
    compute_assignment_work_and_pause_minutes,
    compute_plan_journalier_durations,
)

_MISSING_POSTE_ORDER = 999999
_MAX_GRID_SPAN_DAYS = 366


def compute_period_bounds(reference_date: date, period: str) -> tuple[date, date]:
    """Calcule les bornes inclusives (début, fin) d'une période de vue planning."""
    if period == "1j":
        return reference_date, reference_date
    if period == "1w":
        start = reference_date - timedelta(days=reference_date.weekday())
        return start, start + timedelta(days=6)
    if period == "1m":
        start = reference_date.replace(day=1)
        last_day = calendar.monthrange(reference_date.year, reference_date.month)[1]
        return start, reference_date.replace(day=last_day)
    if period == "3m":
        start = reference_date.replace(day=1)
        total_months = (reference_date.year * 12 + (reference_date.month - 1)) + 2
        end_year, end_month_zero = divmod(total_months, 12)
        end_month = end_month_zero + 1
        last_day = calendar.monthrange(end_year, end_month)[1]
        return start, date(end_year, end_month, last_day)
    if period == "1y":
        return date(reference_date.year, 1, 1), date(reference_date.year, 12, 31)
    raise ValueError(f"Période invalide : {period}")


def _can_user_edit_agent(
    current_user: User,
    agent: User,
    teams_by_id: dict[int, Team],
    managed_team_ids: set[int] | None = None,
) -> bool:
    """Détermine si l'utilisateur courant peut éditer le planning de l'agent."""
    if current_user.role == UserRole.admin:
        return True
    if current_user.role == UserRole.cadre:
        return (
            current_user.service_id is not None
            and agent.service_id == current_user.service_id
        )
    if current_user.role == UserRole.manager:
        if agent.equipe_id is None:
            return False
        if managed_team_ids is not None:
            return agent.equipe_id in managed_team_ids
        if current_user.equipe_id == agent.equipe_id:
            return True
        team = teams_by_id.get(agent.equipe_id)
        return team is not None and team.manager_id == current_user.id
    return False


def can_user_edit_team(
    current_user: User,
    team: Team,
    dept_service_id: int,
    managed_team_ids: set[int] | None = None,
) -> bool:
    """Détermine si l'utilisateur courant peut éditer le planning de l'équipe."""
    if current_user.role == UserRole.admin:
        return True
    if current_user.role == UserRole.cadre:
        return current_user.service_id == dept_service_id
    if current_user.role == UserRole.manager:
        if managed_team_ids is not None:
            return team.id in managed_team_ids
        return current_user.equipe_id == team.id or team.manager_id == current_user.id
    return False


def _serialize_service(service: Service) -> dict[str, Any]:
    return {
        "id": service.id,
        "code": service.code,
        "nom": service.nom,
    }


def _serialize_departement(dept: Departement) -> dict[str, Any]:
    return {
        "id": dept.id,
        "code": dept.code,
        "nom": dept.nom,
        "service_id": dept.service_id,
        "ordre": dept.ordre,
    }


async def get_planning_meta(db: AsyncSession, current_user: User) -> dict[str, Any]:
    """Retourne les filtres disponibles pour la vue planning, cloisonnés par service."""
    shift_types_rows = (
        await db.execute(
            select(ShiftType).order_by(
                func.lower(ShiftType.code).asc(),
                ShiftType.code.asc(),
                ShiftType.id.asc(),
            )
        )
    ).scalars().all()
    shift_types = [
        {
            "id": st.id,
            "code": st.code,
            "nom": st.nom,
            "couleur": st.couleur,
            "utilisable_dans_roulement": st.utilisable_dans_roulement,
            "categorie": st.categorie,
            "est_heure_repos": st.est_heure_repos,
        }
        for st in shift_types_rows
    ]

    is_admin = current_user.role == UserRole.admin
    if not is_admin and current_user.service_id is None:
        return {
            "services": [],
            "departements": [],
            "equipes": [],
            "postes": [],
            "shift_types": shift_types,
            "plans_journalier": [],
            "agents": [],
            "arrets_navette": [],
            "trajets": [],
            "default_service_id": None,
            "default_departement_id": None,
        }

    services_stmt = select(Service).order_by(Service.nom.asc(), Service.id.asc())
    depts_stmt = (
        select(Departement)
        .join(Service, Departement.service_id == Service.id)
        .order_by(
            Service.nom.asc(),
            Departement.ordre.asc(),
            Departement.nom.asc(),
            Departement.id.asc(),
        )
    )
    teams_stmt = (
        select(Team, Departement.service_id)
        .join(Departement, Team.departement_id == Departement.id)
        .order_by(Team.ordre.asc(), Team.nom.asc(), Team.id.asc())
    )

    if not is_admin:
        services_stmt = services_stmt.where(Service.id == current_user.service_id)
        depts_stmt = depts_stmt.where(Departement.service_id == current_user.service_id)
        teams_stmt = teams_stmt.where(Departement.service_id == current_user.service_id)

    services_rows = (await db.execute(services_stmt)).scalars().all()
    depts_rows = (await db.execute(depts_stmt)).scalars().all()
    teams_rows = (await db.execute(teams_stmt)).all()

    services = [_serialize_service(s) for s in services_rows]
    departements = [_serialize_departement(d) for d in depts_rows]
    equipes = [
        {
            "id": team.id,
            "nom": team.nom,
            "departement_id": team.departement_id,
            "service_id": svc_id,
            "couleur": team.couleur,
            "ordre": team.ordre,
        }
        for team, svc_id in teams_rows
    ]

    if is_admin:
        postes_rows = (
            await db.execute(select(Poste).order_by(Poste.nom.asc(), Poste.id.asc()))
        ).scalars().all()
    else:
        scoped_team_ids = [eq["id"] for eq in equipes]
        if scoped_team_ids:
            postes_rows = (
                await db.execute(
                    select(Poste)
                    .join(EquipePoste, EquipePoste.poste_id == Poste.id)
                    .where(EquipePoste.equipe_id.in_(scoped_team_ids))
                    .distinct()
                    .order_by(Poste.nom.asc(), Poste.id.asc())
                )
            ).scalars().all()
        else:
            postes_rows = []

    postes = [{"id": p.id, "nom": p.nom} for p in postes_rows]

    today = date.today()
    agents_stmt = select(User).where(
        User.is_active.is_(True),
        User.is_vacant_placeholder.is_(False),
        or_(User.date_depart.is_(None), User.date_depart >= today),
    )
    if not is_admin:
        agents_stmt = agents_stmt.where(User.service_id == current_user.service_id)
    agents_stmt = agents_stmt.order_by(
        User.nom.asc(), User.prenom.asc(), User.id.asc()
    )
    agents_rows = (await db.execute(agents_stmt)).scalars().all()
    agent_ids = [u.id for u in agents_rows]
    arret_by_agent: dict[int, int] = {}
    if agent_ids:
        aff_arret_rows = (
            await db.execute(
                select(AffectationAgentArret.user_id, AffectationAgentArret.arret_navette_id)
                .where(
                    AffectationAgentArret.user_id.in_(agent_ids),
                    AffectationAgentArret.date_debut <= today,
                    or_(
                        AffectationAgentArret.date_fin.is_(None),
                        AffectationAgentArret.date_fin >= today,
                    ),
                )
                .order_by(
                    AffectationAgentArret.date_debut.desc(),
                    AffectationAgentArret.id.desc(),
                )
            )
        ).all()
        for uid, aid in aff_arret_rows:
            arret_by_agent.setdefault(uid, aid)

    teams_by_id = {team.id: team for team, _svc_id in teams_rows}
    managed_team_ids = (
        await get_managed_team_ids(db, current_user)
        if current_user.role == UserRole.manager
        else None
    )
    agents = [
        {
            "id": u.id,
            "matricule": u.matricule,
            "nom": u.nom,
            "prenom": u.prenom,
            "service_id": u.service_id,
            "departement_id": u.departement_id,
            "equipe_id": u.equipe_id,
            "can_edit": _can_user_edit_agent(
                current_user, u, teams_by_id, managed_team_ids=managed_team_ids
            ),
            "is_vacant_placeholder": u.is_vacant_placeholder,
            "arret_navette_id": arret_by_agent.get(u.id),
        }
        for u in agents_rows
    ]

    arrets_stmt = select(ArretNavette).where(ArretNavette.actif.is_(True))
    trajets_stmt = select(Trajet).where(Trajet.actif.is_(True))
    if not is_admin:
        arrets_stmt = arrets_stmt.where(
            ArretNavette.service_id == current_user.service_id
        )
        trajets_stmt = trajets_stmt.where(Trajet.service_id == current_user.service_id)
    arrets_rows = (
        await db.execute(
            arrets_stmt.order_by(ArretNavette.nom.asc(), ArretNavette.id.asc())
        )
    ).scalars().all()
    trajets_rows = (
        await db.execute(trajets_stmt.order_by(Trajet.nom.asc(), Trajet.id.asc()))
    ).scalars().all()
    arrets_navette = [
        {"id": a.id, "nom": a.nom, "service_id": a.service_id} for a in arrets_rows
    ]
    trajets = [
        {
            "id": t.id,
            "nom": t.nom,
            "direction": t.direction.value if hasattr(t.direction, "value") else str(t.direction),
            "service_id": t.service_id,
        }
        for t in trajets_rows
    ]

    pj_stmt = (
        select(PlanRoulementJournalier, ShiftType)
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
        .order_by(PlanRoulementJournalier.nom.asc(), PlanRoulementJournalier.id.asc())
    )
    if not is_admin:
        pj_stmt = pj_stmt.where(
            PlanRoulementJournalier.service_id == current_user.service_id
        )
    pj_rows = (await db.execute(pj_stmt)).all()
    plans_journalier = []
    for pj, st in pj_rows:
        work_min, pause_min = compute_plan_journalier_durations(
            pj.heure_debut, pj.heure_fin, pj.pause_debut, pj.pause_fin
        )
        plans_journalier.append(
            {
                "id": pj.id,
                "nom": pj.nom,
                "service_id": pj.service_id,
                "type_horaire_id": pj.type_horaire_id,
                "type_horaire_code": st.code,
                "type_horaire_nom": st.nom,
                "type_horaire_couleur": st.couleur,
                "heure_debut": pj.heure_debut,
                "heure_fin": pj.heure_fin,
                "pause_debut": pj.pause_debut,
                "pause_fin": pj.pause_fin,
                "duree_travail_minutes": work_min,
                "duree_pause_minutes": pause_min,
            }
        )

    service_ids = {s["id"] for s in services}
    if current_user.service_id is not None and current_user.service_id in service_ids:
        default_service_id: int | None = current_user.service_id
    elif services:
        default_service_id = services[0]["id"]
    else:
        default_service_id = None

    dept_ids = {d["id"] for d in departements}
    default_departement_id = (
        current_user.departement_id
        if current_user.departement_id is not None
        and current_user.departement_id in dept_ids
        else None
    )

    return {
        "services": services,
        "departements": departements,
        "equipes": equipes,
        "postes": postes,
        "shift_types": shift_types,
        "plans_journalier": plans_journalier,
        "agents": agents,
        "arrets_navette": arrets_navette,
        "trajets": trajets,
        "default_service_id": default_service_id,
        "default_departement_id": default_departement_id,
    }


async def _resolve_grid_scope(
    db: AsyncSession,
    current_user: User,
    *,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
) -> tuple[Service | None, Departement | None, int | None, bool]:
    """Valide l'accès aux filtres de périmètre et résout (service, departement, effective_service_id, empty)."""
    resolved_service: Service | None = None
    resolved_dept: Departement | None = None
    effective_service_id: int | None = service_id

    if service_id is not None:
        svc = await db.get(Service, service_id)
        if svc is None:
            raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
        assert_service_access(current_user, svc.id)
        resolved_service = svc

    if departement_id is not None:
        dept_row = (
            await db.execute(
                select(Departement, Service)
                .join(Service, Departement.service_id == Service.id)
                .where(Departement.id == departement_id)
            )
        ).one_or_none()
        if dept_row is None:
            raise AppError(
                404, "Département introuvable", "NOT_FOUND", field="departement_id"
            )
        dept_obj, dept_svc = dept_row
        assert_service_access(current_user, dept_obj.service_id)
        resolved_dept = dept_obj
        if resolved_service is None:
            resolved_service = dept_svc
            effective_service_id = dept_svc.id

    if equipe_id is not None:
        team_row = (
            await db.execute(
                select(Team, Departement, Service)
                .join(Departement, Team.departement_id == Departement.id)
                .join(Service, Departement.service_id == Service.id)
                .where(Team.id == equipe_id)
            )
        ).one_or_none()
        if team_row is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
        _team_obj, team_dept, team_svc = team_row
        assert_service_access(current_user, team_dept.service_id)
        if resolved_dept is None:
            resolved_dept = team_dept
        if resolved_service is None:
            resolved_service = team_svc
            effective_service_id = team_svc.id

    if current_user.role != UserRole.admin and effective_service_id is None:
        if current_user.service_id is None:
            return None, None, None, True
        effective_service_id = current_user.service_id
        resolved_service = await db.get(Service, current_user.service_id)
        if resolved_service is None:
            return None, None, None, True

    return resolved_service, resolved_dept, effective_service_id, False


async def get_planning_grid(
    db: AsyncSession,
    current_user: User,
    *,
    reference_date: date,
    period: str = "1m",
    start_date: date | None = None,
    end_date: date | None = None,
    service_id: int | None = None,
    departement_id: int | None = None,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    type_horaire_id: int | None = None,
    include_deviations: bool = True,
) -> dict[str, Any]:
    """Construit la grille planning pour la période et les filtres demandés."""
    if start_date is not None or end_date is not None:
        if start_date is None or end_date is None:
            raise AppError(
                422,
                "Veuillez renseigner à la fois start_date et end_date",
                "VALIDATION_ERROR",
                field="start_date" if start_date is None else "end_date",
            )
        if end_date < start_date:
            raise AppError(
                422,
                "La date de fin doit être postérieure ou égale à la date de début",
                "VALIDATION_ERROR",
                field="end_date",
            )
        if (end_date - start_date).days + 1 > _MAX_GRID_SPAN_DAYS:
            raise AppError(
                422,
                f"La période affichée ne peut pas dépasser {_MAX_GRID_SPAN_DAYS} jours",
                "VALIDATION_ERROR",
                field="end_date",
            )
        period_start, period_end = start_date, end_date
    else:
        if period == "custom":
            raise AppError(
                422,
                "start_date et end_date sont requis pour la période custom",
                "VALIDATION_ERROR",
                field="start_date",
            )
        period_start, period_end = compute_period_bounds(reference_date, period)

    resolved_service, resolved_dept, effective_service_id, is_empty = (
        await _resolve_grid_scope(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
        )
    )
    service_meta = _serialize_service(resolved_service) if resolved_service else None
    dept_meta = _serialize_departement(resolved_dept) if resolved_dept else None

    if is_empty:
        return {
            "period": period,
            "reference_date": reference_date,
            "period_start": period_start,
            "period_end": period_end,
            "service": service_meta,
            "departement": dept_meta,
            "rows": [],
            "deviations": [],
            "holidays": [],
        }

    teams_stmt = (
        select(Team, Departement, Service)
        .join(Departement, Team.departement_id == Departement.id)
        .join(Service, Departement.service_id == Service.id)
    )
    if effective_service_id is not None:
        teams_stmt = teams_stmt.where(Departement.service_id == effective_service_id)
    if departement_id is not None:
        teams_stmt = teams_stmt.where(Team.departement_id == departement_id)
    if equipe_id is not None:
        teams_stmt = teams_stmt.where(Team.id == equipe_id)

    teams_stmt = teams_stmt.order_by(
        Service.nom.asc(),
        Departement.ordre.asc(),
        Departement.nom.asc(),
        Team.ordre.asc(),
        Team.nom.asc(),
        Team.id.asc(),
    )
    target_teams = (await db.execute(teams_stmt)).all()
    if not target_teams:
        return {
            "period": period,
            "reference_date": reference_date,
            "period_start": period_start,
            "period_end": period_end,
            "service": service_meta,
            "departement": dept_meta,
            "rows": [],
            "deviations": [],
            "holidays": [],
        }

    team_info: dict[int, tuple[Team, Departement, Service]] = {
        team.id: (team, dept, svc) for team, dept, svc in target_teams
    }
    team_ids = list(team_info.keys())

    ep_rows = (
        await db.execute(
            select(EquipePoste).where(EquipePoste.equipe_id.in_(team_ids))
        )
    ).scalars().all()
    poste_ordre_by_ep_id: dict[int, int] = {ep.id: ep.ordre for ep in ep_rows}
    poste_ordre_map: dict[tuple[int, int], int] = {
        (ep.equipe_id, ep.poste_id): ep.ordre for ep in ep_rows
    }
    ep_ids_by_team_poste: dict[tuple[int, int], list[int]] = {}
    for ep in ep_rows:
        ep_ids_by_team_poste.setdefault((ep.equipe_id, ep.poste_id), []).append(ep.id)

    aff_rows = (
        await db.execute(
            select(AffectationAgentPoste, User, Poste)
            .join(User, AffectationAgentPoste.user_id == User.id)
            .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
            .where(
                AffectationAgentPoste.equipe_id.in_(team_ids),
                AffectationAgentPoste.date_debut <= period_end,
                or_(
                    AffectationAgentPoste.date_fin.is_(None),
                    AffectationAgentPoste.date_fin >= period_start,
                ),
                or_(User.date_depart.is_(None), User.date_depart >= period_start),
            )
            .order_by(
                AffectationAgentPoste.date_debut.desc(),
                AffectationAgentPoste.id.desc(),
            )
        )
    ).all()

    assign_rows = (
        await db.execute(
            select(Assignment, ShiftType, User, Poste, PlanRoulementJournalier)
            .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
            .join(User, Assignment.user_id == User.id)
            .outerjoin(Poste, Assignment.poste_id == Poste.id)
            .outerjoin(
                PlanRoulementJournalier,
                Assignment.plan_journalier_id == PlanRoulementJournalier.id,
            )
            .where(
                Assignment.equipe_id.in_(team_ids),
                Assignment.date >= period_start,
                Assignment.date <= period_end,
            )
            .order_by(
                Assignment.date.asc(),
                Assignment.demi_journee.asc(),
                Assignment.heure_debut.asc().nulls_first(),
                Assignment.id.asc(),
            )
        )
    ).all()

    rows_by_key: dict[tuple[int, tuple[str, int | None] | None, int], dict[str, Any]] = {}
    teams_with_activity: set[int] = set()

    for aff, user, poste in aff_rows:
        teams_with_activity.add(aff.equipe_id)
        key = (
            aff.equipe_id,
            ("ep", aff.equipe_poste_id) if user.is_vacant_placeholder else None,
            user.id,
        )
        if key not in rows_by_key:
            rows_by_key[key] = {
                "user": user,
                "equipe_poste_id": aff.equipe_poste_id,
                "poste_id": poste.id,
                "poste_nom": poste.nom,
                "assignments": [],
            }

    assign_poste_fallback: dict[
        tuple[int, tuple[str, int | None] | None, int], tuple[int | None, int, str]
    ] = {}
    for assign, st, user, poste, plan_j in assign_rows:
        if assign.equipe_id is None:
            continue
        teams_with_activity.add(assign.equipe_id)
        resolved_ep_id = assign.equipe_poste_id
        if resolved_ep_id is None and assign.poste_id is not None:
            candidates = ep_ids_by_team_poste.get((assign.equipe_id, assign.poste_id), [])
            if len(candidates) == 1:
                resolved_ep_id = candidates[0]
        vacant_slot_key = (
            (
                ("ep", resolved_ep_id)
                if resolved_ep_id is not None
                else ("poste", assign.poste_id)
            )
            if user.is_vacant_placeholder
            else None
        )
        key = (assign.equipe_id, vacant_slot_key, user.id)
        if key not in rows_by_key:
            rows_by_key[key] = {
                "user": user,
                "equipe_poste_id": resolved_ep_id
                if user.is_vacant_placeholder
                else None,
                "poste_id": poste.id
                if (user.is_vacant_placeholder and poste is not None)
                else None,
                "poste_nom": poste.nom
                if (user.is_vacant_placeholder and poste is not None)
                else None,
                "assignments": [],
            }
        if rows_by_key[key]["poste_id"] is None and poste is not None:
            assign_poste_fallback[key] = (resolved_ep_id, poste.id, poste.nom)
        work_min, pause_min = compute_assignment_work_and_pause_minutes(
            assign.date,
            assign.demi_journee,
            assign.heure_debut,
            assign.heure_fin,
            plan_j,
            est_heure_repos=(st.categorie != "travail" or st.est_heure_repos),
        )
        rows_by_key[key]["assignments"].append(
            {
                "id": assign.id,
                "date": assign.date,
                "demi_journee": assign.demi_journee,
                "type_horaire_id": assign.type_horaire_id,
                "type_horaire_code": st.code,
                "type_horaire_nom": st.nom,
                "type_horaire_couleur": st.couleur,
                "categorie": st.categorie,
                "est_heure_repos": st.est_heure_repos,
                "plan_journalier_id": assign.plan_journalier_id,
                "custom_group_id": assign.custom_group_id,
                "heure_debut": assign.heure_debut,
                "heure_fin": assign.heure_fin,
                "duree_travail_minutes": work_min,
                "duree_pause_minutes": pause_min,
                "statut": assign.statut,
                "is_manual": assign.is_manual,
                "description": assign.description,
                "override_reason": assign.override_reason,
                "equipe_poste_id": assign.equipe_poste_id,
                "poste_id": assign.poste_id,
                "equipe_id": assign.equipe_id,
            }
        )

    for key, (fb_ep_id, fb_poste_id, fb_poste_nom) in assign_poste_fallback.items():
        if rows_by_key[key]["poste_id"] is None:
            rows_by_key[key]["equipe_poste_id"] = fb_ep_id
            rows_by_key[key]["poste_id"] = fb_poste_id
            rows_by_key[key]["poste_nom"] = fb_poste_nom

    fallback_team_ids = [tid for tid in team_ids if tid not in teams_with_activity]
    if fallback_team_ids:
        fallback_users = (
            await db.execute(
                select(User).where(
                    User.equipe_id.in_(fallback_team_ids),
                    User.is_active.is_(True),
                    User.is_vacant_placeholder.is_(False),
                    or_(User.date_depart.is_(None), User.date_depart >= period_start),
                )
            )
        ).scalars().all()
        for user in fallback_users:
            if user.equipe_id is None:
                continue
            key = (user.equipe_id, None, user.id)
            if key not in rows_by_key:
                rows_by_key[key] = {
                    "user": user,
                    "equipe_poste_id": None,
                    "poste_id": None,
                    "poste_nom": None,
                    "assignments": [],
                }

    managed_team_ids = (
        await get_managed_team_ids(db, current_user)
        if current_user.role == UserRole.manager
        else None
    )
    sortable_rows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for (eq_id, _poste_key, _uid), entry in rows_by_key.items():
        row_poste_id: int | None = entry["poste_id"]
        row_ep_id: int | None = entry.get("equipe_poste_id")
        if poste_id is not None and row_poste_id != poste_id:
            continue
        assignments: list[dict[str, Any]] = entry["assignments"]
        if type_horaire_id is not None and not any(
            a["type_horaire_id"] == type_horaire_id for a in assignments
        ):
            continue

        team, dept, svc = team_info[eq_id]
        user: User = entry["user"]
        row_poste_nom: str | None = entry["poste_nom"]
        if row_ep_id is not None and row_ep_id in poste_ordre_by_ep_id:
            poste_ordre = poste_ordre_by_ep_id[row_ep_id]
        elif row_poste_id is not None:
            poste_ordre = poste_ordre_map.get((eq_id, row_poste_id))
        else:
            poste_ordre = None
        poste_ordre_sort = (
            poste_ordre if poste_ordre is not None else _MISSING_POSTE_ORDER
        )
        poste_nom_sort = (row_poste_nom or "").lower()

        row_dict = {
            "user_id": user.id,
            "matricule": user.matricule,
            "nom": user.nom,
            "prenom": user.prenom,
            "departement_id": dept.id,
            "departement_nom": dept.nom,
            "equipe_id": team.id,
            "equipe_nom": team.nom,
            "equipe_couleur": team.couleur,
            "equipe_poste_id": row_ep_id,
            "poste_id": row_poste_id,
            "poste_nom": row_poste_nom,
            "poste_ordre": poste_ordre,
            "can_edit": can_user_edit_team(
                current_user,
                team,
                dept.service_id,
                managed_team_ids=managed_team_ids,
            ),
            "is_vacant_placeholder": user.is_vacant_placeholder,
            "n_chambre": getattr(user, "n_chambre", None),
            "arret_navette": getattr(user, "arret_navette", None),
            "assignments": assignments,
            "transports": [],
        }
        sort_key = (
            svc.nom.lower(),
            svc.nom,
            dept.ordre,
            dept.nom.lower(),
            dept.nom,
            team.ordre,
            team.nom.lower(),
            team.nom,
            poste_ordre_sort,
            poste_nom_sort,
            row_poste_nom or "",
            row_ep_id or 0,
            user.nom.lower(),
            user.nom,
            user.prenom.lower(),
            user.prenom,
            user.id,
        )
        sortable_rows.append((sort_key, row_dict))

    sortable_rows.sort(key=lambda item: item[0])
    rows = [row for _, row in sortable_rows]
    for row in rows:
        row["assignments"].sort(
            key=lambda a: (
                a["date"],
                a["demi_journee"].value,
                a["heure_debut"] is not None,
                a["heure_debut"] or time.min,
                a["id"],
            )
        )

    grid_user_ids = sorted(
        {r["user_id"] for r in rows if not r["is_vacant_placeholder"]}
    )
    if grid_user_ids:
        transport_rows = (
            await db.execute(
                select(Transport, ArretNavette.nom, Trajet.nom)
                .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
                .outerjoin(Trajet, Transport.trajet_id == Trajet.id)
                .where(
                    Transport.user_id.in_(grid_user_ids),
                    or_(
                        and_(
                            Transport.date >= period_start,
                            Transport.date <= period_end,
                        ),
                        and_(
                            Transport.display_date.is_not(None),
                            Transport.display_date >= period_start,
                            Transport.display_date <= period_end,
                        ),
                    ),
                    Transport.statut != TransportStatut.annule,
                )
                .order_by(
                    Transport.date.asc(),
                    Transport.type.asc(),
                    Transport.id.asc(),
                )
            )
        ).all()
        transports_by_user: dict[int, list[dict[str, Any]]] = {}
        for tr, arret_nom, trajet_nom in transport_rows:
            transports_by_user.setdefault(tr.user_id, []).append(
                {
                    "id": tr.id,
                    "date": tr.date,
                    "type": tr.type,
                    "arret_navette_id": tr.arret_navette_id,
                    "arret_navette_nom": arret_nom,
                    "trajet_id": tr.trajet_id,
                    "trajet_nom": trajet_nom,
                    "heure_estimee": tr.heure_estimee,
                    "heure_sur_site": tr.heure_sur_site,
                    "display_date": tr.display_date or tr.date,
                    "display_demi_journee": tr.display_demi_journee or DemiJournee.jour,
                    "is_manual": tr.is_manual,
                    "commentaire": tr.commentaire,
                    "statut": tr.statut,
                }
            )
        for row in rows:
            if not row["is_vacant_placeholder"]:
                row["transports"] = transports_by_user.get(row["user_id"], [])

    deviations = (
        await compute_deviations_for_users(
            db,
            [r["user_id"] for r in rows],
            period_start,
            period_end,
        )
        if include_deviations
        else []
    )

    target_service_ids = sorted({svc.id for _team, _dept, svc in target_teams})
    jf_rows = (
        await db.execute(
            select(JourFerie).where(
                or_(
                    JourFerie.service_id.is_(None),
                    JourFerie.service_id.in_(target_service_ids),
                )
            )
        )
    ).scalars().all()
    holiday_set: set[tuple[date, str]] = set()
    for jf in jf_rows:
        if jf.type == TypeJourFerie.date_annuel:
            if jf.mois is None or jf.jour is None:
                continue
            for year in range(period_start.year, period_end.year + 1):
                try:
                    occ = date(year, jf.mois, jf.jour)
                except ValueError:
                    continue
                if period_start <= occ <= period_end:
                    holiday_set.add((occ, jf.nom))
        elif jf.type == TypeJourFerie.chome_specifique:
            if jf.date is not None and period_start <= jf.date <= period_end:
                holiday_set.add((jf.date, jf.nom))

    holidays = [
        {"date": d, "nom": nom}
        for d, nom in sorted(holiday_set, key=lambda item: (item[0], item[1]))
    ]

    return {
        "period": period,
        "reference_date": reference_date,
        "period_start": period_start,
        "period_end": period_end,
        "service": service_meta,
        "departement": dept_meta,
        "rows": rows,
        "deviations": deviations,
        "holidays": holidays,
    }
