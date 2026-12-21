"""Endpoints CRUD d'administration pour les Agents (Users)."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.departement import Departement
from app.models.site import Site
from app.models.team import Team
from app.models.user import TypeAgent, User, UserRole, UserStatut
from app.schemas.agent import AgentCreate, AgentOut, AgentUpdate
from app.schemas.common import PaginatedResponse, build_paginated

router = APIRouter(
    prefix="/agents",
    tags=["admin-agents"],
    dependencies=[Depends(require_admin)],
)


def _to_out(
    user: User,
    site_nom: str | None,
    departement_nom: str | None,
    equipe_nom: str | None,
) -> AgentOut:
    return AgentOut(
        id=user.id,
        matricule=user.matricule,
        nom=user.nom,
        prenom=user.prenom,
        email=user.email,
        telephone=user.telephone,
        role=user.role,
        statut=user.statut,
        type_agent=user.type_agent,
        manager=user.manager,
        cadre=user.cadre,
        acces_planning=user.acces_planning,
        eligible_derogation_60h=user.eligible_derogation_60h,
        quotite=user.quotite,
        contrat_heures=user.contrat_heures,
        is_cadre_astreinte=user.is_cadre_astreinte,
        is_chef_centrale=user.is_chef_centrale,
        is_delegataire_chef=user.is_delegataire_chef,
        is_top5=user.is_top5,
        date_depart=user.date_depart,
        site_id=user.site_id,
        site_nom=site_nom,
        departement_id=user.departement_id,
        departement_nom=departement_nom,
        equipe_id=user.equipe_id,
        equipe_nom=equipe_nom,
        is_local_account=user.is_local_account,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _raise_duplicate_error(exc: IntegrityError) -> None:
    err_msg = str(exc.orig or exc).lower()
    if "email" in err_msg:
        raise AppError(
            409,
            "Un agent avec cette adresse e-mail existe déjà",
            "CONFLICT_DUPLICATE",
            field="email",
        ) from exc
    if "matricule" in err_msg:
        raise AppError(
            409,
            "Un agent avec ce matricule existe déjà",
            "CONFLICT_DUPLICATE",
            field="matricule",
        ) from exc
    raise AppError(
        409,
        "Un agent avec ce matricule ou cette adresse e-mail existe déjà",
        "CONFLICT_DUPLICATE",
        field="matricule",
    ) from exc


async def _validate_fks(
    db: AsyncSession,
    site_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
) -> None:
    if site_id is not None:
        exists = (
            await db.execute(select(Site.id).where(Site.id == site_id))
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(404, "Site introuvable", "NOT_FOUND", field="site_id")
    if departement_id is not None:
        exists = (
            await db.execute(
                select(Departement.id).where(Departement.id == departement_id)
            )
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(
                404,
                "Département introuvable",
                "NOT_FOUND",
                field="departement_id",
            )
    if equipe_id is not None:
        exists = (
            await db.execute(select(Team.id).where(Team.id == equipe_id))
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")


async def _get_agent_or_404(db: AsyncSession, agent_id: int) -> User:
    result = await db.execute(select(User).where(User.id == agent_id))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="agent_id")
    return agent


async def _load_agent_out(db: AsyncSession, user_id: int) -> AgentOut:
    result = await db.execute(
        select(User, Site.nom, Departement.nom, Team.nom)
        .outerjoin(Site, User.site_id == Site.id)
        .outerjoin(Departement, User.departement_id == Departement.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .where(User.id == user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="agent_id")
    user, site_nom, departement_nom, equipe_nom = row
    return _to_out(user, site_nom, departement_nom, equipe_nom)


@router.get("", response_model=PaginatedResponse[AgentOut])
async def list_agents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    include_departed: bool = Query(False),
    statut: UserStatut | None = Query(None),
    type_agent: TypeAgent | None = Query(None),
    role: UserRole | None = Query(None),
    site_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AgentOut]:
    """Liste paginée des agents avec recherche, filtres et libellés joints."""
    filters = []
    if not include_departed:
        filters.append(User.date_depart.is_(None))
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.matricule.ilike(pattern),
                User.nom.ilike(pattern),
                User.prenom.ilike(pattern),
                User.email.ilike(pattern),
            )
        )
    if statut is not None:
        filters.append(User.statut == statut)
    if type_agent is not None:
        filters.append(User.type_agent == type_agent)
    if role is not None:
        filters.append(User.role == role)
    if site_id is not None:
        filters.append(User.site_id == site_id)
    if departement_id is not None:
        filters.append(User.departement_id == departement_id)
    if equipe_id is not None:
        filters.append(User.equipe_id == equipe_id)

    count_stmt = select(func.count(User.id))
    items_stmt = (
        select(User, Site.nom, Departement.nom, Team.nom)
        .outerjoin(Site, User.site_id == Site.id)
        .outerjoin(Departement, User.departement_id == Departement.id)
        .outerjoin(Team, User.equipe_id == Team.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(User.nom, User.prenom, User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[
            _to_out(user, site_nom, departement_nom, equipe_nom)
            for user, site_nom, departement_nom, equipe_nom in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
) -> AgentOut:
    """Retourne le détail d'un agent par son identifiant."""
    return await _load_agent_out(db, agent_id)


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreate,
    db: AsyncSession = Depends(get_db),
) -> AgentOut:
    """Crée un nouvel agent."""
    await _validate_fks(db, payload.site_id, payload.departement_id, payload.equipe_id)

    agent = User(**payload.model_dump())
    db.add(agent)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        _raise_duplicate_error(exc)
    await db.refresh(agent)
    return await _load_agent_out(db, agent.id)


@router.put("/{agent_id}", response_model=AgentOut)
async def update_agent(
    agent_id: int,
    payload: AgentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> AgentOut:
    """Met à jour un agent existant."""
    agent = await _get_agent_or_404(db, agent_id)
    updates = payload.model_dump(exclude_unset=True)

    if agent.id == current_user.id:
        removes_admin = "role" in updates and updates["role"] != UserRole.admin
        deactivates = "is_active" in updates and updates["is_active"] is False
        sets_depart = "date_depart" in updates and updates["date_depart"] is not None
        if removes_admin or deactivates or sets_depart:
            raise AppError(
                409,
                "Impossible de retirer vos propres droits administrateur ou de désactiver votre propre compte",
                "CANNOT_LOCK_SELF",
            )

    await _validate_fks(
        db,
        updates.get("site_id") if "site_id" in updates else None,
        updates.get("departement_id") if "departement_id" in updates else None,
        updates.get("equipe_id") if "equipe_id" in updates else None,
    )

    for field_name, value in updates.items():
        setattr(agent, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        _raise_duplicate_error(exc)
    await db.refresh(agent)
    return await _load_agent_out(db, agent.id)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> Response:
    """Supprime un agent s'il n'est pas référencé par d'autres enregistrements."""
    agent = await _get_agent_or_404(db, agent_id)
    if agent.id == current_user.id:
        raise AppError(
            409,
            "Impossible de supprimer votre propre compte",
            "CANNOT_DELETE_SELF",
        )

    await db.delete(agent)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer cet agent car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="agent_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
