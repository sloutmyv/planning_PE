"""Endpoints API de génération et consultation du planning (/api/v1/planning)."""
import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import assert_service_access, get_current_user
from app.core.exceptions import AppError
from app.models.assignment import Assignment
from app.models.departement import Departement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User, UserRole
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.planning import (
    AssignmentOut,
    PlanningClearOut,
    PlanningClearRequest,
    PlanningDeviationOut,
    PlanningGenerateOut,
    PlanningGenerateRequest,
    PlanningGridOut,
    PlanningMetaOut,
    PlanningPeriod,
    PlanningRegenerateOut,
    PlanningRegenerateRequest,
)
from app.services.planning_generator import (
    clear_planning_multi,
    generate_planning_multi,
    regenerate_planning_multi,
)
from app.services.team_access import is_user_manager_of_team
from app.services.planning_rules import compute_deviations_for_users
from app.services.planning_view import get_planning_grid, get_planning_meta
from app.services.time_utils import compute_assignment_work_and_pause_minutes

router = APIRouter(tags=["planning"])


async def require_planning_write_for_team(
    db: AsyncSession, current_user: User, equipe_id: int
) -> Team:
    """Vérifie l'existence de l'équipe et les droits d'écriture planning de l'utilisateur."""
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

    if current_user.role == UserRole.admin:
        return team
    if current_user.role == UserRole.cadre:
        if current_user.service_id == dept.service_id:
            return team
        raise AppError(
            403,
            "Accès limité à votre service de rattachement",
            "SERVICE_ACCESS_DENIED",
        )
    if current_user.role == UserRole.manager:
        if await is_user_manager_of_team(db, current_user, team):
            return team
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


@router.post("/generate", response_model=PlanningGenerateOut)
async def generate_team_planning(
    payload: PlanningGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningGenerateOut:
    """Génère (ou simule avec dry_run=True) les créneaux de planning d'une ou plusieurs équipes."""
    equipe_ids = payload.resolved_equipe_ids
    for eq_id in equipe_ids:
        await require_planning_write_for_team(db, current_user, eq_id)
    result = await generate_planning_multi(
        db=db,
        equipe_ids=equipe_ids,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        current_user=current_user,
        jours_feries_mode=payload.jours_feries_mode,
        dry_run=payload.dry_run,
    )
    return PlanningGenerateOut(**result)


@router.post("/regenerate", response_model=PlanningRegenerateOut)
async def regenerate_team_planning(
    payload: PlanningRegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningRegenerateOut:
    """Régénère (ou simule avec dry_run=True) les créneaux de planning d'une ou plusieurs équipes."""
    equipe_ids = payload.resolved_equipe_ids
    for eq_id in equipe_ids:
        await require_planning_write_for_team(db, current_user, eq_id)
    result = await regenerate_planning_multi(
        db=db,
        equipe_ids=equipe_ids,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        current_user=current_user,
        conserver_modifications=payload.conserver_modifications,
        jours_feries_mode=payload.jours_feries_mode,
        dry_run=payload.dry_run,
    )
    return PlanningRegenerateOut(**result)


@router.post("/clear", response_model=PlanningClearOut)
async def clear_team_planning(
    payload: PlanningClearRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningClearOut:
    """Efface (ou simule avec dry_run=True) les créneaux d'une ou plusieurs équipes entre deux dates."""
    equipe_ids = payload.resolved_equipe_ids
    for eq_id in equipe_ids:
        await require_planning_write_for_team(db, current_user, eq_id)
    result = await clear_planning_multi(
        db=db,
        equipe_ids=equipe_ids,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        conserver_modifications=payload.conserver_modifications,
        dry_run=payload.dry_run,
    )
    return PlanningClearOut(**result)


@router.get("/assignments", response_model=PaginatedResponse[AssignmentOut])
async def list_assignments(
    equipe_id: int | None = Query(None),
    user_id: int | None = Query(None),
    date_debut: datetime.date | None = Query(None),
    date_fin: datetime.date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AssignmentOut]:
    """Liste paginée des créneaux de planning filtrée selon les droits de lecture."""
    if equipe_id is not None:
        team_row = (
            await db.execute(
                select(Team, Departement)
                .join(Departement, Team.departement_id == Departement.id)
                .where(Team.id == equipe_id)
            )
        ).one_or_none()
        if team_row is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
        _team, dept = team_row
        assert_service_access(current_user, dept.service_id)

    filters = []
    if current_user.role != UserRole.admin:
        if current_user.service_id is None:
            filters.append(false())
        else:
            filters.append(
                or_(
                    Departement.service_id == current_user.service_id,
                    and_(
                        Assignment.equipe_id.is_(None),
                        User.service_id == current_user.service_id,
                    ),
                )
            )

    if equipe_id is not None:
        filters.append(Assignment.equipe_id == equipe_id)
    if user_id is not None:
        filters.append(Assignment.user_id == user_id)
    if date_debut is not None:
        filters.append(Assignment.date >= date_debut)
    if date_fin is not None:
        filters.append(Assignment.date <= date_fin)

    count_stmt = (
        select(func.count(Assignment.id))
        .join(User, Assignment.user_id == User.id)
        .outerjoin(Team, Assignment.equipe_id == Team.id)
        .outerjoin(Departement, Team.departement_id == Departement.id)
    )
    items_stmt = (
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
        )
        .join(User, Assignment.user_id == User.id)
        .outerjoin(Team, Assignment.equipe_id == Team.id)
        .outerjoin(Departement, Team.departement_id == Departement.id)
        .outerjoin(Poste, Assignment.poste_id == Poste.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .outerjoin(
            PlanRoulementJournalier,
            Assignment.plan_journalier_id == PlanRoulementJournalier.id,
        )
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(
            Assignment.date.asc(),
            User.nom.asc(),
            User.prenom.asc(),
            Assignment.demi_journee.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    items = []
    for (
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
    ) in rows:
        work_min, pause_min = compute_assignment_work_and_pause_minutes(
            assign.date,
            assign.demi_journee,
            assign.heure_debut,
            assign.heure_fin,
            plan_j,
            est_heure_repos=(st_categorie != "travail" or st_est_heure_repos),
        )
        items.append(
            AssignmentOut(
                id=assign.id,
                user_id=assign.user_id,
                user_matricule=user_matricule,
                user_nom=user_nom,
                user_prenom=user_prenom,
                equipe_id=assign.equipe_id,
                equipe_nom=equipe_nom,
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
                override_reason=assign.override_reason,
                created_at=assign.created_at,
                updated_at=assign.updated_at,
            )
        )
    return build_paginated(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/meta", response_model=PlanningMetaOut)
async def get_planning_metadata(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningMetaOut:
    """Retourne les métadonnées (services, départements, équipes, postes, types) pour la grille."""
    result = await get_planning_meta(db=db, current_user=current_user)
    return PlanningMetaOut(**result)


@router.get("/departement", response_model=PlanningGridOut)
async def get_planning_departement_grid(
    date_ref: datetime.date | None = Query(None, alias="date"),
    period: PlanningPeriod | None = Query(None),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    poste_id: int | None = Query(None),
    type_horaire_id: int | None = Query(None),
    include_deviations: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanningGridOut:
    """Retourne la grille planning sur la période demandée pour le périmètre filtré."""
    resolved_period: PlanningPeriod = (
        period
        if period is not None
        else ("custom" if (start_date is not None or end_date is not None) else "1m")
    )
    ref_date = (
        date_ref
        if date_ref is not None
        else (start_date if start_date is not None else datetime.date.today())
    )
    result = await get_planning_grid(
        db=db,
        current_user=current_user,
        reference_date=ref_date,
        period=resolved_period,
        start_date=start_date,
        end_date=end_date,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        poste_id=poste_id,
        type_horaire_id=type_horaire_id,
        include_deviations=include_deviations,
    )
    return PlanningGridOut(**result)


@router.get("/deviations", response_model=list[PlanningDeviationOut])
async def get_user_planning_deviations(
    user_id: int = Query(...),
    date_debut: datetime.date = Query(...),
    date_fin: datetime.date = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PlanningDeviationOut]:
    """Retourne les indicateurs de déviation d'un agent sur la période demandée."""
    if date_fin < date_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")

    if current_user.role != UserRole.admin:
        if user.service_id is None:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
            )
        assert_service_access(current_user, user.service_id)

    deviations = await compute_deviations_for_users(
        db, [user_id], date_debut, date_fin
    )
    return [PlanningDeviationOut(**d) for d in deviations]
