"""Endpoints CRUD d'administration pour les Plans journaliers de roulement."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.shift_type import ShiftType
from app.models.site import Site
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.plan_journalier import (
    PlanJournalierCreate,
    PlanJournalierOut,
    PlanJournalierUpdate,
)

router = APIRouter(
    prefix="/plans-journalier",
    tags=["admin-plans-journalier"],
    dependencies=[Depends(require_admin)],
)


def _to_out(
    plan: PlanRoulementJournalier,
    shift_type: ShiftType,
    site_nom: str,
) -> PlanJournalierOut:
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
        site_id=plan.site_id,
        site_nom=site_nom,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


async def _get_site_or_404(db: AsyncSession, site_id: int) -> Site:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise AppError(404, "Site introuvable", "NOT_FOUND", field="site_id")
    return site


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
            404, "Plan journalier introuvable", "NOT_FOUND", field="plan_id"
        )
    return plan


@router.get("", response_model=PaginatedResponse[PlanJournalierOut])
async def list_plans_journalier(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    site_id: int | None = Query(None),
    type_horaire_id: int | None = Query(None),
    utilisable_dans_roulement: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PlanJournalierOut]:
    """Liste paginée des plans journaliers avec filtres et jointures site/type horaire."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                PlanRoulementJournalier.nom.ilike(pattern),
                PlanRoulementJournalier.description.ilike(pattern),
            )
        )
    if site_id is not None:
        filters.append(PlanRoulementJournalier.site_id == site_id)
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
        select(PlanRoulementJournalier, ShiftType, Site.nom)
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
        .join(Site, PlanRoulementJournalier.site_id == Site.id)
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
        items=[_to_out(plan, shift_type, site_nom) for plan, shift_type, site_nom in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{plan_id}", response_model=PlanJournalierOut)
async def get_plan_journalier(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Retourne le détail d'un plan journalier par son identifiant."""
    result = await db.execute(
        select(PlanRoulementJournalier, ShiftType, Site.nom)
        .join(ShiftType, PlanRoulementJournalier.type_horaire_id == ShiftType.id)
        .join(Site, PlanRoulementJournalier.site_id == Site.id)
        .where(PlanRoulementJournalier.id == plan_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Plan journalier introuvable", "NOT_FOUND", field="plan_id"
        )
    plan, shift_type, site_nom = row
    return _to_out(plan, shift_type, site_nom)


@router.post("", response_model=PlanJournalierOut, status_code=status.HTTP_201_CREATED)
async def create_plan_journalier(
    payload: PlanJournalierCreate,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Crée un nouveau plan journalier rattaché à un site et un type d'horaire."""
    site = await _get_site_or_404(db, payload.site_id)
    shift_type = await _get_shift_type_or_404(db, payload.type_horaire_id)

    plan = PlanRoulementJournalier(**payload.model_dump())
    db.add(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un plan journalier avec ce nom existe déjà sur ce site",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, shift_type, site.nom)


@router.put("/{plan_id}", response_model=PlanJournalierOut)
async def update_plan_journalier(
    plan_id: int,
    payload: PlanJournalierUpdate,
    db: AsyncSession = Depends(get_db),
) -> PlanJournalierOut:
    """Met à jour un plan journalier existant."""
    plan = await _get_plan_or_404(db, plan_id)
    updates = payload.model_dump(exclude_unset=True)

    target_site_id = updates.get("site_id", plan.site_id)
    site = await _get_site_or_404(db, target_site_id)

    target_type_id = updates.get("type_horaire_id", plan.type_horaire_id)
    shift_type = await _get_shift_type_or_404(db, target_type_id)

    new_heure_debut = updates.get("heure_debut", plan.heure_debut)
    new_heure_fin = updates.get("heure_fin", plan.heure_fin)
    if new_heure_fin == new_heure_debut:
        raise AppError(
            422,
            "L'heure de fin doit être différente de l'heure de début",
            "VALIDATION_ERROR",
            field="heure_fin",
        )

    for field_name, value in updates.items():
        setattr(plan, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un plan journalier avec ce nom existe déjà sur ce site",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, shift_type, site.nom)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan_journalier(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un plan journalier s'il n'est référencé par aucun enregistrement."""
    plan = await _get_plan_or_404(db, plan_id)
    roulements = (
        await db.execute(select(PlanRoulement.id, PlanRoulement.sequence))
    ).all()
    for _roulement_id, sequence in roulements:
        for semaine in sequence or []:
            for jour in semaine.get("jours", []):
                if jour.get("plan_journalier_id") == plan_id:
                    raise AppError(
                        409,
                        "Impossible de supprimer ce plan journalier car il est utilisé dans un plan de roulement",
                        "CONFLICT_IN_USE",
                        field="plan_journalier_id",
                    )

    await db.delete(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce plan journalier car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="plan_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
