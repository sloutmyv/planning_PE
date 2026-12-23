"""Endpoints CRUD d'administration pour la Base Vie (chambres et affectations)."""
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_chambre import AffectationAgentChambre
from app.models.chambre import Chambre
from app.models.mise_a_blanc import MiseABlanc
from app.models.service import Service
from app.models.user import User
from app.schemas.base_vie import (
    AffectationAgentChambreCreate,
    AffectationAgentChambreOut,
    AffectationAgentChambreUpdate,
    ChambreCreate,
    ChambreOut,
    ChambreUpdate,
)
from app.schemas.common import PaginatedResponse, build_paginated
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    tags=["admin-base-vie"],
    dependencies=[Depends(require_admin)],
)


def _compute_status(
    date_debut: date, date_fin: date | None, today: date
) -> tuple[Literal["active", "upcoming", "past"], bool]:
    if date_fin is not None and date_fin < today:
        return "past", False
    if date_debut > today:
        return "upcoming", False
    return "active", True


def _apply_status_filter(
    filters: list[Any], status_filter: str, today: date
) -> None:
    if status_filter == "active":
        filters.extend(
            [
                AffectationAgentChambre.date_debut <= today,
                or_(
                    AffectationAgentChambre.date_fin.is_(None),
                    AffectationAgentChambre.date_fin >= today,
                ),
            ]
        )
    elif status_filter == "upcoming":
        filters.append(AffectationAgentChambre.date_debut > today)
    elif status_filter == "past":
        filters.extend(
            [
                AffectationAgentChambre.date_fin.is_not(None),
                AffectationAgentChambre.date_fin < today,
            ]
        )


def _chambre_to_out(
    chambre: Chambre, service_nom: str, service_code: str
) -> ChambreOut:
    return ChambreOut(
        id=chambre.id,
        nom=chambre.nom,
        service_id=chambre.service_id,
        service_nom=service_nom,
        service_code=service_code,
        actif=chambre.actif,
        created_at=chambre.created_at,
        updated_at=chambre.updated_at,
    )


def _aff_chambre_to_out(
    aff: AffectationAgentChambre,
    *,
    user_matricule: str,
    user_nom: str,
    user_prenom: str,
    service_id: int,
    service_nom: str,
    chambre_nom: str,
    today: date,
) -> AffectationAgentChambreOut:
    aff_status, active = _compute_status(aff.date_debut, aff.date_fin, today)
    return AffectationAgentChambreOut(
        id=aff.id,
        user_id=aff.user_id,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id,
        service_nom=service_nom,
        chambre_id=aff.chambre_id,
        chambre_nom=chambre_nom,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        status=aff_status,
        active=active,
        created_at=aff.created_at,
        updated_at=aff.updated_at,
    )


async def _get_service_or_404(
    db: AsyncSession, service_id: int, field: str = "service_id"
) -> Service:
    service = (
        await db.execute(select(Service).where(Service.id == service_id))
    ).scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field=field)
    return service


async def _get_chambre_or_404(
    db: AsyncSession, chambre_id: int, field: str = "chambre_id"
) -> Chambre:
    chambre = (
        await db.execute(select(Chambre).where(Chambre.id == chambre_id))
    ).scalar_one_or_none()
    if chambre is None:
        raise AppError(404, "Chambre introuvable", "NOT_FOUND", field=field)
    return chambre


async def _check_agent_chambre_overlap(
    db: AsyncSession,
    *,
    user_id: int,
    chambre_id: int,
    date_debut: date,
    date_fin: date | None,
    exclude_id: int | None = None,
) -> None:
    new_end = date_fin or date.max

    user_conditions = [
        AffectationAgentChambre.user_id == user_id,
        AffectationAgentChambre.date_debut <= new_end,
        or_(
            AffectationAgentChambre.date_fin.is_(None),
            AffectationAgentChambre.date_fin >= date_debut,
        ),
    ]
    if exclude_id is not None:
        user_conditions.append(AffectationAgentChambre.id != exclude_id)

    user_overlap = (
        await db.execute(
            select(AffectationAgentChambre.id).where(*user_conditions).limit(1)
        )
    ).scalar_one_or_none()
    if user_overlap is not None:
        raise AppError(
            409,
            "Cet agent est déjà affecté à une chambre sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )

    room_conditions = [
        AffectationAgentChambre.chambre_id == chambre_id,
        AffectationAgentChambre.date_debut <= new_end,
        or_(
            AffectationAgentChambre.date_fin.is_(None),
            AffectationAgentChambre.date_fin >= date_debut,
        ),
    ]
    if exclude_id is not None:
        room_conditions.append(AffectationAgentChambre.id != exclude_id)

    room_overlap = (
        await db.execute(
            select(AffectationAgentChambre.id).where(*room_conditions).limit(1)
        )
    ).scalar_one_or_none()
    if room_overlap is not None:
        raise AppError(
            409,
            "Cette chambre est déjà affectée à un agent sur cette période",
            "CONFLICT_OVERLAP",
            field="chambre_id",
        )


async def _commit_affectation_or_409(db: AsyncSession) -> None:
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        orig = getattr(exc, "orig", None)
        pgcode = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
        if pgcode == "23514":
            raise AppError(
                422,
                "La date de fin doit être postérieure ou égale à la date de début",
                "VALIDATION_ERROR",
                field="date_fin",
            ) from exc
        raise AppError(
            409,
            "Chevauchement d'affectation détecté sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        ) from exc


# ---------------------------------------------------------------------------
# Chambres
# ---------------------------------------------------------------------------


@router.get("/chambres", response_model=PaginatedResponse[ChambreOut])
async def list_chambres(
    service_id: int | None = Query(None),
    actif: bool | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ChambreOut]:
    """Liste paginée des chambres avec filtres et jointure service."""
    filters: list[Any] = []
    if service_id is not None:
        filters.append(Chambre.service_id == service_id)
    if actif is not None:
        filters.append(Chambre.actif == actif)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(Chambre.nom.ilike(pattern))

    count_stmt = select(func.count(Chambre.id))
    items_stmt = select(Chambre, Service.nom, Service.code).join(
        Service, Chambre.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Service.nom.asc(), Chambre.nom.asc(), Chambre.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_chambre_to_out(chambre, s_nom, s_code) for chambre, s_nom, s_code in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/chambres",
    response_model=ChambreOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_chambre(
    payload: ChambreCreate,
    db: AsyncSession = Depends(get_db),
) -> ChambreOut:
    """Crée une nouvelle chambre rattachée à un service."""
    service = await _get_service_or_404(db, payload.service_id)
    service_nom = service.nom
    service_code = service.code

    chambre = Chambre(**payload.model_dump())
    db.add(chambre)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une chambre avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(chambre)
    return _chambre_to_out(chambre, service_nom, service_code)


@router.get("/chambres/{chambre_id}", response_model=ChambreOut)
async def get_chambre(
    chambre_id: int,
    db: AsyncSession = Depends(get_db),
) -> ChambreOut:
    """Retourne le détail d'une chambre par son identifiant."""
    row = (
        await db.execute(
            select(Chambre, Service.nom, Service.code)
            .join(Service, Chambre.service_id == Service.id)
            .where(Chambre.id == chambre_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "Chambre introuvable", "NOT_FOUND", field="chambre_id")
    chambre, service_nom, service_code = row
    return _chambre_to_out(chambre, service_nom, service_code)


@router.put("/chambres/{chambre_id}", response_model=ChambreOut)
async def update_chambre(
    chambre_id: int,
    payload: ChambreUpdate,
    db: AsyncSession = Depends(get_db),
) -> ChambreOut:
    """Met à jour une chambre existante."""
    chambre = await _get_chambre_or_404(db, chambre_id)
    updates = payload.model_dump(exclude_unset=True)
    target_service_id = updates.get("service_id", chambre.service_id)
    service = await _get_service_or_404(db, target_service_id)
    service_nom = service.nom
    service_code = service.code

    for field_name, value in updates.items():
        setattr(chambre, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une chambre avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(chambre)
    return _chambre_to_out(chambre, service_nom, service_code)


@router.delete("/chambres/{chambre_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chambre(
    chambre_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une chambre si elle n'est référencée par aucune affectation ni mise à blanc."""
    chambre = await _get_chambre_or_404(db, chambre_id)

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentChambre.id)).where(
                    AffectationAgentChambre.chambre_id == chambre_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(
                    AffectationAgentChambre.id,
                    User.matricule,
                    User.prenom,
                    User.nom,
                )
                .join(User, AffectationAgentChambre.user_id == User.id)
                .where(AffectationAgentChambre.chambre_id == chambre_id)
                .order_by(
                    AffectationAgentChambre.date_debut,
                    AffectationAgentChambre.id,
                )
                .limit(10)
            )
        ).all()
    ]

    mab_count = int(
        (
            await db.execute(
                select(func.count(MiseABlanc.id)).where(
                    MiseABlanc.chambre_id == chambre_id
                )
            )
        ).scalar_one()
    )
    mab_rows = [
        (
            row.id,
            (
                f"{row.date.isoformat()} ({row.statut.value}) — "
                f"{row.matricule} {row.prenom} {row.nom}"
                if row.matricule
                else f"{row.date.isoformat()} ({row.statut.value})"
            ),
        )
        for row in (
            await db.execute(
                select(
                    MiseABlanc.id,
                    MiseABlanc.date,
                    MiseABlanc.statut,
                    User.matricule,
                    User.prenom,
                    User.nom,
                )
                .outerjoin(User, MiseABlanc.user_id == User.id)
                .where(MiseABlanc.chambre_id == chambre_id)
                .order_by(MiseABlanc.date, MiseABlanc.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="chambre",
        entity_id=chambre_id,
        field="chambre_id",
        can_close=False,
        links=[
            build_link_group(
                "affectations_agent_chambre",
                "Affectations agent → chambre",
                aff_rows,
                aff_count,
            ),
            build_link_group(
                "mises_a_blanc",
                "Mises à blanc",
                mab_rows,
                mab_count,
            ),
        ],
        detail="Impossible de supprimer cette chambre car elle est référencée par d'autres enregistrements",
    )

    await db.delete(chambre)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer cette chambre car elle est référencée par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="chambre_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Affectations Agent → Chambre
# ---------------------------------------------------------------------------


@router.get(
    "/affectations/agent-chambre",
    response_model=PaginatedResponse[AffectationAgentChambreOut],
)
async def list_agent_chambre_affectations(
    service_id: int | None = Query(None),
    user_id: int | None = Query(None),
    chambre_id: int | None = Query(None),
    status_filter: Literal["all", "active", "upcoming", "past"] = Query(
        "all", alias="status"
    ),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AffectationAgentChambreOut]:
    """Liste paginée et filtrée des affectations périodiques agent → chambre."""
    today = date.today()
    filters: list[Any] = []
    if service_id is not None:
        filters.append(Chambre.service_id == service_id)
    if user_id is not None:
        filters.append(AffectationAgentChambre.user_id == user_id)
    if chambre_id is not None:
        filters.append(AffectationAgentChambre.chambre_id == chambre_id)
    _apply_status_filter(filters, status_filter, today)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.matricule.ilike(pattern),
                User.nom.ilike(pattern),
                User.prenom.ilike(pattern),
                Chambre.nom.ilike(pattern),
            )
        )

    count_stmt = (
        select(func.count(AffectationAgentChambre.id))
        .join(User, AffectationAgentChambre.user_id == User.id)
        .join(Chambre, AffectationAgentChambre.chambre_id == Chambre.id)
        .join(Service, Chambre.service_id == Service.id)
    )
    items_stmt = (
        select(
            AffectationAgentChambre,
            User.matricule,
            User.nom,
            User.prenom,
            Service.id,
            Service.nom,
            Chambre.nom,
        )
        .join(User, AffectationAgentChambre.user_id == User.id)
        .join(Chambre, AffectationAgentChambre.chambre_id == Chambre.id)
        .join(Service, Chambre.service_id == Service.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(
            Service.nom.asc(),
            User.nom.asc(),
            User.prenom.asc(),
            AffectationAgentChambre.date_debut.desc(),
            AffectationAgentChambre.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[
            _aff_chambre_to_out(
                aff,
                user_matricule=u_mat,
                user_nom=u_nom,
                user_prenom=u_prenom,
                service_id=srv_id,
                service_nom=srv_nom,
                chambre_nom=chambre_nom,
                today=today,
            )
            for aff, u_mat, u_nom, u_prenom, srv_id, srv_nom, chambre_nom in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/affectations/agent-chambre",
    response_model=AffectationAgentChambreOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_chambre_affectation(
    payload: AffectationAgentChambreCreate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentChambreOut:
    """Crée une affectation périodique agent → chambre sans chevauchement (ni agent ni chambre)."""
    user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")
    if user.is_vacant_placeholder:
        raise AppError(
            422,
            "L'agent système Poste Vacant ne peut pas être affecté à une chambre",
            "VACANT_AGENT_NOT_ALLOWED",
            field="user_id",
        )

    chambre_row = (
        await db.execute(
            select(Chambre, Service)
            .join(Service, Chambre.service_id == Service.id)
            .where(Chambre.id == payload.chambre_id)
        )
    ).one_or_none()
    if chambre_row is None:
        raise AppError(
            404,
            "Chambre introuvable",
            "NOT_FOUND",
            field="chambre_id",
        )
    chambre, service = chambre_row

    await _check_agent_chambre_overlap(
        db,
        user_id=payload.user_id,
        chambre_id=payload.chambre_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    chambre_nom = chambre.nom

    aff = AffectationAgentChambre(
        user_id=payload.user_id,
        chambre_id=payload.chambre_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )
    db.add(aff)
    await _commit_affectation_or_409(db)
    await db.refresh(aff)
    return _aff_chambre_to_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        chambre_nom=chambre_nom,
        today=date.today(),
    )


@router.put(
    "/affectations/agent-chambre/{affectation_id}",
    response_model=AffectationAgentChambreOut,
)
async def update_agent_chambre_affectation(
    affectation_id: int,
    payload: AffectationAgentChambreUpdate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentChambreOut:
    """Met à jour une affectation périodique agent → chambre."""
    row = (
        await db.execute(
            select(AffectationAgentChambre, User, Chambre, Service)
            .join(User, AffectationAgentChambre.user_id == User.id)
            .join(Chambre, AffectationAgentChambre.chambre_id == Chambre.id)
            .join(Service, Chambre.service_id == Service.id)
            .where(AffectationAgentChambre.id == affectation_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="affectation_id"
        )
    aff, user, chambre, service = row

    updates = payload.model_dump(exclude_unset=True)
    target_chambre_id = updates.get("chambre_id", aff.chambre_id)
    if target_chambre_id != aff.chambre_id:
        chambre_row = (
            await db.execute(
                select(Chambre, Service)
                .join(Service, Chambre.service_id == Service.id)
                .where(Chambre.id == target_chambre_id)
            )
        ).one_or_none()
        if chambre_row is None:
            raise AppError(
                404,
                "Chambre introuvable",
                "NOT_FOUND",
                field="chambre_id",
            )
        chambre, service = chambre_row

    new_debut = updates.get("date_debut", aff.date_debut)
    new_fin = updates["date_fin"] if "date_fin" in updates else aff.date_fin
    if new_fin is not None and new_fin < new_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    await _check_agent_chambre_overlap(
        db,
        user_id=aff.user_id,
        chambre_id=target_chambre_id,
        date_debut=new_debut,
        date_fin=new_fin,
        exclude_id=affectation_id,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    chambre_nom = chambre.nom

    aff.chambre_id = target_chambre_id
    aff.date_debut = new_debut
    aff.date_fin = new_fin

    await _commit_affectation_or_409(db)
    await db.refresh(aff)
    return _aff_chambre_to_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        chambre_nom=chambre_nom,
        today=date.today(),
    )


@router.delete(
    "/affectations/agent-chambre/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_agent_chambre_affectation(
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation périodique agent → chambre."""
    aff = (
        await db.execute(
            select(AffectationAgentChambre).where(
                AffectationAgentChambre.id == affectation_id
            )
        )
    ).scalar_one_or_none()
    if aff is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="affectation_id"
        )
    await db.delete(aff)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
