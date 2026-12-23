"""Endpoints CRUD d'administration pour les Roulements journaliers."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.plan_journalier import (
    PlanJournalierCreate,
    PlanJournalierOut,
    PlanJournalierUpdate,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use
from app.services.time_utils import compute_plan_journalier_durations

router = APIRouter(
    prefix="/plans-journalier",
    tags=["admin-plans-journalier"],
    dependencies=[Depends(require_admin)],
)


def _to_out(
    plan: PlanRoulementJournalier,
    shift_type: ShiftType,
    service_code: str,
    service_nom: str,
) -> PlanJournalierOut:
    work_min, pause_min = compute_plan_journalier_durations(
        plan.heure_debut,
        plan.heure_fin,
        plan.pause_debut,
        plan.pause_fin,
    )
    return PlanJournalierOut(
        id=plan.id,
        nom=plan.nom,
        description=plan.description,
        type_horaire_id=plan.type_horaire_id,
        type_horaire_code=shift_type.code,
        type_horaire_nom=shift_type.nom,
        type_horaire_couleur=shift_type.couleur,
        type_horaire_utilisable_dans_roulement=shift_type.utilisable_dans_roulement,
        heure_debut=plan.heure_debut,
        heure_fin=plan.heure_fin,
        pause_debut=plan.pause_debut,
        pause_fin=plan.pause_fin,
        duree_pause_minutes=pause_min,
        duree_travail_minutes=work_min,
        service_id=plan.service_id,
        service_code=service_code,
        service_nom=service_nom,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


async def _get_service_or_404(db: AsyncSession, service_id: int) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
    return service


async def _get_shift_type_or_404(
    db: AsyncSession, type_horaire_id: int
) -> ShiftType:
    result = await db.execute(
        select(ShiftType).where(ShiftType.id == type_horaire_id)
    )
    shift_type = result.scalar_one_or_none()
    if shift_type is None:
        raise AppError(
            404,
            "Type d'horaire introuvable",
            "NOT_FOUND",
            field="type_horaire_id",
        )
    return shift_type


async def _get_plan_or_404(
    db: AsyncSession, plan_id: int
) -> PlanRoulementJournalier:
    result = await db.execute(
        select(PlanRoulementJournalier).where(PlanRoulementJournalier.id == plan_id)
    )
    plan = result.scalar_one_or_none()
    if plan is None:
        raise AppError(
            404, "Roulement journalier introuvable", "NOT_FOUND", field="plan_id"
        )
    return plan


@router.get("", response_model=PaginatedResponse[PlanJournalierOut])
async def list_plans_journalier(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    service_id: int | None = Query(None),
    type_horaire_id: int | None = Query(None),
    utilisable_dans_roulement: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PlanJournalierOut]:
    """Liste paginée des roulements journaliers avec filtres et jointures service/type horaire."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                PlanRoulementJournalier.nom.ilike(pattern),
                PlanRoulementJournalier.description.ilike(pattern),
            )
        )
    if service_id is not None:
        filters.append(PlanRoulementJournalier.service_id == service_id)
    if type_horaire_id is not None:
        filters.append(PlanRoulementJournalier.type_horaire_id == type_horaire_id)
    if utilisable_dans_roulement is not None:
        filters.append(
            ShiftType.utilisable_dans_roulement == utilisable_dans_roulement
        )

    count_stmt = (
        select(func.count(PlanRoulementJournalier.id))
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
    )
    items_stmt = (
        select(PlanRoulementJournalier, ShiftType, Service.code, Service.nom)
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
        .join(Service, PlanRoulementJournalier.service_id == Service.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(PlanRoulementJournalier.nom, PlanRoulementJournalier.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[
            _to_out(plan, shift_type, service_code, service_nom)
            for plan, shift_type, service_code, service_nom in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{plan_id}", response_model=PlanJournalierOut)
async def get_plan_journalier(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Retourne le détail d'un roulement journalier par son identifiant."""
    result = await db.execute(
        select(PlanRoulementJournalier, ShiftType, Service.code, Service.nom)
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
        .join(Service, PlanRoulementJournalier.service_id == Service.id)
        .where(PlanRoulementJournalier.id == plan_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Roulement journalier introuvable", "NOT_FOUND", field="plan_id"
        )
    plan, shift_type, service_code, service_nom = row
    return _to_out(plan, shift_type, service_code, service_nom)


@router.post("", response_model=PlanJournalierOut, status_code=status.HTTP_201_CREATED)
async def create_plan_journalier(
    payload: PlanJournalierCreate,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Crée un nouveau roulement journalier rattaché à un service et un type d'horaire."""
    service = await _get_service_or_404(db, payload.service_id)
    shift_type = await _get_shift_type_or_404(db, payload.type_horaire_id)
    if not shift_type.utilisable_dans_roulement:
        raise AppError(
            422,
            f"Le type d'horaire '{shift_type.code}' n'est pas utilisable dans un roulement",
            "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE",
            field="type_horaire_id",
        )

    plan = PlanRoulementJournalier(**payload.model_dump())
    db.add(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un roulement journalier avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, shift_type, service.code, service.nom)


@router.put("/{plan_id}", response_model=PlanJournalierOut)
async def update_plan_journalier(
    plan_id: int,
    payload: PlanJournalierUpdate,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Met à jour un roulement journalier existant."""
    plan = await _get_plan_or_404(db, plan_id)
    updates = payload.model_dump(exclude_unset=True)

    target_service_id = updates.get("service_id", plan.service_id)
    service = await _get_service_or_404(db, target_service_id)

    target_type_id = updates.get("type_horaire_id", plan.type_horaire_id)
    shift_type = await _get_shift_type_or_404(db, target_type_id)
    if not shift_type.utilisable_dans_roulement:
        raise AppError(
            422,
            f"Le type d'horaire '{shift_type.code}' n'est pas utilisable dans un roulement",
            "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE",
            field="type_horaire_id",
        )

    new_heure_debut = updates.get("heure_debut", plan.heure_debut)
    new_heure_fin = updates.get("heure_fin", plan.heure_fin)
    new_pause_debut = (
        updates["pause_debut"] if "pause_debut" in updates else plan.pause_debut
    )
    new_pause_fin = updates["pause_fin"] if "pause_fin" in updates else plan.pause_fin
    try:
        compute_plan_journalier_durations(
            new_heure_debut,
            new_heure_fin,
            new_pause_debut,
            new_pause_fin,
        )
    except ValueError as exc:
        raise AppError(
            422,
            str(exc),
            "VALIDATION_ERROR",
            field="pause_debut",
        ) from exc

    for field_name, value in updates.items():
        setattr(plan, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un roulement journalier avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, shift_type, service.code, service.nom)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan_journalier(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un roulement journalier s'il n'est référencé par aucun enregistrement."""
    plan = await _get_plan_or_404(db, plan_id)
    roulements = (
        await db.execute(
            select(PlanRoulement.id, PlanRoulement.nom, PlanRoulement.sequence).order_by(
                PlanRoulement.nom, PlanRoulement.id
            )
        )
    ).all()
    matching_rows: list[tuple[int, str]] = []
    for roulement_id, roulement_nom, sequence in roulements:
        used = any(
            (plan_id in (jour.get("plan_journalier_ids") or []))
            or jour.get("plan_journalier_id") == plan_id
            for semaine in (sequence or [])
            for jour in semaine.get("jours", [])
        )
        if used:
            matching_rows.append((roulement_id, roulement_nom))

    raise_conflict_in_use(
        entity="plan_journalier",
        entity_id=plan_id,
        field="plan_journalier_id",
        can_close=False,
        links=[
            build_link_group(
                "plans_roulement",
                "Plans de roulement",
                matching_rows,
                len(matching_rows),
            )
        ],
        detail="Impossible de supprimer ce roulement journalier car il est utilisé dans un plan de roulement",
    )

    await db.delete(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce roulement journalier car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="plan_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
