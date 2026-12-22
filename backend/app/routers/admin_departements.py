"""Endpoints CRUD d'administration pour les Départements."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.departement import Departement
from app.models.service import Service
from app.models.team import Team
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.departement import (
    DepartementCreate,
    DepartementDetachLinksRequest,
    DepartementOut,
    DepartementUpdate,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/departements",
    tags=["admin-departements"],
    dependencies=[Depends(require_admin)],
)


def _to_out(departement: Departement, service_nom: str | None) -> DepartementOut:
    return DepartementOut(
        id=departement.id,
        code=departement.code,
        nom=departement.nom,
        service_id=departement.service_id,
        service_nom=service_nom,
        ordre=departement.ordre,
        date_cloture=departement.date_cloture,
        created_at=departement.created_at,
        updated_at=departement.updated_at,
    )


async def _get_service_or_404(db: AsyncSession, service_id: int) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
    return service


async def _get_departement_or_404(
    db: AsyncSession, departement_id: int, field: str = "departement_id"
) -> Departement:
    result = await db.execute(
        select(Departement).where(Departement.id == departement_id)
    )
    departement = result.scalar_one_or_none()
    if departement is None:
        raise AppError(404, "Département introuvable", "NOT_FOUND", field=field)
    return departement


@router.get("", response_model=PaginatedResponse[DepartementOut])
async def list_departements(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    service_id: int | None = Query(None),
    include_closed: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DepartementOut]:
    """Liste paginée des départements avec filtres et nom du service joint."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(Departement.code.ilike(pattern), Departement.nom.ilike(pattern))
        )
    if service_id is not None:
        filters.append(Departement.service_id == service_id)
    if not include_closed:
        filters.append(Departement.date_cloture.is_(None))

    count_stmt = select(func.count(Departement.id))
    items_stmt = select(Departement, Service.nom).join(
        Service, Departement.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(
            Service.nom.asc(),
            Departement.ordre.asc(),
            Departement.nom.asc(),
            Departement.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_to_out(departement, service_nom) for departement, service_nom in rows],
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
        select(Departement, Service.nom)
        .join(Service, Departement.service_id == Service.id)
        .where(Departement.id == departement_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Département introuvable", "NOT_FOUND", field="departement_id"
        )
    departement, service_nom = row
    return _to_out(departement, service_nom)


@router.post("", response_model=DepartementOut, status_code=status.HTTP_201_CREATED)
async def create_departement(
    payload: DepartementCreate,
    db: AsyncSession = Depends(get_db),
) -> DepartementOut:
    """Crée un nouveau département rattaché à un service existant."""
    service = await _get_service_or_404(db, payload.service_id)
    departement = Departement(**payload.model_dump())
    db.add(departement)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un département avec ce code existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(departement)
    return _to_out(departement, service.nom)


@router.put("/{departement_id}", response_model=DepartementOut)
async def update_departement(
    departement_id: int,
    payload: DepartementUpdate,
    db: AsyncSession = Depends(get_db),
) -> DepartementOut:
    """Met à jour un département existant."""
    departement = await _get_departement_or_404(db, departement_id)
    updates = payload.model_dump(exclude_unset=True)

    target_service_id = updates.get("service_id", departement.service_id)
    service = await _get_service_or_404(db, target_service_id)

    for field_name, value in updates.items():
        setattr(departement, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un département avec ce code existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(departement)
    return _to_out(departement, service.nom)


@router.delete("/{departement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_departement(
    departement_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un département s'il n'est référencé par aucun enregistrement."""
    departement = await _get_departement_or_404(db, departement_id)

    team_count = int(
        (
            await db.execute(
                select(func.count(Team.id)).where(
                    Team.departement_id == departement_id
                )
            )
        ).scalar_one()
    )
    team_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Team.id, Team.nom)
                .where(Team.departement_id == departement_id)
                .order_by(Team.nom, Team.id)
                .limit(10)
            )
        ).all()
    ]

    user_count = int(
        (
            await db.execute(
                select(func.count(User.id)).where(
                    User.departement_id == departement_id
                )
            )
        ).scalar_one()
    )
    user_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(User.id, User.matricule, User.prenom, User.nom)
                .where(User.departement_id == departement_id)
                .order_by(User.nom, User.prenom, User.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="departement",
        entity_id=departement_id,
        field="departement_id",
        can_close=True,
        links=[
            build_link_group("teams", "Équipes", team_rows, team_count),
            build_link_group("users", "Agents", user_rows, user_count),
        ],
        detail="Impossible de supprimer ce département car il est référencé par d'autres enregistrements",
    )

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


@router.post("/{departement_id}/detach-links")
async def detach_departement_links(
    departement_id: int,
    payload: DepartementDetachLinksRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Réaffecte les équipes et agents d'un département vers un département cible."""
    await _get_departement_or_404(db, departement_id)
    if payload.target_departement_id == departement_id:
        raise AppError(
            422,
            "Le département cible doit être différent du département source",
            "VALIDATION_ERROR",
            field="target_departement_id",
        )
    target = await _get_departement_or_404(
        db, payload.target_departement_id, field="target_departement_id"
    )

    team_res = await db.execute(
        update(Team)
        .where(Team.departement_id == departement_id)
        .values(departement_id=target.id)
    )
    user_res = await db.execute(
        update(User)
        .where(User.departement_id == departement_id)
        .values(departement_id=target.id, service_id=target.service_id)
    )

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une équipe avec ce nom existe déjà dans le département cible",
            "CONFLICT_DUPLICATE",
            field="target_departement_id",
        ) from exc

    return {
        "moved": {
            "teams": int(team_res.rowcount or 0),
            "users": int(user_res.rowcount or 0),
        }
    }
