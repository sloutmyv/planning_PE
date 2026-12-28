"""Endpoints API d'édition unitaire et en masse des affectations (/api/v1/assignments)."""
import datetime
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User, UserRole
from app.schemas.assignment import (
    AssignmentBulkCreateOut,
    AssignmentBulkCreateRequest,
    AssignmentCheckOut,
    AssignmentCheckRequest,
    AssignmentConflictOut,
    AssignmentCreateRequest,
    AssignmentUpdateRequest,
)
from app.schemas.planning import AssignmentOut
from app.services.planning_generator import map_plan_journalier_to_demi_journee
from app.services.planning_rules import check_assignment_conflicts, shift_interval
from app.services.time_utils import (
    compute_assignment_work_and_pause_minutes,
    slice_interval_to_half_days,
)

router = APIRouter(tags=["assignments"])


async def require_assignment_write_access(
    db: AsyncSession,
    current_user: User,
    target_user_id: int,
    equipe_id: int | None,
    target_date: datetime.date,
) -> tuple[User, int | None, int | None]:
    """Résout le périmètre équipe/service de l'agent et vérifie le droit d'écriture."""
    target_user = await db.get(User, target_user_id)
    if target_user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")

    team: Team | None = None
    resolved_equipe_id: int | None = None
    resolved_service_id: int | None = None

    if equipe_id is not None:
        row = (
            await db.execute(
                select(Team, Departement)
                .join(Departement, Team.departement_id == Departement.id)
                .where(Team.id == equipe_id)
            )
        ).one_or_none()
        if row is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
        team, dept = row
        resolved_equipe_id = team.id
        resolved_service_id = dept.service_id
    else:
        aff_row = (
            await db.execute(
                select(AffectationAgentPoste, Team, Departement)
                .join(Team, AffectationAgentPoste.equipe_id == Team.id)
                .join(Departement, Team.departement_id == Departement.id)
                .where(
                    AffectationAgentPoste.user_id == target_user_id,
                    AffectationAgentPoste.date_debut <= target_date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= target_date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        ).first()
        if aff_row is not None:
            _aff, team, dept = aff_row
            resolved_equipe_id = team.id
            resolved_service_id = dept.service_id
        elif target_user.equipe_id is not None:
            row = (
                await db.execute(
                    select(Team, Departement)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(Team.id == target_user.equipe_id)
                )
            ).one_or_none()
            if row is not None:
                team, dept = row
                resolved_equipe_id = team.id
                resolved_service_id = dept.service_id
            else:
                resolved_service_id = target_user.service_id
        else:
            resolved_service_id = target_user.service_id

    if current_user.role == UserRole.admin:
        return target_user, resolved_equipe_id, resolved_service_id
    if current_user.role == UserRole.cadre:
        if (
            current_user.service_id is not None
            and current_user.service_id == resolved_service_id
        ):
            return target_user, resolved_equipe_id, resolved_service_id
        raise AppError(
            403,
            "Accès limité à votre service de rattachement",
            "SERVICE_ACCESS_DENIED",
        )
    if current_user.role == UserRole.manager:
        if (
            resolved_equipe_id is not None
            and team is not None
            and (
                current_user.equipe_id == resolved_equipe_id
                or team.manager_id == current_user.id
            )
        ):
            return target_user, resolved_equipe_id, resolved_service_id
        raise AppError(
            403,
            "Accès limité à votre équipe",
            "TEAM_ACCESS_DENIED",
        )
    raise AppError(
        403,
        "Vous n'avez pas les droits d'écriture sur le planning",
        "PLANNING_WRITE_DENIED",
    )


def _assignment_select():
    return (
        select(
            Assignment,
            User.matricule,
            User.nom,
            User.prenom,
            Team.nom,
            Poste.nom,
            ShiftType.code,
            ShiftType.nom,
            ShiftType.couleur,
            ShiftType.categorie,
            ShiftType.est_heure_repos,
            PlanRoulementJournalier,
            User.is_vacant_placeholder,
        )
        .join(User, Assignment.user_id == User.id)
        .outerjoin(Team, Assignment.equipe_id == Team.id)
        .outerjoin(Poste, Assignment.poste_id == Poste.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .outerjoin(
            PlanRoulementJournalier,
            Assignment.plan_journalier_id == PlanRoulementJournalier.id,
        )
    )


def _normalize_description(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _build_assignment_out(
    row: Any,
    *,
    cell_assignments: list[AssignmentOut] | None = None,
    affected_assignments: list[AssignmentOut] | None = None,
) -> AssignmentOut:
    (
        assign,
        user_matricule,
        user_nom,
        user_prenom,
        equipe_nom,
        poste_nom,
        st_code,
        st_nom,
        st_couleur,
        st_categorie,
        st_est_heure_repos,
        plan_j,
        _user_is_vacant,
    ) = row
    work_min, pause_min = compute_assignment_work_and_pause_minutes(
        assign.date,
        assign.demi_journee,
        assign.heure_debut,
        assign.heure_fin,
        plan_j,
        est_heure_repos=(st_categorie != "travail" or st_est_heure_repos),
    )
    return AssignmentOut(
        id=assign.id,
        user_id=assign.user_id,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        equipe_id=assign.equipe_id,
        equipe_nom=equipe_nom,
        equipe_poste_id=assign.equipe_poste_id,
        poste_id=assign.poste_id,
        poste_nom=poste_nom,
        date=assign.date,
        demi_journee=assign.demi_journee,
        type_horaire_id=assign.type_horaire_id,
        type_horaire_code=st_code,
        type_horaire_nom=st_nom,
        type_horaire_couleur=st_couleur,
        categorie=st_categorie,
        est_heure_repos=st_est_heure_repos,
        plan_journalier_id=assign.plan_journalier_id,
        custom_group_id=assign.custom_group_id,
        heure_debut=assign.heure_debut,
        heure_fin=assign.heure_fin,
        duree_travail_minutes=work_min,
        duree_pause_minutes=pause_min,
        statut=assign.statut,
        is_manual=assign.is_manual,
        description=assign.description,
        override_reason=assign.override_reason,
        created_at=assign.created_at,
        updated_at=assign.updated_at,
        cell_assignments=cell_assignments,
        affected_assignments=affected_assignments,
    )


def _assignment_sort_key(a: AssignmentOut) -> tuple[Any, ...]:
    return (
        a.date,
        a.demi_journee.value,
        a.heure_debut is not None,
        a.heure_debut or datetime.time.min,
        a.id,
    )


def _vacant_scope_filters(
    is_vacant: bool,
    equipe_id: int | None,
    poste_id: int | None,
    equipe_poste_id: int | None = None,
) -> list[Any]:
    if not is_vacant:
        return []
    if equipe_poste_id is not None:
        return [
            Assignment.equipe_id == equipe_id,
            Assignment.equipe_poste_id == equipe_poste_id,
        ]
    return [
        Assignment.equipe_id == equipe_id,
        Assignment.poste_id == poste_id,
    ]


async def _load_cell_assignments(
    db: AsyncSession,
    user_id: int,
    target_date: datetime.date,
    demi_journee: DemiJournee,
    *,
    is_vacant: bool = False,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    equipe_poste_id: int | None = None,
) -> list[AssignmentOut]:
    filters = [
        Assignment.user_id == user_id,
        Assignment.date == target_date,
        Assignment.demi_journee == demi_journee,
        *_vacant_scope_filters(is_vacant, equipe_id, poste_id, equipe_poste_id),
    ]
    rows = (
        await db.execute(
            _assignment_select()
            .where(*filters)
            .order_by(Assignment.heure_debut.asc().nulls_first(), Assignment.id.asc())
        )
    ).all()
    items = [_build_assignment_out(row, cell_assignments=None) for row in rows]
    items.sort(key=_assignment_sort_key)
    return items


async def _load_affected_assignments(
    db: AsyncSession,
    user_id: int,
    cells: list[tuple[datetime.date, DemiJournee]],
    *,
    is_vacant: bool = False,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    equipe_poste_id: int | None = None,
) -> list[AssignmentOut]:
    unique_cells = list(dict.fromkeys(cells))
    if not unique_cells:
        return []
    filters = [
        Assignment.user_id == user_id,
        or_(
            *[
                and_(
                    Assignment.date == cell_date,
                    Assignment.demi_journee == cell_dj,
                )
                for cell_date, cell_dj in unique_cells
            ]
        ),
        *_vacant_scope_filters(is_vacant, equipe_id, poste_id, equipe_poste_id),
    ]
    rows = (await db.execute(_assignment_select().where(*filters))).all()
    items = [_build_assignment_out(row, cell_assignments=None) for row in rows]
    items.sort(key=_assignment_sort_key)
    return items


async def _serialize_assignment(
    db: AsyncSession,
    assignment_id: int,
    *,
    include_cell: bool = True,
    affected_cells: list[tuple[datetime.date, DemiJournee]] | None = None,
) -> AssignmentOut:
    row = (
        await db.execute(_assignment_select().where(Assignment.id == assignment_id))
    ).one()
    assign = row[0]
    user_is_vacant = bool(row[-1])
    cell_items: list[AssignmentOut] | None = None
    if include_cell:
        cell_items = await _load_cell_assignments(
            db,
            assign.user_id,
            assign.date,
            assign.demi_journee,
            is_vacant=user_is_vacant,
            equipe_id=assign.equipe_id,
            poste_id=assign.poste_id,
            equipe_poste_id=assign.equipe_poste_id,
        )
    affected_items: list[AssignmentOut] | None = None
    if affected_cells is not None:
        affected_items = await _load_affected_assignments(
            db,
            assign.user_id,
            affected_cells,
            is_vacant=user_is_vacant,
            equipe_id=assign.equipe_id,
            poste_id=assign.poste_id,
            equipe_poste_id=assign.equipe_poste_id,
        )
    return _build_assignment_out(
        row,
        cell_assignments=cell_items,
        affected_assignments=affected_items,
    )


def _trim_overlapping_rows(
    db: AsyncSession,
    rows: list[Assignment],
    *,
    cand_start: datetime.datetime,
    cand_end: datetime.datetime,
    current_user: User,
) -> tuple[list[Assignment], bool]:
    """Rogne/découpe les créneaux existants chevauchant [cand_start, cand_end).

    Retourne (créneaux_entièrement_couverts, au_moins_un_autre_modifié_ou_créé).
    """
    covered_rows: list[Assignment] = []
    modified_or_created_other = False

    for existing in rows:
        ex_start, ex_end = shift_interval(
            existing.date,
            existing.demi_journee,
            existing.heure_debut,
            existing.heure_fin,
        )
        if not (ex_start < cand_end and cand_start < ex_end):
            continue

        if cand_start <= ex_start and ex_end <= cand_end:
            covered_rows.append(existing)
        elif ex_start < cand_start and cand_end < ex_end:
            existing.heure_debut = ex_start.time()
            existing.heure_fin = cand_start.time()
            existing.is_manual = True
            existing.updated_by = current_user.id

            back_segment = Assignment(
                user_id=existing.user_id,
                equipe_id=existing.equipe_id,
                equipe_poste_id=existing.equipe_poste_id,
                poste_id=existing.poste_id,
                date=existing.date,
                demi_journee=existing.demi_journee,
                type_horaire_id=existing.type_horaire_id,
                plan_journalier_id=existing.plan_journalier_id,
                custom_group_id=existing.custom_group_id,
                heure_debut=cand_end.time(),
                heure_fin=ex_end.time(),
                statut=existing.statut,
                is_manual=True,
                description=existing.description,
                created_by=current_user.id,
            )
            db.add(back_segment)
            modified_or_created_other = True
        elif ex_start < cand_start < ex_end <= cand_end:
            existing.heure_debut = ex_start.time()
            existing.heure_fin = cand_start.time()
            existing.is_manual = True
            existing.updated_by = current_user.id
            modified_or_created_other = True
        elif cand_start <= ex_start < cand_end < ex_end:
            existing.heure_debut = cand_end.time()
            existing.heure_fin = ex_end.time()
            existing.is_manual = True
            existing.updated_by = current_user.id
            modified_or_created_other = True

    return covered_rows, modified_or_created_other


async def _apply_slot_split(
    db: AsyncSession,
    existing_rows: list[Assignment],
    *,
    cand_start: datetime.datetime,
    cand_end: datetime.datetime,
    new_data: dict[str, Any],
    current_user: User,
    override_by: int | None,
    override_reason: str | None,
) -> tuple[Assignment, bool]:
    """Insère un créneau en rognant/découpant les créneaux existants chevauchants.

    Retourne (affectation_cible, updated_in_place).
    """
    covered_rows, modified_or_created_other = _trim_overlapping_rows(
        db,
        existing_rows,
        cand_start=cand_start,
        cand_end=cand_end,
        current_user=current_user,
    )

    if len(covered_rows) == 1 and not modified_or_created_other:
        existing = covered_rows[0]
        if "plan_journalier_id" in new_data:
            existing.plan_journalier_id = new_data["plan_journalier_id"]
        elif existing.type_horaire_id != new_data["type_horaire_id"]:
            existing.plan_journalier_id = None
        if "custom_group_id" in new_data:
            existing.custom_group_id = new_data["custom_group_id"]
        if "description" in new_data:
            existing.description = new_data["description"]
        if new_data.get("equipe_id") is not None and (
            new_data.get("overwrite_equipe") or existing.equipe_id is None
        ):
            existing.equipe_id = new_data["equipe_id"]
        if new_data.get("equipe_poste_id") is not None and (
            new_data.get("overwrite_poste") or existing.equipe_poste_id is None
        ):
            existing.equipe_poste_id = new_data["equipe_poste_id"]
        if new_data.get("poste_id") is not None and (
            new_data.get("overwrite_poste") or existing.poste_id is None
        ):
            existing.poste_id = new_data["poste_id"]
        existing.type_horaire_id = new_data["type_horaire_id"]
        existing.heure_debut = new_data["heure_debut"]
        existing.heure_fin = new_data["heure_fin"]
        existing.statut = new_data["statut"]
        existing.is_manual = True
        existing.override_reason = override_reason
        existing.override_by = override_by
        existing.updated_by = current_user.id
        await db.flush()
        return existing, True

    for covered in covered_rows:
        await db.delete(covered)
    if covered_rows:
        await db.flush()

    created = Assignment(
        user_id=new_data["user_id"],
        equipe_id=new_data["equipe_id"],
        equipe_poste_id=new_data.get("equipe_poste_id"),
        poste_id=new_data["poste_id"],
        date=new_data["date"],
        demi_journee=new_data["demi_journee"],
        type_horaire_id=new_data["type_horaire_id"],
        plan_journalier_id=new_data.get("plan_journalier_id"),
        custom_group_id=new_data.get("custom_group_id"),
        heure_debut=new_data["heure_debut"],
        heure_fin=new_data["heure_fin"],
        statut=new_data["statut"],
        is_manual=True,
        description=new_data.get("description"),
        override_reason=override_reason,
        override_by=override_by,
        created_by=current_user.id,
    )
    db.add(created)
    await db.flush()
    return created, False


def _resolve_override(
    conflicts: list[dict[str, Any]],
    override: bool,
    override_reason: str | None,
    current_user_id: int,
) -> tuple[str | None, int | None]:
    """Valide le forçage en cas de conflit et retourne (override_reason, override_by)."""
    if not conflicts:
        return None, None
    if not override:
        raise AppError(
            409,
            conflicts[0]["detail"],
            conflicts[0]["code"],
            context={"override_possible": True, "conflicts": conflicts},
        )
    cleaned_reason = (override_reason or "").strip()
    if not cleaned_reason:
        raise AppError(
            422,
            "Une justification est obligatoire pour forcer cette affectation",
            "OVERRIDE_REASON_REQUIRED",
            field="override_reason",
        )
    return cleaned_reason, current_user_id


async def _load_cell_rows(
    db: AsyncSession,
    user_id: int,
    target_date: datetime.date,
    demi_journee: DemiJournee,
    *,
    exclude_id: int | None = None,
    is_vacant: bool = False,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    equipe_poste_id: int | None = None,
    only_hs: bool = False,
) -> list[Assignment]:
    filters: list[Any] = [
        Assignment.user_id == user_id,
        Assignment.date == target_date,
        Assignment.demi_journee == demi_journee,
        *_vacant_scope_filters(is_vacant, equipe_id, poste_id, equipe_poste_id),
    ]
    if exclude_id is not None:
        filters.append(Assignment.id != exclude_id)
    stmt = select(Assignment)
    if only_hs:
        stmt = stmt.join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        filters.append(func.upper(ShiftType.code) == "HS")
    return list(
        (
            await db.execute(
                stmt.where(*filters).order_by(
                    Assignment.heure_debut.asc().nulls_first(), Assignment.id.asc()
                )
            )
        )
        .scalars()
        .all()
    )


def _resolve_day_aff(
    aff_rows: list[AffectationAgentPoste],
    target_day: datetime.date,
    default_equipe_id: int | None,
) -> tuple[int | None, int | None, int | None]:
    for aff in aff_rows:
        if aff.date_debut <= target_day and (
            aff.date_fin is None or aff.date_fin >= target_day
        ):
            return aff.equipe_id, aff.equipe_poste_id, aff.poste_id
    return default_equipe_id, None, None


async def _get_plan_journalier_or_404(
    db: AsyncSession, plan_journalier_id: int
) -> PlanRoulementJournalier:
    pj = await db.get(PlanRoulementJournalier, plan_journalier_id)
    if pj is None:
        raise AppError(
            404,
            "Roulement journalier introuvable",
            "NOT_FOUND",
            field="plan_journalier_id",
        )
    return pj


@router.post("/check", response_model=AssignmentCheckOut)
async def check_assignment(
    payload: AssignmentCheckRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentCheckOut:
    """Pré-vérifie les conflits d'un créneau avant enregistrement."""
    equipe_id: int | None = None
    poste_id: int | None = None
    equipe_poste_id: int | None = None
    if payload.assignment_id is not None:
        existing_ref = await db.get(Assignment, payload.assignment_id)
        if existing_ref is not None and existing_ref.user_id == payload.user_id:
            equipe_id = existing_ref.equipe_id
            poste_id = existing_ref.poste_id
            equipe_poste_id = existing_ref.equipe_poste_id

    target_user, resolved_equipe_id, _ = await require_assignment_write_access(
        db, current_user, payload.user_id, equipe_id, payload.date
    )

    shift_type = await db.get(ShiftType, payload.type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )

    conflicts = await check_assignment_conflicts(
        db,
        user_id=payload.user_id,
        target_date=payload.date,
        demi_journee=payload.demi_journee,
        type_horaire_code=shift_type.code,
        statut=payload.statut,
        heure_debut=payload.heure_debut,
        heure_fin=payload.heure_fin,
        exclude_assignment_id=payload.assignment_id,
        replace_mode=payload.replace_mode,
        est_heure_repos=shift_type.est_heure_repos,
        categorie=shift_type.categorie,
        is_vacant=target_user.is_vacant_placeholder,
        equipe_id=resolved_equipe_id,
        poste_id=poste_id,
        equipe_poste_id=equipe_poste_id,
    )
    return AssignmentCheckOut(
        has_conflicts=bool(conflicts),
        conflicts=[AssignmentConflictOut(**c) for c in conflicts],
    )


@router.post("/bulk", response_model=AssignmentBulkCreateOut)
async def bulk_create_assignments(
    payload: AssignmentBulkCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentBulkCreateOut:
    """Crée en masse des affectations sur une période [date_debut, date_fin] en une transaction."""
    target_user, _resolved_eq, _resolved_svc = await require_assignment_write_access(
        db, current_user, payload.user_id, None, payload.date_debut
    )

    pj: PlanRoulementJournalier | None = None
    pj_dj: DemiJournee | None = None
    if payload.plan_journalier_id is not None:
        pj = await _get_plan_journalier_or_404(db, payload.plan_journalier_id)
        eff_type_horaire_id = pj.type_horaire_id
        pj_dj = map_plan_journalier_to_demi_journee(pj.heure_debut, pj.heure_fin)
        eff_plan_journalier_id: int | None = pj.id
        eff_description: str | None = None
    else:
        assert payload.type_horaire_id is not None
        eff_type_horaire_id = payload.type_horaire_id
        eff_plan_journalier_id = None
        eff_description = _normalize_description(payload.description)

    shift_type = await db.get(ShiftType, eff_type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )
    is_hs = shift_type.code.upper() == "HS"

    continuous_slices: list[
        tuple[datetime.date, DemiJournee, datetime.time, datetime.time]
    ] = []
    bulk_custom_group_id: str | None = None
    if pj is not None:
        min_query_date = payload.date_debut
        max_query_date = payload.date_fin
    elif payload.mode == "continuous":
        start_dt = datetime.datetime.combine(
            payload.date_debut, payload.heure_debut or datetime.time(7, 0)
        )
        end_dt = datetime.datetime.combine(
            payload.date_fin, payload.heure_fin or datetime.time(19, 0)
        )
        if end_dt <= start_dt:
            raise AppError(
                422,
                "La date et l'heure de fin doivent être postérieures au début",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        if (end_dt - start_dt).days > 366:
            raise AppError(
                422,
                "La période ne peut pas dépasser 366 jours",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        continuous_slices = slice_interval_to_half_days(start_dt, end_dt)
        if len(continuous_slices) >= 2:
            bulk_custom_group_id = str(uuid.uuid4())
        min_query_date = min(s[0] for s in continuous_slices)
        max_query_date = max(s[0] for s in continuous_slices)
    else:
        min_query_date = payload.date_debut - datetime.timedelta(days=1)
        max_query_date = payload.date_fin + datetime.timedelta(days=1)

    aff_rows = list(
        (
            await db.execute(
                select(AffectationAgentPoste)
                .where(
                    AffectationAgentPoste.user_id == payload.user_id,
                    AffectationAgentPoste.date_debut <= max_query_date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= min_query_date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        )
        .scalars()
        .all()
    )

    if current_user.role == UserRole.manager:
        checked_equipes: set[int] = set()
        for aff in aff_rows:
            if aff.equipe_id not in checked_equipes:
                await require_assignment_write_access(
                    db,
                    current_user,
                    payload.user_id,
                    aff.equipe_id,
                    max(aff.date_debut, payload.date_debut),
                )
                checked_equipes.add(aff.equipe_id)

    existing_stmt = (
        select(Assignment, ShiftType.code)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .where(
            Assignment.user_id == payload.user_id,
            Assignment.date >= min_query_date,
            Assignment.date <= max_query_date,
        )
    )
    if pj is not None and pj_dj is not None:
        existing_stmt = existing_stmt.where(Assignment.demi_journee == pj_dj)
    elif (
        payload.mode == "per_day"
        and payload.heure_debut is None
        and payload.heure_fin is None
    ):
        existing_stmt = existing_stmt.where(
            Assignment.demi_journee.in_(payload.demi_journees)
        )
    existing_all = (
        await db.execute(
            existing_stmt.order_by(
                Assignment.date.asc(),
                Assignment.demi_journee.asc(),
                Assignment.heure_debut.asc().nulls_first(),
                Assignment.id.asc(),
            )
        )
    ).all()
    existing_by_cell: dict[
        tuple[datetime.date, DemiJournee, int | None, int | None],
        list[Assignment],
    ] = {}
    for row, row_st_code in existing_all:
        if is_hs and row_st_code.upper() != "HS":
            continue
        vac_slot = row.equipe_poste_id if row.equipe_poste_id is not None else row.poste_id
        cell_key = (
            row.date,
            row.demi_journee,
            row.equipe_id if target_user.is_vacant_placeholder else None,
            vac_slot if target_user.is_vacant_placeholder else None,
        )
        existing_by_cell.setdefault(cell_key, []).append(row)

    created_count = 0
    updated_count = 0
    skipped_count = 0
    affected_objs: list[Assignment] = []

    async def _process_bulk_slice(
        seg_date: datetime.date,
        seg_dj: DemiJournee,
        seg_start_t: datetime.time | None,
        seg_end_t: datetime.time | None,
    ) -> None:
        nonlocal created_count, updated_count, skipped_count
        day_equipe_id, day_ep_id, day_poste_id = _resolve_day_aff(
            aff_rows, seg_date, target_user.equipe_id
        )
        vac_slot = day_ep_id if day_ep_id is not None else day_poste_id
        cell_key = (
            seg_date,
            seg_dj,
            day_equipe_id if target_user.is_vacant_placeholder else None,
            vac_slot if target_user.is_vacant_placeholder else None,
        )
        cell_rows = existing_by_cell.get(cell_key, [])
        cand_start, cand_end = shift_interval(seg_date, seg_dj, seg_start_t, seg_end_t)
        has_overlap = any(
            ex_start < cand_end and cand_start < ex_end
            for ex_start, ex_end in (
                shift_interval(r.date, r.demi_journee, r.heure_debut, r.heure_fin)
                for r in cell_rows
            )
        )
        if has_overlap and not payload.ecraser_existants:
            skipped_count += 1
            return

        target_obj, updated_in_place = await _apply_slot_split(
            db,
            cell_rows,
            cand_start=cand_start,
            cand_end=cand_end,
            new_data={
                "user_id": payload.user_id,
                "equipe_id": day_equipe_id,
                "equipe_poste_id": day_ep_id,
                "poste_id": day_poste_id,
                "date": seg_date,
                "demi_journee": seg_dj,
                "type_horaire_id": eff_type_horaire_id,
                "plan_journalier_id": eff_plan_journalier_id,
                "custom_group_id": bulk_custom_group_id,
                "heure_debut": seg_start_t,
                "heure_fin": seg_end_t,
                "statut": AssignmentStatut.planifie,
                "description": eff_description,
                "overwrite_equipe": False,
                "overwrite_poste": False,
            },
            current_user=current_user,
            override_by=None,
            override_reason=None,
        )
        if updated_in_place:
            updated_count += 1
        else:
            created_count += 1
            existing_by_cell[cell_key] = await _load_cell_rows(
                db,
                payload.user_id,
                seg_date,
                seg_dj,
                is_vacant=target_user.is_vacant_placeholder,
                equipe_id=day_equipe_id,
                poste_id=day_poste_id,
                equipe_poste_id=day_ep_id,
                only_hs=is_hs,
            )
        affected_objs.append(target_obj)

    if pj is not None and pj_dj is not None:
        current_day = payload.date_debut
        while current_day <= payload.date_fin:
            await _process_bulk_slice(current_day, pj_dj, pj.heure_debut, pj.heure_fin)
            current_day += datetime.timedelta(days=1)
    elif payload.mode == "continuous":
        for seg_date, seg_dj, seg_start_t, seg_end_t in continuous_slices:
            await _process_bulk_slice(seg_date, seg_dj, seg_start_t, seg_end_t)
    else:
        current_day = payload.date_debut
        while current_day <= payload.date_fin:
            for dj in payload.demi_journees:
                if payload.heure_debut is None and payload.heure_fin is None:
                    await _process_bulk_slice(current_day, dj, None, None)
                else:
                    cand_start, cand_end = shift_interval(
                        current_day, dj, payload.heure_debut, payload.heure_fin
                    )
                    day_slices = slice_interval_to_half_days(cand_start, cand_end)
                    if (
                        len(day_slices) == 1
                        and (day_slices[0][0], day_slices[0][1]) == (current_day, dj)
                    ):
                        await _process_bulk_slice(
                            current_day, dj, payload.heure_debut, payload.heure_fin
                        )
                    else:
                        for seg_date, seg_dj, seg_start_t, seg_end_t in day_slices:
                            await _process_bulk_slice(
                                seg_date, seg_dj, seg_start_t, seg_end_t
                            )
            current_day += datetime.timedelta(days=1)

    await db.commit()

    serialized_assignments: list[AssignmentOut] = []
    if affected_objs:
        affected_ids = [obj.id for obj in affected_objs]
        rows = (
            await db.execute(
                _assignment_select()
                .where(Assignment.id.in_(affected_ids))
                .order_by(
                    Assignment.date.asc(),
                    Assignment.demi_journee.asc(),
                    Assignment.heure_debut.asc().nulls_first(),
                    Assignment.id.asc(),
                )
            )
        ).all()
        serialized_assignments = [
            _build_assignment_out(row, cell_assignments=None) for row in rows
        ]
        serialized_assignments.sort(key=_assignment_sort_key)

    return AssignmentBulkCreateOut(
        created=created_count,
        updated=updated_count,
        skipped=skipped_count,
        assignments=serialized_assignments,
    )


@router.post("", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
async def upsert_assignment(
    payload: AssignmentCreateRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentOut:
    """Crée ou met à jour manuellement un ou plusieurs créneaux (multi-jours / fractionnement)."""
    target_user, resolved_equipe_id, _resolved_service_id = (
        await require_assignment_write_access(
            db, current_user, payload.user_id, payload.equipe_id, payload.date
        )
    )
    is_vacant = target_user.is_vacant_placeholder

    resolved_poste_id = payload.poste_id
    resolved_ep_id = payload.equipe_poste_id
    if resolved_ep_id is not None:
        ep_obj = await db.get(EquipePoste, resolved_ep_id)
        if ep_obj is None:
            raise AppError(
                404,
                "Instance de poste introuvable",
                "NOT_FOUND",
                field="equipe_poste_id",
            )
        if resolved_equipe_id is not None and ep_obj.equipe_id != resolved_equipe_id:
            raise AppError(
                422,
                "L'instance de poste n'appartient pas à cette équipe",
                "VALIDATION_ERROR",
                field="equipe_poste_id",
            )
        if resolved_poste_id is None:
            resolved_poste_id = ep_obj.poste_id
    elif resolved_poste_id is not None:
        poste = await db.get(Poste, resolved_poste_id)
        if poste is None:
            raise AppError(404, "Poste introuvable", "NOT_FOUND", field="poste_id")
        if resolved_equipe_id is not None:
            matching_eps = (
                await db.execute(
                    select(EquipePoste.id).where(
                        EquipePoste.equipe_id == resolved_equipe_id,
                        EquipePoste.poste_id == resolved_poste_id,
                    )
                )
            ).scalars().all()
            if len(matching_eps) == 1:
                resolved_ep_id = matching_eps[0]
    elif not is_vacant:
        active_aff = (
            await db.execute(
                select(AffectationAgentPoste)
                .where(
                    AffectationAgentPoste.user_id == payload.user_id,
                    AffectationAgentPoste.date_debut <= payload.date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= payload.date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if active_aff is not None:
            resolved_ep_id = active_aff.equipe_poste_id
            resolved_poste_id = active_aff.poste_id

    pj: PlanRoulementJournalier | None = None
    if payload.plan_journalier_id is not None:
        pj = await _get_plan_journalier_or_404(db, payload.plan_journalier_id)
        eff_type_horaire_id = pj.type_horaire_id
        eff_demi_journee = map_plan_journalier_to_demi_journee(
            pj.heure_debut, pj.heure_fin
        )
        eff_plan_journalier_id: int | None = pj.id
        eff_custom_group_id: str | None = None
        eff_description: str | None = None
    else:
        assert payload.type_horaire_id is not None
        assert payload.demi_journee is not None
        eff_type_horaire_id = payload.type_horaire_id
        eff_demi_journee = payload.demi_journee
        eff_plan_journalier_id = None
        eff_description = _normalize_description(payload.description)

    shift_type = await db.get(ShiftType, eff_type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )
    is_hs = shift_type.code.upper() == "HS"

    slices: list[tuple[datetime.date, DemiJournee, datetime.time, datetime.time]]
    if pj is not None:
        end_day = payload.date_fin if payload.date_fin is not None else payload.date
        slices = []
        cur_day = payload.date
        while cur_day <= end_day:
            slices.append((cur_day, eff_demi_journee, pj.heure_debut, pj.heure_fin))
            cur_day += datetime.timedelta(days=1)
        single_same_cell = False
        use_exact_pj_hours = True
    else:
        if payload.date_fin is not None:
            start_t = payload.heure_debut or (
                datetime.time(7, 0)
                if eff_demi_journee == DemiJournee.jour
                else datetime.time(19, 0)
            )
            end_t = payload.heure_fin or (
                datetime.time(19, 0)
                if eff_demi_journee == DemiJournee.jour
                else datetime.time(7, 0)
            )
            start_dt = datetime.datetime.combine(payload.date, start_t)
            end_dt = datetime.datetime.combine(payload.date_fin, end_t)
            if end_dt <= start_dt:
                raise AppError(
                    422,
                    "La date et l'heure de fin doivent être postérieures au début",
                    "VALIDATION_ERROR",
                    field="date_fin",
                )
            if (end_dt - start_dt).days > 366:
                raise AppError(
                    422,
                    "La période ne peut pas dépasser 366 jours",
                    "VALIDATION_ERROR",
                    field="date_fin",
                )
        else:
            start_dt, end_dt = shift_interval(
                payload.date, eff_demi_journee, payload.heure_debut, payload.heure_fin
            )

        slices = slice_interval_to_half_days(start_dt, end_dt)
        eff_custom_group_id = str(uuid.uuid4()) if len(slices) >= 2 else None
        single_same_cell = (
            len(slices) == 1
            and payload.date_fin is None
            and (slices[0][0], slices[0][1]) == (payload.date, eff_demi_journee)
        )
        use_exact_pj_hours = False

    replace_mode: Literal["auto", "add", "replace"] = (
        "replace" if (payload.replace_existing and not is_hs) else "auto"
    )

    first_target_id: int | None = None
    first_updated_in_place = False
    touched_cells: list[tuple[datetime.date, DemiJournee]] = []

    async with db.begin_nested():
        for idx, (seg_date, seg_dj, seg_start_t, seg_end_t) in enumerate(slices):
            if use_exact_pj_hours:
                stored_start: datetime.time | None = seg_start_t
                stored_end: datetime.time | None = seg_end_t
            else:
                stored_start = payload.heure_debut if single_same_cell else seg_start_t
                stored_end = payload.heure_fin if single_same_cell else seg_end_t

            if payload.check_conflicts:
                conflicts = await check_assignment_conflicts(
                    db,
                    user_id=payload.user_id,
                    target_date=seg_date,
                    demi_journee=seg_dj,
                    type_horaire_code=shift_type.code,
                    statut=payload.statut,
                    heure_debut=stored_start,
                    heure_fin=stored_end,
                    replace_mode=replace_mode,
                    est_heure_repos=shift_type.est_heure_repos,
                    categorie=shift_type.categorie,
                    is_vacant=is_vacant,
                    equipe_id=resolved_equipe_id,
                    poste_id=resolved_poste_id,
                    equipe_poste_id=resolved_ep_id,
                )
                override_reason, override_by = _resolve_override(
                    conflicts, payload.override, payload.override_reason, current_user.id
                )
            else:
                override_reason, override_by = None, None

            existing_rows = await _load_cell_rows(
                db,
                payload.user_id,
                seg_date,
                seg_dj,
                is_vacant=is_vacant,
                equipe_id=resolved_equipe_id,
                poste_id=resolved_poste_id,
                equipe_poste_id=resolved_ep_id,
                only_hs=is_hs,
            )

            if payload.replace_existing:
                if existing_rows:
                    existing = existing_rows[0]
                    for extra in existing_rows[1:]:
                        await db.delete(extra)
                    if payload.equipe_id is not None:
                        existing.equipe_id = resolved_equipe_id
                    if resolved_ep_id is not None:
                        existing.equipe_poste_id = resolved_ep_id
                    if resolved_poste_id is not None:
                        existing.poste_id = resolved_poste_id
                    existing.type_horaire_id = eff_type_horaire_id
                    existing.plan_journalier_id = eff_plan_journalier_id
                    existing.custom_group_id = eff_custom_group_id
                    existing.heure_debut = stored_start
                    existing.heure_fin = stored_end
                    existing.statut = payload.statut
                    existing.is_manual = True
                    existing.description = eff_description
                    existing.override_reason = override_reason
                    existing.override_by = override_by
                    existing.updated_by = current_user.id
                    await db.flush()
                    target_obj = existing
                    updated_in_place = True
                else:
                    created = Assignment(
                        user_id=payload.user_id,
                        equipe_id=resolved_equipe_id,
                        equipe_poste_id=resolved_ep_id,
                        poste_id=resolved_poste_id,
                        date=seg_date,
                        demi_journee=seg_dj,
                        type_horaire_id=eff_type_horaire_id,
                        plan_journalier_id=eff_plan_journalier_id,
                        custom_group_id=eff_custom_group_id,
                        heure_debut=stored_start,
                        heure_fin=stored_end,
                        statut=payload.statut,
                        is_manual=True,
                        description=eff_description,
                        override_reason=override_reason,
                        override_by=override_by,
                        created_by=current_user.id,
                    )
                    db.add(created)
                    await db.flush()
                    target_obj = created
                    updated_in_place = False
            else:
                cand_start, cand_end = shift_interval(
                    seg_date, seg_dj, stored_start, stored_end
                )
                target_obj, updated_in_place = await _apply_slot_split(
                    db,
                    existing_rows,
                    cand_start=cand_start,
                    cand_end=cand_end,
                    new_data={
                        "user_id": payload.user_id,
                        "equipe_id": resolved_equipe_id,
                        "equipe_poste_id": resolved_ep_id,
                        "poste_id": resolved_poste_id,
                        "date": seg_date,
                        "demi_journee": seg_dj,
                        "type_horaire_id": eff_type_horaire_id,
                        "plan_journalier_id": eff_plan_journalier_id,
                        "custom_group_id": eff_custom_group_id,
                        "heure_debut": stored_start,
                        "heure_fin": stored_end,
                        "statut": payload.statut,
                        "description": eff_description,
                        "overwrite_equipe": payload.equipe_id is not None,
                        "overwrite_poste": (
                            payload.poste_id is not None
                            or payload.equipe_poste_id is not None
                        ),
                    },
                    current_user=current_user,
                    override_by=override_by,
                    override_reason=override_reason,
                )

            if idx == 0:
                first_target_id = target_obj.id
                first_updated_in_place = updated_in_place
            touched_cells.append((seg_date, seg_dj))

    assert first_target_id is not None
    response.status_code = (
        status.HTTP_200_OK
        if (len(slices) == 1 and first_updated_in_place)
        else status.HTTP_201_CREATED
    )

    await db.commit()
    return await _serialize_assignment(
        db,
        first_target_id,
        include_cell=True,
        affected_cells=touched_cells,
    )


@router.put("/{assignment_id}", response_model=AssignmentOut)
async def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentOut:
    """Modifie un créneau existant avec découpage strict 07:00–19:00 et extension multi-jours."""
    assignment = await db.get(Assignment, assignment_id)
    if assignment is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="assignment_id"
        )

    target_user, _, _ = await require_assignment_write_access(
        db, current_user, assignment.user_id, assignment.equipe_id, assignment.date
    )
    is_vacant = target_user.is_vacant_placeholder

    fields_set = payload.model_fields_set
    if "statut" in fields_set:
        if payload.statut is None:
            raise AppError(
                422,
                "Le statut est obligatoire",
                "VALIDATION_ERROR",
                field="statut",
            )
        target_statut = payload.statut
    else:
        target_statut = assignment.statut

    existing_group_rows: list[Assignment] = []
    group_old_cells: list[tuple[datetime.date, DemiJournee]] = []
    if payload.apply_to_group and assignment.custom_group_id is not None:
        group_filters = [
            Assignment.custom_group_id == assignment.custom_group_id,
            Assignment.user_id == assignment.user_id,
            *_vacant_scope_filters(
                is_vacant,
                assignment.equipe_id,
                assignment.poste_id,
                assignment.equipe_poste_id,
            ),
        ]
        existing_group_rows = list(
            (
                await db.execute(
                    select(Assignment)
                    .where(*group_filters)
                    .order_by(
                        Assignment.date.asc(),
                        Assignment.demi_journee.asc(),
                        Assignment.id.asc(),
                    )
                )
            )
            .scalars()
            .all()
        )
        group_old_cells = [(g.date, g.demi_journee) for g in existing_group_rows]

    old_cell = (assignment.date, assignment.demi_journee)
    pj: PlanRoulementJournalier | None = None
    has_explicit_plan_journalier = "plan_journalier_id" in fields_set

    if has_explicit_plan_journalier and payload.plan_journalier_id is not None:
        pj = await _get_plan_journalier_or_404(db, payload.plan_journalier_id)
        target_type_horaire_id = pj.type_horaire_id
        shift_type = await db.get(ShiftType, target_type_horaire_id)
        if shift_type is None:
            raise AppError(
                404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
            )
        pj_dj = map_plan_journalier_to_demi_journee(pj.heure_debut, pj.heure_fin)
        eff_d_start = (
            payload.date_debut
            if ("date_debut" in fields_set and payload.date_debut is not None)
            else assignment.date
        )
        eff_d_end = (
            payload.date_fin
            if ("date_fin" in fields_set and payload.date_fin is not None)
            else eff_d_start
        )
        if eff_d_end < eff_d_start:
            raise AppError(
                422,
                "La date de fin doit être postérieure ou égale à la date de début",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        if (eff_d_end - eff_d_start).days > 366:
            raise AppError(
                422,
                "La période ne peut pas dépasser 366 jours",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        slices = []
        cur_day = eff_d_start
        while cur_day <= eff_d_end:
            slices.append((cur_day, pj_dj, pj.heure_debut, pj.heure_fin))
            cur_day += datetime.timedelta(days=1)
        target_plan_journalier_id: int | None = pj.id
        new_custom_group_id: str | None = None
        same_single_cell = False
        target_heure_debut: datetime.time | None = pj.heure_debut
        target_heure_fin: datetime.time | None = pj.heure_fin
        target_description: str | None = None
    else:
        if "type_horaire_id" in fields_set:
            if payload.type_horaire_id is None:
                raise AppError(
                    422,
                    "Le type d'horaire est obligatoire",
                    "VALIDATION_ERROR",
                    field="type_horaire_id",
                )
            target_type_horaire_id = payload.type_horaire_id
        else:
            target_type_horaire_id = assignment.type_horaire_id

        target_heure_debut = (
            payload.heure_debut
            if "heure_debut" in fields_set
            else assignment.heure_debut
        )
        target_heure_fin = (
            payload.heure_fin if "heure_fin" in fields_set else assignment.heure_fin
        )

        shift_type = await db.get(ShiftType, target_type_horaire_id)
        if shift_type is None:
            raise AppError(
                404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
            )

        has_date_range = (
            "date_debut" in fields_set and payload.date_debut is not None
        ) or ("date_fin" in fields_set and payload.date_fin is not None)

        if has_date_range:
            if existing_group_rows:
                intervals = [
                    shift_interval(g.date, g.demi_journee, g.heure_debut, g.heure_fin)
                    for g in existing_group_rows
                ]
                orig_start = min(iv[0] for iv in intervals)
                orig_end = max(iv[1] for iv in intervals)
            else:
                orig_start, orig_end = shift_interval(
                    assignment.date,
                    assignment.demi_journee,
                    assignment.heure_debut,
                    assignment.heure_fin,
                )
            eff_d_start = (
                payload.date_debut
                if payload.date_debut is not None
                else orig_start.date()
            )
            eff_d_end = (
                payload.date_fin if payload.date_fin is not None else orig_end.date()
            )
            eff_h_start = (
                target_heure_debut
                if target_heure_debut is not None
                else orig_start.time()
            )
            eff_h_end = (
                target_heure_fin if target_heure_fin is not None else orig_end.time()
            )
            start_dt = datetime.datetime.combine(eff_d_start, eff_h_start)
            end_dt = datetime.datetime.combine(eff_d_end, eff_h_end)
            if end_dt <= start_dt:
                raise AppError(
                    422,
                    "La date et l'heure de fin doivent être postérieures au début",
                    "VALIDATION_ERROR",
                    field="date_fin",
                )
            if (end_dt - start_dt).days > 366:
                raise AppError(
                    422,
                    "La période ne peut pas dépasser 366 jours",
                    "VALIDATION_ERROR",
                    field="date_fin",
                )
        elif payload.apply_to_group and len(existing_group_rows) >= 2:
            intervals = [
                shift_interval(g.date, g.demi_journee, g.heure_debut, g.heure_fin)
                for g in existing_group_rows
            ]
            orig_start = min(iv[0] for iv in intervals)
            orig_end = max(iv[1] for iv in intervals)
            eff_h_start = (
                payload.heure_debut
                if ("heure_debut" in fields_set and payload.heure_debut is not None)
                else orig_start.time()
            )
            eff_h_end = (
                payload.heure_fin
                if ("heure_fin" in fields_set and payload.heure_fin is not None)
                else orig_end.time()
            )
            start_dt = datetime.datetime.combine(orig_start.date(), eff_h_start)
            end_dt = datetime.datetime.combine(orig_end.date(), eff_h_end)
        else:
            start_dt, end_dt = shift_interval(
                assignment.date,
                assignment.demi_journee,
                target_heure_debut,
                target_heure_fin,
            )

        slices = slice_interval_to_half_days(start_dt, end_dt)
        same_single_cell = (
            not has_date_range
            and not (payload.apply_to_group and len(existing_group_rows) >= 2)
            and len(slices) == 1
            and (slices[0][0], slices[0][1]) == old_cell
        )
        if len(slices) >= 2:
            new_custom_group_id = str(uuid.uuid4())
        elif payload.apply_to_group:
            new_custom_group_id = None
        else:
            new_custom_group_id = assignment.custom_group_id
        target_plan_journalier_id = None
        target_description = (
            _normalize_description(payload.description)
            if "description" in fields_set
            else assignment.description
        )

    is_hs = shift_type.code.upper() == "HS"
    primary_idx = next(
        (i for i, s in enumerate(slices) if (s[0], s[1]) == old_cell),
        0,
    )
    p_date, p_dj, p_start_t, p_end_t = slices[primary_idx]
    p_stored_start = target_heure_debut if same_single_cell else p_start_t
    p_stored_end = target_heure_fin if same_single_cell else p_end_t

    async with db.begin_nested():
        if payload.apply_to_group and existing_group_rows:
            for g in existing_group_rows:
                if g.id != assignment.id:
                    await db.delete(g)
            await db.flush()

        if payload.check_conflicts:
            conflicts = await check_assignment_conflicts(
                db,
                user_id=assignment.user_id,
                target_date=p_date,
                demi_journee=p_dj,
                type_horaire_code=shift_type.code,
                statut=target_statut,
                heure_debut=p_stored_start,
                heure_fin=p_stored_end,
                exclude_assignment_id=assignment.id,
                replace_mode="auto",
                est_heure_repos=shift_type.est_heure_repos,
                categorie=shift_type.categorie,
                is_vacant=is_vacant,
                equipe_id=assignment.equipe_id,
                poste_id=assignment.poste_id,
                equipe_poste_id=assignment.equipe_poste_id,
            )
            p_override_reason, p_override_by = _resolve_override(
                conflicts, payload.override, payload.override_reason, current_user.id
            )
        else:
            p_override_reason, p_override_by = None, None

        if has_explicit_plan_journalier:
            assignment.plan_journalier_id = target_plan_journalier_id
        elif (
            assignment.type_horaire_id != target_type_horaire_id
            or (p_date, p_dj) != old_cell
        ):
            assignment.plan_journalier_id = None

        assignment.custom_group_id = new_custom_group_id
        assignment.date = p_date
        assignment.demi_journee = p_dj
        assignment.type_horaire_id = target_type_horaire_id
        assignment.statut = target_statut
        assignment.heure_debut = p_stored_start
        assignment.heure_fin = p_stored_end
        assignment.is_manual = True
        assignment.description = target_description
        assignment.override_reason = p_override_reason
        assignment.override_by = p_override_by
        assignment.updated_by = current_user.id
        await db.flush()

        siblings = await _load_cell_rows(
            db,
            assignment.user_id,
            p_date,
            p_dj,
            exclude_id=assignment.id,
            is_vacant=is_vacant,
            equipe_id=assignment.equipe_id,
            poste_id=assignment.poste_id,
            equipe_poste_id=assignment.equipe_poste_id,
            only_hs=is_hs,
        )
        if siblings:
            p_cand_start, p_cand_end = shift_interval(
                p_date, p_dj, p_stored_start, p_stored_end
            )
            covered_rows, _ = _trim_overlapping_rows(
                db,
                siblings,
                cand_start=p_cand_start,
                cand_end=p_cand_end,
                current_user=current_user,
            )
            for covered in covered_rows:
                await db.delete(covered)
            if covered_rows:
                await db.flush()

        for idx, (seg_date, seg_dj, seg_start_t, seg_end_t) in enumerate(slices):
            if idx == primary_idx:
                continue
            if payload.check_conflicts:
                seg_conflicts = await check_assignment_conflicts(
                    db,
                    user_id=assignment.user_id,
                    target_date=seg_date,
                    demi_journee=seg_dj,
                    type_horaire_code=shift_type.code,
                    statut=target_statut,
                    heure_debut=seg_start_t,
                    heure_fin=seg_end_t,
                    replace_mode="auto",
                    est_heure_repos=shift_type.est_heure_repos,
                    categorie=shift_type.categorie,
                    is_vacant=is_vacant,
                    equipe_id=assignment.equipe_id,
                    poste_id=assignment.poste_id,
                    equipe_poste_id=assignment.equipe_poste_id,
                )
                seg_override_reason, seg_override_by = _resolve_override(
                    seg_conflicts,
                    payload.override,
                    payload.override_reason,
                    current_user.id,
                )
            else:
                seg_override_reason, seg_override_by = None, None

            cell_rows = await _load_cell_rows(
                db,
                assignment.user_id,
                seg_date,
                seg_dj,
                is_vacant=is_vacant,
                equipe_id=assignment.equipe_id,
                poste_id=assignment.poste_id,
                equipe_poste_id=assignment.equipe_poste_id,
                only_hs=is_hs,
            )
            seg_cand_start, seg_cand_end = shift_interval(
                seg_date, seg_dj, seg_start_t, seg_end_t
            )
            extra_data: dict[str, Any] = {
                "user_id": assignment.user_id,
                "equipe_id": assignment.equipe_id,
                "equipe_poste_id": assignment.equipe_poste_id,
                "poste_id": assignment.poste_id,
                "date": seg_date,
                "demi_journee": seg_dj,
                "type_horaire_id": target_type_horaire_id,
                "custom_group_id": new_custom_group_id,
                "heure_debut": seg_start_t,
                "heure_fin": seg_end_t,
                "statut": target_statut,
                "description": target_description,
                "overwrite_equipe": False,
                "overwrite_poste": False,
            }
            if has_explicit_plan_journalier:
                extra_data["plan_journalier_id"] = target_plan_journalier_id
            elif pj is None:
                extra_data["plan_journalier_id"] = None

            await _apply_slot_split(
                db,
                cell_rows,
                cand_start=seg_cand_start,
                cand_end=seg_cand_end,
                new_data=extra_data,
                current_user=current_user,
                override_by=seg_override_by,
                override_reason=seg_override_reason,
            )

    await db.commit()
    affected_cells = [old_cell] + group_old_cells + [(s[0], s[1]) for s in slices]
    return await _serialize_assignment(
        db,
        assignment.id,
        include_cell=True,
        affected_cells=affected_cells,
    )


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assignment(
    assignment_id: int,
    delete_group: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un créneau de planning existant (ou tout son groupe si delete_group=true)."""
    assignment = await db.get(Assignment, assignment_id)
    if assignment is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="assignment_id"
        )

    target_user, _, _ = await require_assignment_write_access(
        db, current_user, assignment.user_id, assignment.equipe_id, assignment.date
    )

    if delete_group and assignment.custom_group_id is not None:
        conditions = [
            Assignment.custom_group_id == assignment.custom_group_id,
            Assignment.user_id == assignment.user_id,
            *_vacant_scope_filters(
                target_user.is_vacant_placeholder,
                assignment.equipe_id,
                assignment.poste_id,
                assignment.equipe_poste_id,
            ),
        ]
        await db.execute(delete(Assignment).where(*conditions))
    else:
        await db.delete(assignment)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
