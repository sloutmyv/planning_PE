"""Endpoints CRUD d'administration pour les Postes (indépendants des équipes)."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.poste import Poste
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.poste import PosteCreate, PosteOut, PosteUpdate

router = APIRouter(
    prefix="/postes",
    tags=["admin-postes"],
    dependencies=[Depends(require_admin)],
)


async def _get_poste_or_404(db: AsyncSession, poste_id: int) -> Poste:
    result = await db.execute(select(Poste).where(Poste.id == poste_id))
    poste = result.scalar_one_or_none()
    if poste is None:
        raise AppError(404, "Poste introuvable", "NOT_FOUND", field="poste_id")
    return poste


@router.get("", response_model=PaginatedResponse[PosteOut])
async def list_postes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    include_closed: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PosteOut]:
    """Liste paginée des postes avec recherche et filtre de clôture."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Poste.code.ilike(pattern), Poste.nom.ilike(pattern)))
    if not include_closed:
        filters.append(Poste.date_cloture.is_(None))

    count_stmt = select(func.count(Poste.id))
    items_stmt = select(Poste)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Poste.nom, Poste.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    postes = (await db.execute(items_stmt)).scalars().all()
    return build_paginated(
        items=[PosteOut.model_validate(poste) for poste in postes],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{poste_id}", response_model=PosteOut)
async def get_poste(
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Retourne le détail d'un poste par son identifiant."""
    poste = await _get_poste_or_404(db, poste_id)
    return PosteOut.model_validate(poste)


@router.post("", response_model=PosteOut, status_code=status.HTTP_201_CREATED)
async def create_poste(
    payload: PosteCreate,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Crée un nouveau poste."""
    poste = Poste(**payload.model_dump())
    db.add(poste)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un poste avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(poste)
    return PosteOut.model_validate(poste)


@router.put("/{poste_id}", response_model=PosteOut)
async def update_poste(
    poste_id: int,
    payload: PosteUpdate,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Met à jour un poste existant."""
    poste = await _get_poste_or_404(db, poste_id)
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(poste, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un poste avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(poste)
    return PosteOut.model_validate(poste)


@router.delete("/{poste_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_poste(
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un poste s'il n'est référencé par aucun enregistrement."""
    poste = await _get_poste_or_404(db, poste_id)
    await db.delete(poste)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce poste car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="poste_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
