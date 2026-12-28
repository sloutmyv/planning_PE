"""Endpoints CRUD d'administration pour les Types d'horaire."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.assignment import Assignment
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.shift_type import ShiftType
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.shift_type import (
    ShiftTypeCategorie,
    ShiftTypeCreate,
    ShiftTypeOut,
    ShiftTypeUpdate,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/types-horaire",
    tags=["admin-types-horaire"],
    dependencies=[Depends(require_admin)],
)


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


@router.get("", response_model=PaginatedResponse[ShiftTypeOut])
async def list_types_horaire(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    utilisable_dans_roulement: bool | None = Query(None),
    categorie: ShiftTypeCategorie | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ShiftTypeOut]:
    """Liste paginée des types d'horaire avec recherche et filtre."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(ShiftType.code.ilike(pattern), ShiftType.nom.ilike(pattern))
        )
    if utilisable_dans_roulement is not None:
        filters.append(
            ShiftType.utilisable_dans_roulement == utilisable_dans_roulement
        )
    if categorie is not None:
        filters.append(ShiftType.categorie == categorie)

    count_stmt = select(func.count(ShiftType.id))
    items_stmt = select(ShiftType)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(
            func.lower(ShiftType.code).asc(), ShiftType.code.asc(), ShiftType.id.asc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = (await db.execute(items_stmt)).scalars().all()
    return build_paginated(
        items=[ShiftTypeOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{type_horaire_id}", response_model=ShiftTypeOut)
async def get_type_horaire(
    type_horaire_id: int,
    db: AsyncSession = Depends(get_db),
) -> ShiftTypeOut:
    """Retourne le détail d'un type d'horaire par son identifiant."""
    shift_type = await _get_shift_type_or_404(db, type_horaire_id)
    return ShiftTypeOut.model_validate(shift_type)


@router.post("", response_model=ShiftTypeOut, status_code=status.HTTP_201_CREATED)
async def create_type_horaire(
    payload: ShiftTypeCreate,
    db: AsyncSession = Depends(get_db),
) -> ShiftTypeOut:
    """Crée un nouveau type d'horaire."""
    shift_type = ShiftType(**payload.model_dump())
    db.add(shift_type)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un type d'horaire avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(shift_type)
    return ShiftTypeOut.model_validate(shift_type)


@router.put("/{type_horaire_id}", response_model=ShiftTypeOut)
async def update_type_horaire(
    type_horaire_id: int,
    payload: ShiftTypeUpdate,
    db: AsyncSession = Depends(get_db),
) -> ShiftTypeOut:
    """Met à jour un type d'horaire existant."""
    shift_type = await _get_shift_type_or_404(db, type_horaire_id)
    updates = payload.model_dump(exclude_unset=True)
    if "categorie" in updates:
        updates["est_heure_repos"] = updates["categorie"] == "repos"
    for field_name, value in updates.items():
        setattr(shift_type, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un type d'horaire avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(shift_type)
    return ShiftTypeOut.model_validate(shift_type)


@router.delete("/{type_horaire_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_type_horaire(
    type_horaire_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un type d'horaire s'il n'est référencé par aucun enregistrement."""
    shift_type = await _get_shift_type_or_404(db, type_horaire_id)

    pj_count = int(
        (
            await db.execute(
                select(func.count(PlanRoulementJournalier.id)).where(
                    PlanRoulementJournalier.type_horaire_id == type_horaire_id
                )
            )
        ).scalar_one()
    )
    pj_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(PlanRoulementJournalier.id, PlanRoulementJournalier.nom)
                .where(PlanRoulementJournalier.type_horaire_id == type_horaire_id)
                .order_by(PlanRoulementJournalier.nom, PlanRoulementJournalier.id)
                .limit(10)
            )
        ).all()
    ]

    assign_count = int(
        (
            await db.execute(
                select(func.count(Assignment.id)).where(
                    Assignment.type_horaire_id == type_horaire_id
                )
            )
        ).scalar_one()
    )
    assign_rows = [
        (
            row.id,
            f"{row.date.isoformat()} ({row.demi_journee.value}) — {row.prenom} {row.nom}",
        )
        for row in (
            await db.execute(
                select(
                    Assignment.id,
                    Assignment.date,
                    Assignment.demi_journee,
                    User.prenom,
                    User.nom,
                )
                .join(User, Assignment.user_id == User.id)
                .where(Assignment.type_horaire_id == type_horaire_id)
                .order_by(Assignment.date, Assignment.demi_journee, Assignment.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="type_horaire",
        entity_id=type_horaire_id,
        field="type_horaire_id",
        can_close=False,
        links=[
            build_link_group(
                "plans_journalier", "Roulements journaliers", pj_rows, pj_count
            ),
            build_link_group(
                "assignments", "Créneaux de planning", assign_rows, assign_count
            ),
        ],
        detail="Impossible de supprimer ce type d'horaire car il est référencé par d'autres enregistrements",
    )

    await db.delete(shift_type)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce type d'horaire car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="type_horaire_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
