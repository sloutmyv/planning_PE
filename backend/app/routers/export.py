"""Endpoints API d'export PDF et d'export/import JSON (/api/v1/export)."""
import calendar
import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_chambre import AffectationAgentChambre
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment, AssignmentStatut
from app.models.chambre import Chambre
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.mise_a_blanc import MiseABlanc, MiseABlancStatut
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.trajet import Trajet
from app.models.transport import Transport, TransportStatut, TypeTransport
from app.models.user import User, UserRole
from app.schemas.json_export import JsonExportDump, JsonImportOut
from app.services.json_export import build_json_dump, import_json_dump
from app.services.pdf_export import (
    render_base_vie_pdf,
    render_planning_pdf,
    render_suivi_pdf,
    render_transport_daily_pdf,
    render_transport_pdf,
)
from app.services.planning_rules import shift_interval
from app.services.planning_view import _resolve_grid_scope
from app.services.suivi_heures import compute_suivi_heures
from app.services.transport_lists import build_daily_transport_lists

router = APIRouter(tags=["export"])

ExportType = Literal["planning", "transport", "base-vie", "suivi"]

_MAX_PLANNING_EXPORT_DAYS = 93
_MAX_LISTING_EXPORT_DAYS = 366
_MISSING_POSTE_ORDER = 999999


def _resolve_default_dates(
    start_date: datetime.date | None,
    end_date: datetime.date | None,
) -> tuple[datetime.date, datetime.date]:
    today = datetime.date.today()
    resolved_start = start_date if start_date is not None else today.replace(day=1)
    if end_date is not None:
        resolved_end = end_date
    else:
        last_day = calendar.monthrange(today.year, today.month)[1]
        resolved_end = datetime.date(today.year, today.month, last_day)
    return resolved_start, resolved_end


async def _enforce_strict_rbac_filters(
    db: AsyncSession,
    current_user: User,
    *,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    user_id: int | None,
) -> tuple[
    Service | None,
    Departement | None,
    int | None,
    set[int] | None,
    bool,
]:
    """Applique _resolve_grid_scope puis resserre le RBAC pour cadre, manager et agent."""
    resolved_service, resolved_dept, effective_service_id, is_empty = (
        await _resolve_grid_scope(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
        )
    )

    if current_user.role == UserRole.admin:
        return resolved_service, resolved_dept, effective_service_id, None, is_empty

    if current_user.role == UserRole.agent:
        if user_id is not None and user_id != current_user.id:
            raise AppError(
                403,
                "Accès limité à vos propres données",
                "ACCESS_DENIED",
                field="user_id",
            )
        if departement_id is not None and departement_id != current_user.departement_id:
            raise AppError(
                403,
                "Accès limité à votre département de rattachement",
                "ACCESS_DENIED",
                field="departement_id",
            )
        if equipe_id is not None and equipe_id != current_user.equipe_id:
            raise AppError(
                403,
                "Accès limité à votre équipe de rattachement",
                "TEAM_ACCESS_DENIED",
                field="equipe_id",
            )
        allowed_teams = (
            {current_user.equipe_id} if current_user.equipe_id is not None else set()
        )
        return (
            resolved_service,
            resolved_dept,
            effective_service_id,
            allowed_teams,
            is_empty,
        )

    if current_user.role == UserRole.cadre:
        if user_id is not None:
            target_user = await db.get(User, user_id)
            if (
                target_user is not None
                and target_user.service_id != current_user.service_id
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="user_id",
                )
        return resolved_service, resolved_dept, effective_service_id, None, is_empty

    # UserRole.manager : périmètre strictement limité à ses équipes
    team_conds = [Team.manager_id == current_user.id]
    if current_user.equipe_id is not None:
        team_conds.append(Team.id == current_user.equipe_id)
    manager_rows = (
        await db.execute(
            select(Team, Departement)
            .join(Departement, Team.departement_id == Departement.id)
            .where(or_(*team_conds))
        )
    ).all()
    allowed_team_ids = {t.id for t, _d in manager_rows}
    allowed_dept_ids = {d.id for _t, d in manager_rows}

    if departement_id is not None and departement_id not in allowed_dept_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "ACCESS_DENIED",
            field="departement_id",
        )
    if equipe_id is not None and equipe_id not in allowed_team_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "TEAM_ACCESS_DENIED",
            field="equipe_id",
        )
    if user_id is not None:
        target_user = await db.get(User, user_id)
        if not allowed_team_ids or (
            target_user is not None and target_user.equipe_id not in allowed_team_ids
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "ACCESS_DENIED",
                field="user_id",
            )

    if not allowed_team_ids:
        return resolved_service, resolved_dept, effective_service_id, set(), True
    return (
        resolved_service,
        resolved_dept,
        effective_service_id,
        allowed_team_ids,
        is_empty,
    )


async def _build_scope_label(
    db: AsyncSession,
    *,
    resolved_service: Service | None,
    resolved_dept: Departement | None,
    equipe_id: int | None,
    poste_id: int | None,
) -> str:
    parts: list[str] = []
    if resolved_service is not None:
        parts.append(resolved_service.nom)
    if resolved_dept is not None:
        parts.append(resolved_dept.nom)
    if equipe_id is not None:
        team = await db.get(Team, equipe_id)
        if team is not None:
            parts.append(team.nom)
    if poste_id is not None:
        poste = await db.get(Poste, poste_id)
        if poste is not None:
            parts.append(poste.nom)
    return " - ".join(parts) if parts else "Tous les services"


async def _fetch_planning_grid_range(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: datetime.date,
    end_date: datetime.date,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    poste_id: int | None,
    user_id: int | None,
) -> dict[str, Any]:
    resolved_service, resolved_dept, effective_service_id, allowed_team_ids, is_empty = (
        await _enforce_strict_rbac_filters(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            user_id=user_id,
        )
    )
    scope_label = await _build_scope_label(
        db,
        resolved_service=resolved_service,
        resolved_dept=resolved_dept,
        equipe_id=equipe_id,
        poste_id=poste_id,
    )
    base_payload: dict[str, Any] = {
        "scope_label": scope_label,
        "service": (
            {"id": resolved_service.id, "code": resolved_service.code, "nom": resolved_service.nom}
            if resolved_service
            else None
        ),
        "departement": (
            {"id": resolved_dept.id, "code": resolved_dept.code, "nom": resolved_dept.nom}
            if resolved_dept
            else None
        ),
        "rows": [],
        "holidays": [],
    }
    if is_empty:
        return base_payload

    target_user_id = (
        current_user.id if current_user.role == UserRole.agent else user_id
    )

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
    if allowed_team_ids is not None:
        if not allowed_team_ids:
            return base_payload
        teams_stmt = teams_stmt.where(Team.id.in_(allowed_team_ids))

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
        return base_payload

    team_info: dict[int, tuple[Team, Departement, Service]] = {
        team.id: (team, dept, svc) for team, dept, svc in target_teams
    }
    team_ids = list(team_info.keys())

    ep_rows = (
        await db.execute(select(EquipePoste).where(EquipePoste.equipe_id.in_(team_ids)))
    ).scalars().all()
    poste_ordre_by_ep_id = {ep.id: ep.ordre for ep in ep_rows}
    poste_ordre_map = {(ep.equipe_id, ep.poste_id): ep.ordre for ep in ep_rows}
    ep_ids_by_team_poste: dict[tuple[int, int], list[int]] = {}
    for ep in ep_rows:
        ep_ids_by_team_poste.setdefault((ep.equipe_id, ep.poste_id), []).append(ep.id)

    aff_stmt = (
        select(AffectationAgentPoste, User, Poste)
        .join(User, AffectationAgentPoste.user_id == User.id)
        .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
        .where(
            AffectationAgentPoste.equipe_id.in_(team_ids),
            AffectationAgentPoste.date_debut <= end_date,
            or_(
                AffectationAgentPoste.date_fin.is_(None),
                AffectationAgentPoste.date_fin >= start_date,
            ),
            or_(User.date_depart.is_(None), User.date_depart >= start_date),
        )
    )
    assign_stmt = (
        select(Assignment, ShiftType, User, Poste)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .join(User, Assignment.user_id == User.id)
        .outerjoin(Poste, Assignment.poste_id == Poste.id)
        .where(
            Assignment.equipe_id.in_(team_ids),
            Assignment.date >= start_date,
            Assignment.date <= end_date,
        )
        .order_by(
            Assignment.date.asc(),
            Assignment.demi_journee.asc(),
            Assignment.heure_debut.asc().nulls_first(),
            Assignment.id.asc(),
        )
    )
    if target_user_id is not None:
        aff_stmt = aff_stmt.where(User.id == target_user_id)
        assign_stmt = assign_stmt.where(User.id == target_user_id)

    aff_rows = (await db.execute(aff_stmt)).all()
    assign_rows = (await db.execute(assign_stmt)).all()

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
    for assign, st, user, poste in assign_rows:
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
                "equipe_poste_id": (
                    resolved_ep_id if user.is_vacant_placeholder else None
                ),
                "poste_id": (
                    poste.id
                    if (user.is_vacant_placeholder and poste is not None)
                    else None
                ),
                "poste_nom": (
                    poste.nom
                    if (user.is_vacant_placeholder and poste is not None)
                    else None
                ),
                "assignments": [],
            }
        if rows_by_key[key]["poste_id"] is None and poste is not None:
            assign_poste_fallback[key] = (resolved_ep_id, poste.id, poste.nom)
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
                "statut": assign.statut,
            }
        )

    for key, (fb_ep_id, fb_poste_id, fb_poste_nom) in assign_poste_fallback.items():
        if rows_by_key[key]["poste_id"] is None:
            rows_by_key[key]["equipe_poste_id"] = fb_ep_id
            rows_by_key[key]["poste_id"] = fb_poste_id
            rows_by_key[key]["poste_nom"] = fb_poste_nom

    fallback_team_ids = [tid for tid in team_ids if tid not in teams_with_activity]
    if fallback_team_ids:
        fb_stmt = select(User).where(
            User.equipe_id.in_(fallback_team_ids),
            User.is_active.is_(True),
            User.is_vacant_placeholder.is_(False),
            or_(User.date_depart.is_(None), User.date_depart >= start_date),
        )
        if target_user_id is not None:
            fb_stmt = fb_stmt.where(User.id == target_user_id)
        for user in (await db.execute(fb_stmt)).scalars().all():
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

    sortable_rows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for (eq_id, _p_key, _uid), entry in rows_by_key.items():
        row_poste_id: int | None = entry["poste_id"]
        row_ep_id: int | None = entry.get("equipe_poste_id")
        if poste_id is not None and row_poste_id != poste_id:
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
        row_dict = {
            "user_id": user.id,
            "matricule": user.matricule,
            "nom": user.nom,
            "prenom": user.prenom,
            "equipe_id": team.id,
            "equipe_nom": team.nom,
            "equipe_poste_id": row_ep_id,
            "poste_id": row_poste_id,
            "poste_nom": row_poste_nom,
            "is_vacant_placeholder": user.is_vacant_placeholder,
            "assignments": entry["assignments"],
        }
        sort_key = (
            svc.nom.lower(),
            dept.ordre,
            dept.nom.lower(),
            team.ordre,
            team.nom.lower(),
            poste_ordre if poste_ordre is not None else _MISSING_POSTE_ORDER,
            (row_poste_nom or "").lower(),
            row_ep_id or 0,
            user.nom.lower(),
            user.prenom.lower(),
            user.id,
        )
        sortable_rows.append((sort_key, row_dict))

    sortable_rows.sort(key=lambda item: item[0])
    base_payload["rows"] = [row for _, row in sortable_rows]

    target_service_ids = sorted({svc.id for _t, _d, svc in target_teams})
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
    holiday_set: set[tuple[datetime.date, str]] = set()
    for jf in jf_rows:
        if jf.type == TypeJourFerie.date_annuel:
            if jf.mois is None or jf.jour is None:
                continue
            for year in range(start_date.year, end_date.year + 1):
                try:
                    occ = datetime.date(year, jf.mois, jf.jour)
                except ValueError:
                    continue
                if start_date <= occ <= end_date:
                    holiday_set.add((occ, jf.nom))
        elif jf.type == TypeJourFerie.chome_specifique:
            if jf.date is not None and start_date <= jf.date <= end_date:
                holiday_set.add((jf.date, jf.nom))

    base_payload["holidays"] = [
        {"date": d, "nom": nom}
        for d, nom in sorted(holiday_set, key=lambda item: (item[0], item[1]))
    ]
    return base_payload


async def _query_worked_assignments(
    db: AsyncSession,
    current_user: User,
    *,
    query_start: datetime.date,
    query_end: datetime.date,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    poste_id: int | None,
    user_id: int | None,
) -> tuple[str, list[tuple[Assignment, User, ShiftType, Poste | None, Team | None, PlanRoulementJournalier | None]]]:
    resolved_service, resolved_dept, effective_service_id, allowed_team_ids, is_empty = (
        await _enforce_strict_rbac_filters(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            user_id=user_id,
        )
    )
    scope_label = await _build_scope_label(
        db,
        resolved_service=resolved_service,
        resolved_dept=resolved_dept,
        equipe_id=equipe_id,
        poste_id=poste_id,
    )
    if is_empty:
        return scope_label, []

    eff_team_id = func.coalesce(Assignment.equipe_id, User.equipe_id)
    eff_dept_id = func.coalesce(User.departement_id, Team.departement_id)
    eff_svc_id = func.coalesce(User.service_id, Departement.service_id)

    stmt = (
        select(
            Assignment,
            User,
            ShiftType,
            Poste,
            Team,
            PlanRoulementJournalier,
        )
        .join(User, Assignment.user_id == User.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .outerjoin(Poste, Assignment.poste_id == Poste.id)
        .outerjoin(Team, Team.id == eff_team_id)
        .outerjoin(Departement, Departement.id == eff_dept_id)
        .outerjoin(
            PlanRoulementJournalier,
            Assignment.plan_journalier_id == PlanRoulementJournalier.id,
        )
        .where(
            Assignment.date >= query_start,
            Assignment.date <= query_end,
            Assignment.statut.notin_(
                [AssignmentStatut.annule, AssignmentStatut.absent]
            ),
            ShiftType.categorie == "travail",
            ShiftType.est_heure_repos.is_(False),
            User.is_vacant_placeholder.is_(False),
        )
    )

    if current_user.role == UserRole.agent:
        stmt = stmt.where(User.id == current_user.id)
    elif current_user.role == UserRole.manager:
        assert allowed_team_ids is not None
        if not allowed_team_ids:
            return scope_label, []
        stmt = stmt.where(eff_team_id.in_(allowed_team_ids))

    if effective_service_id is not None:
        stmt = stmt.where(eff_svc_id == effective_service_id)
    if departement_id is not None:
        stmt = stmt.where(eff_dept_id == departement_id)
    if equipe_id is not None:
        stmt = stmt.where(eff_team_id == equipe_id)
    if poste_id is not None:
        stmt = stmt.where(Assignment.poste_id == poste_id)
    if user_id is not None:
        stmt = stmt.where(User.id == user_id)

    stmt = stmt.order_by(
        Assignment.date.asc(),
        Assignment.demi_journee.asc(),
        User.nom.asc(),
        User.prenom.asc(),
        Assignment.id.asc(),
    )
    rows = (await db.execute(stmt)).all()
    return scope_label, list(rows)


def _format_assignment_hours(
    assign: Assignment,
    plan_j: PlanRoulementJournalier | None,
) -> str:
    h_start = assign.heure_debut or (plan_j.heure_debut if plan_j is not None else None)
    h_end = assign.heure_fin or (plan_j.heure_fin if plan_j is not None else None)
    if h_start is not None and h_end is not None:
        return f"{h_start.strftime('%H:%M')} - {h_end.strftime('%H:%M')}"
    a_start, a_end = shift_interval(
        assign.date, assign.demi_journee, assign.heure_debut, assign.heure_fin
    )
    return f"{a_start.strftime('%H:%M')} - {a_end.strftime('%H:%M')}"


async def _fetch_transport_rows(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: datetime.date,
    end_date: datetime.date,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    poste_id: int | None,
    user_id: int | None,
) -> tuple[str, list[dict[str, Any]]]:
    resolved_service, resolved_dept, effective_service_id, allowed_team_ids, is_empty = (
        await _enforce_strict_rbac_filters(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            user_id=user_id,
        )
    )
    scope_label = await _build_scope_label(
        db,
        resolved_service=resolved_service,
        resolved_dept=resolved_dept,
        equipe_id=equipe_id,
        poste_id=poste_id,
    )
    if is_empty:
        return scope_label, []

    eff_dept_id = func.coalesce(User.departement_id, Team.departement_id)
    tr_stmt = (
        select(Transport, User, Team, ArretNavette, Trajet)
        .join(User, Transport.user_id == User.id)
        .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
        .outerjoin(Trajet, Transport.trajet_id == Trajet.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .where(
            Transport.date >= start_date,
            Transport.date <= end_date,
            Transport.statut != TransportStatut.annule,
            User.is_vacant_placeholder.is_(False),
        )
    )
    if current_user.role == UserRole.agent:
        tr_stmt = tr_stmt.where(User.id == current_user.id)
    elif current_user.role == UserRole.manager:
        assert allowed_team_ids is not None
        if not allowed_team_ids:
            return scope_label, []
        tr_stmt = tr_stmt.where(User.equipe_id.in_(allowed_team_ids))

    if effective_service_id is not None:
        tr_stmt = tr_stmt.where(Transport.service_id == effective_service_id)
    if departement_id is not None:
        tr_stmt = tr_stmt.where(eff_dept_id == departement_id)
    if equipe_id is not None:
        tr_stmt = tr_stmt.where(User.equipe_id == equipe_id)
    if user_id is not None:
        tr_stmt = tr_stmt.where(User.id == user_id)

    tr_stmt = tr_stmt.order_by(
        Transport.date.asc(),
        Transport.type.asc(),
        User.nom.asc(),
        User.prenom.asc(),
        Transport.id.asc(),
    )
    persisted_rows = (await db.execute(tr_stmt)).all()

    if persisted_rows:
        tr_user_ids = sorted({user.id for _tr, user, _team, _arret, _trajet in persisted_rows})
        aff_poste_rows = (
            await db.execute(
                select(AffectationAgentPoste, Poste)
                .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
                .where(
                    AffectationAgentPoste.user_id.in_(tr_user_ids),
                    AffectationAgentPoste.date_debut <= end_date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= start_date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        ).all()
        postes_by_user: dict[int, list[tuple[AffectationAgentPoste, Poste]]] = {}
        for aff_p, poste_obj in aff_poste_rows:
            postes_by_user.setdefault(aff_p.user_id, []).append((aff_p, poste_obj))

        persisted_result: list[dict[str, Any]] = []
        for tr, user, team, arret, trajet in persisted_rows:
            active_poste: Poste | None = None
            for aff_p, poste_obj in postes_by_user.get(user.id, []):
                if aff_p.date_debut <= tr.date and (
                    aff_p.date_fin is None or aff_p.date_fin >= tr.date
                ):
                    active_poste = poste_obj
                    break
            if poste_id is not None and (
                active_poste is None or active_poste.id != poste_id
            ):
                continue
            persisted_result.append(
                {
                    "date": tr.date,
                    "creneau": "Aller" if tr.type == TypeTransport.aller else "Retour",
                    "agent": f"{user.nom} {user.prenom}".strip(),
                    "equipe": team.nom if team is not None else "-",
                    "poste": active_poste.nom if active_poste is not None else "-",
                    "arret_navette": arret.nom,
                    "trajet": trajet.nom if trajet is not None else None,
                    "heure": (
                        tr.heure_estimee.strftime("%H:%M")
                        if tr.heure_estimee is not None
                        else "-"
                    ),
                }
            )
        return scope_label, persisted_result

    scope_label, raw_rows = await _query_worked_assignments(
        db,
        current_user,
        query_start=start_date,
        query_end=end_date,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        poste_id=poste_id,
        user_id=user_id,
    )
    aff_arret_by_user: dict[int, list[tuple[AffectationAgentArret, ArretNavette]]] = {}
    if raw_rows:
        raw_user_ids = sorted({user.id for _assign, user, _st, _p, _t, _pj in raw_rows})
        aff_arret_rows = (
            await db.execute(
                select(AffectationAgentArret, ArretNavette)
                .join(
                    ArretNavette,
                    AffectationAgentArret.arret_navette_id == ArretNavette.id,
                )
                .where(
                    AffectationAgentArret.user_id.in_(raw_user_ids),
                    ArretNavette.actif.is_(True),
                    AffectationAgentArret.date_debut <= end_date,
                    or_(
                        AffectationAgentArret.date_fin.is_(None),
                        AffectationAgentArret.date_fin >= start_date,
                    ),
                )
                .order_by(
                    AffectationAgentArret.date_debut.desc(),
                    AffectationAgentArret.id.desc(),
                )
            )
        ).all()
        for aff_a, arret_obj in aff_arret_rows:
            aff_arret_by_user.setdefault(aff_a.user_id, []).append((aff_a, arret_obj))

    result: list[dict[str, Any]] = []
    for assign, user, _st, poste, team, plan_j in raw_rows:
        creneau = "Jour (07-19)" if assign.demi_journee.value == "07-19" else "Nuit (19-07)"
        resolved_arret_nom: str | None = None
        for aff_a, arret_obj in aff_arret_by_user.get(user.id, []):
            if aff_a.date_debut <= assign.date and (
                aff_a.date_fin is None or aff_a.date_fin >= assign.date
            ):
                resolved_arret_nom = arret_obj.nom
                break
        if resolved_arret_nom is None:
            resolved_arret_nom = getattr(user, "arret_navette", None)
        result.append(
            {
                "date": assign.date,
                "creneau": creneau,
                "agent": f"{user.nom} {user.prenom}".strip(),
                "equipe": team.nom if team is not None else "-",
                "poste": poste.nom if poste is not None else "-",
                "arret_navette": resolved_arret_nom,
                "heure": _format_assignment_hours(assign, plan_j),
            }
        )
    return scope_label, result


_MAB_STATUT_LABELS: dict[MiseABlancStatut, str] = {
    MiseABlancStatut.planifie: "Mise à blanc (Planifiée)",
    MiseABlancStatut.realise: "Mise à blanc (Réalisée)",
    MiseABlancStatut.annule: "Mise à blanc (Annulée)",
}


def _resolve_active_chambre(
    affs: list[tuple[AffectationAgentChambre, Chambre]],
    target_date: datetime.date,
    fallback: str | None = None,
) -> str | None:
    for aff_c, chambre_obj in affs:
        if aff_c.date_debut <= target_date and (
            aff_c.date_fin is None or aff_c.date_fin >= target_date
        ):
            return chambre_obj.nom
    return fallback


async def _fetch_base_vie_rows(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: datetime.date,
    end_date: datetime.date,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    poste_id: int | None,
    user_id: int | None,
) -> tuple[str, list[dict[str, Any]]]:
    resolved_service, resolved_dept, effective_service_id, allowed_team_ids, is_empty = (
        await _enforce_strict_rbac_filters(
            db,
            current_user,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            user_id=user_id,
        )
    )
    scope_label = await _build_scope_label(
        db,
        resolved_service=resolved_service,
        resolved_dept=resolved_dept,
        equipe_id=equipe_id,
        poste_id=poste_id,
    )
    if is_empty:
        return scope_label, []

    prev_day = start_date - datetime.timedelta(days=1)
    _scope_unused, raw_rows = await _query_worked_assignments(
        db,
        current_user,
        query_start=prev_day,
        query_end=end_date,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        poste_id=poste_id,
        user_id=user_id,
    )

    user_dates: dict[int, set[datetime.date]] = {}
    user_meta: dict[int, tuple[User, Team | None]] = {}
    for assign, user, _st, _poste, team, _plan_j in raw_rows:
        user_dates.setdefault(user.id, set()).add(assign.date)
        if user.id not in user_meta:
            user_meta[user.id] = (user, team)

    aff_chambre_by_user: dict[int, list[tuple[AffectationAgentChambre, Chambre]]] = {}
    if user_meta:
        aff_c_rows = (
            await db.execute(
                select(AffectationAgentChambre, Chambre)
                .join(Chambre, AffectationAgentChambre.chambre_id == Chambre.id)
                .where(
                    AffectationAgentChambre.user_id.in_(list(user_meta.keys())),
                    Chambre.actif.is_(True),
                    AffectationAgentChambre.date_debut <= end_date,
                    or_(
                        AffectationAgentChambre.date_fin.is_(None),
                        AffectationAgentChambre.date_fin >= prev_day,
                    ),
                )
                .order_by(
                    AffectationAgentChambre.date_debut.desc(),
                    AffectationAgentChambre.id.desc(),
                )
            )
        ).all()
        for aff_c, chambre_obj in aff_c_rows:
            aff_chambre_by_user.setdefault(aff_c.user_id, []).append(
                (aff_c, chambre_obj)
            )

    eff_dept_id = func.coalesce(User.departement_id, Team.departement_id)
    mab_stmt = (
        select(MiseABlanc, Chambre, User, Team)
        .join(Chambre, MiseABlanc.chambre_id == Chambre.id)
        .outerjoin(User, MiseABlanc.user_id == User.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .where(
            MiseABlanc.date >= start_date,
            MiseABlanc.date <= end_date,
            or_(User.id.is_(None), User.is_vacant_placeholder.is_(False)),
        )
    )
    if current_user.role == UserRole.agent:
        mab_stmt = mab_stmt.where(MiseABlanc.user_id == current_user.id)
    elif current_user.role == UserRole.manager:
        assert allowed_team_ids is not None
        if not allowed_team_ids:
            mab_stmt = mab_stmt.where(MiseABlanc.id == -1)
        else:
            mab_stmt = mab_stmt.where(User.equipe_id.in_(allowed_team_ids))

    if effective_service_id is not None:
        mab_stmt = mab_stmt.where(MiseABlanc.service_id == effective_service_id)
    if departement_id is not None:
        mab_stmt = mab_stmt.where(eff_dept_id == departement_id)
    if equipe_id is not None:
        mab_stmt = mab_stmt.where(User.equipe_id == equipe_id)
    if user_id is not None:
        mab_stmt = mab_stmt.where(MiseABlanc.user_id == user_id)

    mab_stmt = mab_stmt.order_by(
        MiseABlanc.date.asc(),
        Chambre.nom.asc(),
        MiseABlanc.id.asc(),
    )
    persisted_mab_raw = (await db.execute(mab_stmt)).all()

    postes_by_user: dict[int, list[tuple[AffectationAgentPoste, Poste]]] = {}
    if poste_id is not None and persisted_mab_raw:
        mab_user_ids = sorted(
            {
                user.id
                for _mab, _ch, user, _tm in persisted_mab_raw
                if user is not None
            }
        )
        if mab_user_ids:
            aff_p_rows = (
                await db.execute(
                    select(AffectationAgentPoste, Poste)
                    .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
                    .where(
                        AffectationAgentPoste.user_id.in_(mab_user_ids),
                        AffectationAgentPoste.date_debut <= end_date,
                        or_(
                            AffectationAgentPoste.date_fin.is_(None),
                            AffectationAgentPoste.date_fin >= start_date,
                        ),
                    )
                    .order_by(
                        AffectationAgentPoste.date_debut.desc(),
                        AffectationAgentPoste.id.desc(),
                    )
                )
            ).all()
            for aff_p, poste_obj in aff_p_rows:
                postes_by_user.setdefault(aff_p.user_id, []).append((aff_p, poste_obj))

    persisted_mab_rows: list[dict[str, Any]] = []
    for mab, chambre_obj, user, team in persisted_mab_raw:
        if poste_id is not None:
            if user is None:
                continue
            active_poste: Poste | None = None
            for aff_p, poste_obj in postes_by_user.get(user.id, []):
                if aff_p.date_debut <= mab.date and (
                    aff_p.date_fin is None or aff_p.date_fin >= mab.date
                ):
                    active_poste = poste_obj
                    break
            if active_poste is None or active_poste.id != poste_id:
                continue
        persisted_mab_rows.append(
            {
                "date": mab.date,
                "n_chambre": chambre_obj.nom,
                "agent": f"{user.nom} {user.prenom}".strip() if user is not None else "-",
                "equipe": team.nom if team is not None else "-",
                "statut": _MAB_STATUT_LABELS[mab.statut],
                "_sort_order": 0,
            }
        )

    rows: list[dict[str, Any]] = list(persisted_mab_rows)
    has_persisted_mabs = bool(persisted_mab_rows)

    for uid, dates_set in user_dates.items():
        user, team = user_meta[uid]
        agent_name = f"{user.nom} {user.prenom}".strip()
        equipe_name = team.nom if team is not None else "-"
        fallback_chambre = getattr(user, "n_chambre", None)
        u_chambre_affs = aff_chambre_by_user.get(uid, [])

        in_range_days = sorted(d for d in dates_set if start_date <= d <= end_date)
        for d in in_range_days:
            chambre_nom = _resolve_active_chambre(
                u_chambre_affs, d, fallback=fallback_chambre
            )
            if not has_persisted_mabs:
                eve = d - datetime.timedelta(days=1)
                if eve not in dates_set:
                    rows.append(
                        {
                            "date": eve,
                            "n_chambre": chambre_nom,
                            "agent": agent_name,
                            "equipe": equipe_name,
                            "statut": "Mise à blanc prévue",
                            "_sort_order": 0,
                        }
                    )
            rows.append(
                {
                    "date": d,
                    "n_chambre": chambre_nom,
                    "agent": agent_name,
                    "equipe": equipe_name,
                    "statut": "Présence",
                    "_sort_order": 1,
                }
            )

    rows.sort(
        key=lambda r: (
            r["date"],
            r["agent"].lower(),
            r["_sort_order"],
            (r["n_chambre"] or "").lower(),
        )
    )
    return scope_label, rows


@router.get("/pdf")
async def export_pdf(
    export_type: ExportType = Query("planning", alias="type"),
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    poste_id: int | None = Query(None),
    user_id: int | None = Query(None),
    user_ids: list[int] | None = Query(None),
    categorie: Literal["travail", "repos", "astreinte"] | None = Query(None),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exporte le planning, le transport, la base vie ou le suivi d'heures en PDF."""
    resolved_start, resolved_end = _resolve_default_dates(start_date, end_date)

    if resolved_end < resolved_start:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="end_date",
        )

    delta_days = (resolved_end - resolved_start).days
    if export_type == "planning" and delta_days > _MAX_PLANNING_EXPORT_DAYS:
        raise AppError(
            422,
            f"La période d'export planning ne peut pas dépasser {_MAX_PLANNING_EXPORT_DAYS} jours",
            "VALIDATION_ERROR",
            field="end_date",
        )
    if export_type != "planning" and delta_days > _MAX_LISTING_EXPORT_DAYS:
        raise AppError(
            422,
            f"La période ne peut pas dépasser {_MAX_LISTING_EXPORT_DAYS} jours",
            "VALIDATION_ERROR",
            field="end_date",
        )

    if export_type == "planning":
        grid_data = await _fetch_planning_grid_range(
            db,
            current_user,
            start_date=resolved_start,
            end_date=resolved_end,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            poste_id=poste_id,
            user_id=user_id,
        )
        pdf_bytes = render_planning_pdf(grid_data, resolved_start, resolved_end)
    elif export_type == "transport":
        resolved_service, resolved_dept, effective_service_id, _allowed, is_empty = (
            await _enforce_strict_rbac_filters(
                db,
                current_user,
                service_id=service_id,
                departement_id=departement_id,
                equipe_id=equipe_id,
                user_id=user_id,
            )
        )
        scope_label = await _build_scope_label(
            db,
            resolved_service=resolved_service,
            resolved_dept=resolved_dept,
            equipe_id=equipe_id,
            poste_id=poste_id,
        )
        daily_days = (
            []
            if is_empty
            else await build_daily_transport_lists(
                db,
                current_user,
                start_date=resolved_start,
                end_date=resolved_end,
                service_id=effective_service_id,
                departement_id=departement_id,
                equipe_id=equipe_id,
                poste_id=poste_id,
                user_id=user_id,
            )
        )
        if daily_days:
            pdf_bytes = render_transport_daily_pdf(
                daily_days, scope_label, resolved_start, resolved_end
            )
        else:
            scope_label, transport_rows = await _fetch_transport_rows(
                db,
                current_user,
                start_date=resolved_start,
                end_date=resolved_end,
                service_id=service_id,
                departement_id=departement_id,
                equipe_id=equipe_id,
                poste_id=poste_id,
                user_id=user_id,
            )
            pdf_bytes = render_transport_pdf(
                transport_rows, scope_label, resolved_start, resolved_end
            )
    elif export_type == "base-vie":
        scope_label, base_vie_rows = await _fetch_base_vie_rows(
            db,
            current_user,
            start_date=resolved_start,
            end_date=resolved_end,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            poste_id=poste_id,
            user_id=user_id,
        )
        pdf_bytes = render_base_vie_pdf(
            base_vie_rows, scope_label, resolved_start, resolved_end
        )
    else:
        suivi_data = await compute_suivi_heures(
            db=db,
            current_user=current_user,
            start_date=resolved_start,
            end_date=resolved_end,
            service_id=service_id,
            departement_id=departement_id,
            equipe_id=equipe_id,
            user_id=user_id,
            user_ids=user_ids,
            categorie=categorie,
        )
        pdf_bytes = render_suivi_pdf(suivi_data)

    filename = (
        f"planning_{export_type}_{resolved_start.isoformat()}_{resolved_end.isoformat()}.pdf"
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/json")
async def export_json(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exporte l'intégralité des données métier en JSON sécurisé (admin uniquement)."""
    dump = await build_json_dump(db, current_user)
    filename = f"planning_pe_export_{dump.exported_at.date().isoformat()}.json"
    return Response(
        content=dump.model_dump_json(indent=2),
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post("/json/import", response_model=JsonImportOut)
async def import_json(
    payload: JsonExportDump,
    mode: Literal["merge", "replace"] = Query("merge"),
    dry_run: bool = Query(False),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> JsonImportOut:
    """Importe un dump JSON en mode merge ou replace (admin uniquement)."""
    return await import_json_dump(
        db,
        payload,
        current_user,
        mode=mode,
        dry_run=dry_run,
    )
