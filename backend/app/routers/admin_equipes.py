"""Endpoints CRUD d'administration pour les Équipes."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.departement import Departement
from app.models.team import Team
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.team import ManagerOptionOut, TeamCreate, TeamOut, TeamUpdate

router = APIRouter(
    prefix="/equipes",
    tags=["admin-equipes"],
    dependencies=[Depends(require_admin)],
)


def _format_manager_nom(manager: User | None) -> str | None:
    if manager is None:
        return None
    full_name = f"{manager.prenom} {manager.nom}".strip()
    return full_name or None


def _to_out(
    team: Team,
    departement_nom: str | None,
    manager: User | None,
) -> TeamOut:
    return TeamOut(
        id=team.id,
        code=team.code,
        nom=team.nom,
        description=team.description,
        departement_id=team.departement_id,
        departement_nom=departement_nom,
        couleur=team.couleur,
        date_cloture=team.date_cloture,
        manager_id=team.manager_id,
        manager_nom=_format_manager_nom(manager),
        effectif_cible=team.effectif_cible,
        created_at=team.created_at,
        updated_at=team.updated_at,
    )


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


async def _get_manager_or_404(db: AsyncSession, manager_id: int) -> User:
    result = await db.execute(select(User).where(User.id == manager_id))
    manager = result.scalar_one_or_none()
    if manager is None:
        raise AppError(404, "Responsable introuvable", "NOT_FOUND", field="manager_id")
    return manager


async def _get_team_or_404(db: AsyncSession, team_id: int) -> Team:
    result = await db.execute(select(Team).where(Team.id == team_id))
    team = result.scalar_one_or_none()
    if team is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="team_id")
    return team


@router.get("/managers", response_model=list[ManagerOptionOut])
async def list_manager_options(
    db: AsyncSession = Depends(get_db),
) -> list[ManagerOptionOut]:
    """Liste des utilisateurs actifs éligibles comme responsables d'équipe."""
    stmt = (
        select(User)
        .where(User.is_active.is_(True), User.date_depart.is_(None))
        .order_by(User.nom, User.prenom, User.id)
    )
    users = (await db.execute(stmt)).scalars().all()
    return [ManagerOptionOut.model_validate(user) for user in users]


@router.get("", response_model=PaginatedResponse[TeamOut])
async def list_equipes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    departement_id: int | None = Query(None),
    include_closed: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TeamOut]:
    """Liste paginée des équipes avec filtres, département et responsable joints."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Team.code.ilike(pattern), Team.nom.ilike(pattern)))
    if departement_id is not None:
        filters.append(Team.departement_id == departement_id)
    if not include_closed:
        filters.append(Team.date_cloture.is_(None))

    count_stmt = select(func.count(Team.id))
    items_stmt = (
        select(Team, Departement.nom, User)
        .join(Departement, Team.departement_id == Departement.id)
        .outerjoin(User, Team.manager_id == User.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Team.nom, Team.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_to_out(team, dept_nom, manager) for team, dept_nom, manager in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{team_id}", response_model=TeamOut)
async def get_equipe(
    team_id: int,
    db: AsyncSession = Depends(get_db),
) -> TeamOut:
    """Retourne le détail d'une équipe par son identifiant."""
    result = await db.execute(
        select(Team, Departement.nom, User)
        .join(Departement, Team.departement_id == Departement.id)
        .outerjoin(User, Team.manager_id == User.id)
        .where(Team.id == team_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="team_id")
    team, dept_nom, manager = row
    return _to_out(team, dept_nom, manager)


@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
async def create_equipe(
    payload: TeamCreate,
    db: AsyncSession = Depends(get_db),
) -> TeamOut:
    """Crée une nouvelle équipe rattachée à un département existant."""
    departement = await _get_departement_or_404(db, payload.departement_id)
    manager: User | None = None
    if payload.manager_id is not None:
        manager = await _get_manager_or_404(db, payload.manager_id)

    team = Team(**payload.model_dump())
    db.add(team)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une équipe avec ce code existe déjà dans ce département",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(team)
    return _to_out(team, departement.nom, manager)


@router.put("/{team_id}", response_model=TeamOut)
async def update_equipe(
    team_id: int,
    payload: TeamUpdate,
    db: AsyncSession = Depends(get_db),
) -> TeamOut:
    """Met à jour une équipe existante."""
    team = await _get_team_or_404(db, team_id)
    updates = payload.model_dump(exclude_unset=True)

    target_departement_id = updates.get("departement_id", team.departement_id)
    departement = await _get_departement_or_404(db, target_departement_id)

    target_manager_id = updates.get("manager_id", team.manager_id)
    manager: User | None = None
    if target_manager_id is not None:
        manager = await _get_manager_or_404(db, target_manager_id)

    for field_name, value in updates.items():
        setattr(team, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une équipe avec ce code existe déjà dans ce département",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(team)
    return _to_out(team, departement.nom, manager)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_equipe(
    team_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une équipe si elle n'est référencée par aucun enregistrement."""
    team = await _get_team_or_404(db, team_id)
    await db.delete(team)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer cette équipe car elle est référencée par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="team_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
