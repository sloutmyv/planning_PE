"""Endpoints CRUD d'administration pour les Sites."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.site import Site
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.site import SiteCreate, SiteOut, SiteUpdate

router = APIRouter(
    prefix="/sites",
    tags=["admin-sites"],
    dependencies=[Depends(require_admin)],
)


async def _get_site_or_404(db: AsyncSession, site_id: int) -> Site:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise AppError(404, "Site introuvable", "NOT_FOUND", field="site_id")
    return site


@router.get("", response_model=PaginatedResponse[SiteOut])
async def list_sites(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[SiteOut]:
    """Liste paginée des sites avec recherche optionnelle sur code ou nom."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Site.code.ilike(pattern), Site.nom.ilike(pattern)))

    count_stmt = select(func.count(Site.id))
    items_stmt = select(Site)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Site.nom, Site.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).scalars().all()
    return build_paginated(
        items=[SiteOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{site_id}", response_model=SiteOut)
async def get_site(
    site_id: int,
    db: AsyncSession = Depends(get_db),
) -> SiteOut:
    """Retourne le détail d'un site par son identifiant."""
    site = await _get_site_or_404(db, site_id)
    return SiteOut.model_validate(site)


@router.post("", response_model=SiteOut, status_code=status.HTTP_201_CREATED)
async def create_site(
    payload: SiteCreate,
    db: AsyncSession = Depends(get_db),
) -> SiteOut:
    """Crée un nouveau site."""
    site = Site(**payload.model_dump())
    db.add(site)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un site avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(site)
    return SiteOut.model_validate(site)


@router.put("/{site_id}", response_model=SiteOut)
async def update_site(
    site_id: int,
    payload: SiteUpdate,
    db: AsyncSession = Depends(get_db),
) -> SiteOut:
    """Met à jour un site existant."""
    site = await _get_site_or_404(db, site_id)
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(site, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un site avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(site)
    return SiteOut.model_validate(site)


@router.delete("/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_site(
    site_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un site s'il n'est référencé par aucun enregistrement."""
    site = await _get_site_or_404(db, site_id)
    await db.delete(site)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce site car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="site_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
