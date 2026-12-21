"""Endpoints CRUD d'administration pour les Départements."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.departement import Departement
from app.models.site import Site
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.departement import (
    DepartementCreate,
    DepartementOut,
    DepartementUpdate,
)

router = APIRouter(
    prefix="/departements",
    tags=["admin-departements"],
    dependencies=[Depends(require_admin)],
)


def _to_out(departement: Departement, site_nom: str | None) -> DepartementOut:
    return DepartementOut(
        id=departement.id,
        code=departement.code,
        nom=departement.nom,
        site_id=departement.site_id,
        site_nom=site_nom,
        couleur=departement.couleur,
        date_cloture=departement.date_cloture,
        created_at=departement.created_at,
        updated_at=departement.updated_at,
    )


async def _get_site_or_404(db: AsyncSession, site_id: int) -> Site:
    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise AppError(404, "Site introuvable", "NOT_FOUND", field="site_id")
    return site


async def _get_departement_or_404(db: AsyncSession, departement_id: int) -> Departement:
    result = await db.execute(
        select(Departement).where(Departement.id == departement_id)
    )
    departement = result.scalar_one_or_none()
    if departement is None:
        raise AppError(
            404, "Département introuvable", "NOT_FOUND", field="departement_id"
        )
    return departement


@router.get("", response_model=PaginatedResponse[DepartementOut])
async def list_departements(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    site_id: int | None = Query(None),
    include_closed: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DepartementOut]:
    """Liste paginée des départements avec filtres et nom du site joint."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(Departement.code.ilike(pattern), Departement.nom.ilike(pattern))
        )
    if site_id is not None:
        filters.append(Departement.site_id == site_id)
    if not include_closed:
        filters.append(Departement.date_cloture.is_(None))

    count_stmt = select(func.count(Departement.id))
    items_stmt = select(Departement, Site.nom).join(Site, Departement.site_id == Site.id)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Departement.nom, Departement.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_to_out(departement, site_nom) for departement, site_nom in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{departement_id}", response_model=DepartementOut)
async def get_departement(
    departement_id: int,
    db: AsyncSession = Depends(get_db),
) -> DepartementOut:
    """Retourne le détail d'un département par son identifiant."""
    result = await db.execute(
        select(Departement, Site.nom)
        .join(Site, Departement.site_id == Site.id)
        .where(Departement.id == departement_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Département introuvable", "NOT_FOUND", field="departement_id"
        )
    departement, site_nom = row
    return _to_out(departement, site_nom)


@router.post("", response_model=DepartementOut, status_code=status.HTTP_201_CREATED)
async def create_departement(
    payload: DepartementCreate,
    db: AsyncSession = Depends(get_db),
) -> DepartementOut:
    """Crée un nouveau département rattaché à un site existant."""
    site = await _get_site_or_404(db, payload.site_id)
    departement = Departement(**payload.model_dump())
    db.add(departement)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un département avec ce code existe déjà sur ce site",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(departement)
    return _to_out(departement, site.nom)


@router.put("/{departement_id}", response_model=DepartementOut)
async def update_departement(
    departement_id: int,
    payload: DepartementUpdate,
    db: AsyncSession = Depends(get_db),
) -> DepartementOut:
    """Met à jour un département existant."""
    departement = await _get_departement_or_404(db, departement_id)
    updates = payload.model_dump(exclude_unset=True)

    target_site_id = updates.get("site_id", departement.site_id)
    site = await _get_site_or_404(db, target_site_id)

    for field_name, value in updates.items():
        setattr(departement, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un département avec ce code existe déjà sur ce site",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(departement)
    return _to_out(departement, site.nom)


@router.delete("/{departement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_departement(
    departement_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un département s'il n'est référencé par aucun enregistrement."""
    departement = await _get_departement_or_404(db, departement_id)
    await db.delete(departement)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce département car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="departement_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
