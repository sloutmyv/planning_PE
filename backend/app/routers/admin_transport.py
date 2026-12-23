"""Endpoints CRUD d'administration pour les référentiels Transport (Bloc 6.1)."""
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.arret_navette import ArretNavette
from app.models.service import Service
from app.models.trajet import DirectionTrajet, Trajet
from app.models.transport import Transport
from app.models.transport_config import TransportConfig
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.transport import (
    AffectationAgentArretCreate,
    AffectationAgentArretOut,
    AffectationAgentArretUpdate,
    ArretNavetteCreate,
    ArretNavetteOut,
    ArretNavetteUpdate,
    TrajetArretDetailOut,
    TrajetCreate,
    TrajetOut,
    TrajetUpdate,
    TransportConfigOut,
    TransportConfigUpsert,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    tags=["admin-transport"],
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
                AffectationAgentArret.date_debut <= today,
                or_(
                    AffectationAgentArret.date_fin.is_(None),
                    AffectationAgentArret.date_fin >= today,
                ),
            ]
        )
    elif status_filter == "upcoming":
        filters.append(AffectationAgentArret.date_debut > today)
    elif status_filter == "past":
        filters.extend(
            [
                AffectationAgentArret.date_fin.is_not(None),
                AffectationAgentArret.date_fin < today,
            ]
        )


def _arret_to_out(
    arret: ArretNavette, service_nom: str, service_code: str
) -> ArretNavetteOut:
    return ArretNavetteOut(
        id=arret.id,
        nom=arret.nom,
        adresse=arret.adresse,
        service_id=arret.service_id,
        service_nom=service_nom,
        service_code=service_code,
        actif=arret.actif,
        created_at=arret.created_at,
        updated_at=arret.updated_at,
    )


def _trajet_to_out(
    trajet: Trajet,
    service_nom: str,
    arrets_by_id: dict[int, ArretNavette],
) -> TrajetOut:
    arrets_ordonnes = list(trajet.arrets_ordonnes or [])
    arrets_details = [
        TrajetArretDetailOut(id=arret.id, nom=arret.nom, actif=arret.actif)
        for aid in arrets_ordonnes
        if (arret := arrets_by_id.get(aid)) is not None
    ]
    return TrajetOut(
        id=trajet.id,
        nom=trajet.nom,
        direction=trajet.direction,
        arrets_ordonnes=arrets_ordonnes,
        arrets_details=arrets_details,
        heure_depart=trajet.heure_depart,
        service_id=trajet.service_id,
        service_nom=service_nom,
        actif=trajet.actif,
        created_at=trajet.created_at,
        updated_at=trajet.updated_at,
    )


def _aff_arret_to_out(
    aff: AffectationAgentArret,
    *,
    user_matricule: str,
    user_nom: str,
    user_prenom: str,
    service_id: int,
    service_nom: str,
    arret_navette_nom: str,
    today: date,
) -> AffectationAgentArretOut:
    aff_status, active = _compute_status(aff.date_debut, aff.date_fin, today)
    return AffectationAgentArretOut(
        id=aff.id,
        user_id=aff.user_id,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id,
        service_nom=service_nom,
        arret_navette_id=aff.arret_navette_id,
        arret_navette_nom=arret_navette_nom,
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


async def _get_arret_or_404(
    db: AsyncSession, arret_id: int, field: str = "arret_id"
) -> ArretNavette:
    arret = (
        await db.execute(select(ArretNavette).where(ArretNavette.id == arret_id))
    ).scalar_one_or_none()
    if arret is None:
        raise AppError(404, "Arrêt navette introuvable", "NOT_FOUND", field=field)
    return arret


async def _get_trajet_or_404(
    db: AsyncSession, trajet_id: int, field: str = "trajet_id"
) -> Trajet:
    trajet = (
        await db.execute(select(Trajet).where(Trajet.id == trajet_id))
    ).scalar_one_or_none()
    if trajet is None:
        raise AppError(404, "Trajet introuvable", "NOT_FOUND", field=field)
    return trajet


async def _validate_trajet_arrets(
    db: AsyncSession,
    arrets_ordonnes: list[int],
    service_id: int,
) -> tuple[Service, dict[int, ArretNavette]]:
    service = await _get_service_or_404(db, service_id)
    if not arrets_ordonnes:
        return service, {}

    rows = (
        (
            await db.execute(
                select(ArretNavette).where(ArretNavette.id.in_(arrets_ordonnes))
            )
        )
        .scalars()
        .all()
    )
    arrets_by_id = {arret.id: arret for arret in rows}

    missing_ids = [aid for aid in arrets_ordonnes if aid not in arrets_by_id]
    if missing_ids:
        raise AppError(
            404,
            f"Arrêt navette introuvable : {missing_ids}",
            "NOT_FOUND",
            field="arrets_ordonnes",
        )

    for aid in arrets_ordonnes:
        arret = arrets_by_id[aid]
        if arret.service_id != service_id:
            raise AppError(
                422,
                f"L'arrêt navette '{arret.nom}' (id={arret.id}) n'appartient pas au service sélectionné",
                "ARRET_SERVICE_MISMATCH",
                field="arrets_ordonnes",
            )

    return service, arrets_by_id


async def _check_agent_arret_overlap(
    db: AsyncSession,
    *,
    user_id: int,
    date_debut: date,
    date_fin: date | None,
    exclude_id: int | None = None,
) -> None:
    new_end = date_fin or date.max
    conditions = [
        AffectationAgentArret.user_id == user_id,
        AffectationAgentArret.date_debut <= new_end,
        or_(
            AffectationAgentArret.date_fin.is_(None),
            AffectationAgentArret.date_fin >= date_debut,
        ),
    ]
    if exclude_id is not None:
        conditions.append(AffectationAgentArret.id != exclude_id)

    overlap = (
        await db.execute(select(AffectationAgentArret.id).where(*conditions).limit(1))
    ).scalar_one_or_none()
    if overlap is not None:
        raise AppError(
            409,
            "Cet agent est déjà affecté à un arrêt navette sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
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
# Arrêts navette
# ---------------------------------------------------------------------------


@router.get("/arrets-navette", response_model=PaginatedResponse[ArretNavetteOut])
async def list_arrets_navette(
    service_id: int | None = Query(None),
    actif: bool | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ArretNavetteOut]:
    """Liste paginée des arrêts navette avec filtres et jointure service."""
    filters: list[Any] = []
    if service_id is not None:
        filters.append(ArretNavette.service_id == service_id)
    if actif is not None:
        filters.append(ArretNavette.actif == actif)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                ArretNavette.nom.ilike(pattern),
                ArretNavette.adresse.ilike(pattern),
            )
        )

    count_stmt = select(func.count(ArretNavette.id))
    items_stmt = select(ArretNavette, Service.nom, Service.code).join(
        Service, ArretNavette.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Service.nom.asc(), ArretNavette.nom.asc(), ArretNavette.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_arret_to_out(arret, s_nom, s_code) for arret, s_nom, s_code in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/arrets-navette",
    response_model=ArretNavetteOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_arret_navette(
    payload: ArretNavetteCreate,
    db: AsyncSession = Depends(get_db),
) -> ArretNavetteOut:
    """Crée un nouvel arrêt navette rattaché à un service."""
    service = await _get_service_or_404(db, payload.service_id)
    service_nom = service.nom
    service_code = service.code

    arret = ArretNavette(**payload.model_dump())
    db.add(arret)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un arrêt navette avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(arret)
    return _arret_to_out(arret, service_nom, service_code)


@router.get("/arrets-navette/{arret_id}", response_model=ArretNavetteOut)
async def get_arret_navette(
    arret_id: int,
    db: AsyncSession = Depends(get_db),
) -> ArretNavetteOut:
    """Retourne le détail d'un arrêt navette par son identifiant."""
    row = (
        await db.execute(
            select(ArretNavette, Service.nom, Service.code)
            .join(Service, ArretNavette.service_id == Service.id)
            .where(ArretNavette.id == arret_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "Arrêt navette introuvable", "NOT_FOUND", field="arret_id")
    arret, service_nom, service_code = row
    return _arret_to_out(arret, service_nom, service_code)


@router.put("/arrets-navette/{arret_id}", response_model=ArretNavetteOut)
async def update_arret_navette(
    arret_id: int,
    payload: ArretNavetteUpdate,
    db: AsyncSession = Depends(get_db),
) -> ArretNavetteOut:
    """Met à jour un arrêt navette existant."""
    arret = await _get_arret_or_404(db, arret_id)
    updates = payload.model_dump(exclude_unset=True)
    target_service_id = updates.get("service_id", arret.service_id)
    service = await _get_service_or_404(db, target_service_id)
    service_nom = service.nom
    service_code = service.code

    for field_name, value in updates.items():
        setattr(arret, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un arrêt navette avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(arret)
    return _arret_to_out(arret, service_nom, service_code)


@router.delete("/arrets-navette/{arret_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_arret_navette(
    arret_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un arrêt navette s'il n'est référencé par aucune affectation ni aucun trajet."""
    arret = await _get_arret_or_404(db, arret_id)

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentArret.id)).where(
                    AffectationAgentArret.arret_navette_id == arret_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(
                    AffectationAgentArret.id,
                    User.matricule,
                    User.prenom,
                    User.nom,
                )
                .join(User, AffectationAgentArret.user_id == User.id)
                .where(AffectationAgentArret.arret_navette_id == arret_id)
                .order_by(AffectationAgentArret.date_debut, AffectationAgentArret.id)
                .limit(10)
            )
        ).all()
    ]

    trajets = (
        await db.execute(
            select(Trajet.id, Trajet.nom, Trajet.arrets_ordonnes).order_by(
                Trajet.nom, Trajet.id
            )
        )
    ).all()
    matching_trajets = [
        (trajet_id, trajet_nom)
        for trajet_id, trajet_nom, arrets_ordonnes in trajets
        if arret_id in (arrets_ordonnes or [])
    ]

    transport_count = int(
        (
            await db.execute(
                select(func.count(Transport.id)).where(
                    Transport.arret_navette_id == arret_id
                )
            )
        ).scalar_one()
    )
    transport_rows = [
        (
            row.id,
            f"{row.date.isoformat()} ({row.type.value}) — {row.matricule} {row.prenom} {row.nom}",
        )
        for row in (
            await db.execute(
                select(
                    Transport.id,
                    Transport.date,
                    Transport.type,
                    User.matricule,
                    User.prenom,
                    User.nom,
                )
                .join(User, Transport.user_id == User.id)
                .where(Transport.arret_navette_id == arret_id)
                .order_by(Transport.date, Transport.type, Transport.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="arret_navette",
        entity_id=arret_id,
        field="arret_id",
        can_close=False,
        links=[
            build_link_group(
                "affectations_agent_arret",
                "Affectations agent → arrêt",
                aff_rows,
                aff_count,
            ),
            build_link_group(
                "trajets",
                "Trajets",
                matching_trajets,
                len(matching_trajets),
            ),
            build_link_group(
                "transports",
                "Transports",
                transport_rows,
                transport_count,
            ),
        ],
        detail="Impossible de supprimer cet arrêt navette car il est référencé par d'autres enregistrements",
    )

    await db.delete(arret)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer cet arrêt navette car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="arret_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Trajets
# ---------------------------------------------------------------------------


@router.get("/trajets", response_model=PaginatedResponse[TrajetOut])
async def list_trajets(
    service_id: int | None = Query(None),
    direction: DirectionTrajet | None = Query(None),
    actif: bool | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TrajetOut]:
    """Liste paginée des trajets navette avec détail ordonné des arrêts."""
    filters: list[Any] = []
    if service_id is not None:
        filters.append(Trajet.service_id == service_id)
    if direction is not None:
        filters.append(Trajet.direction == direction)
    if actif is not None:
        filters.append(Trajet.actif == actif)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(Trajet.nom.ilike(pattern))

    count_stmt = select(func.count(Trajet.id))
    items_stmt = select(Trajet, Service.nom).join(
        Service, Trajet.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Service.nom.asc(), Trajet.nom.asc(), Trajet.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()

    all_arret_ids = {
        aid
        for trajet, _ in rows
        for aid in (trajet.arrets_ordonnes or [])
    }
    arrets_by_id: dict[int, ArretNavette] = {}
    if all_arret_ids:
        arrets = (
            (
                await db.execute(
                    select(ArretNavette).where(ArretNavette.id.in_(all_arret_ids))
                )
            )
            .scalars()
            .all()
        )
        arrets_by_id = {arret.id: arret for arret in arrets}

    return build_paginated(
        items=[
            _trajet_to_out(trajet, service_nom, arrets_by_id)
            for trajet, service_nom in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/trajets",
    response_model=TrajetOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_trajet(
    payload: TrajetCreate,
    db: AsyncSession = Depends(get_db),
) -> TrajetOut:
    """Crée un nouveau trajet navette rattaché à un service."""
    service, arrets_by_id = await _validate_trajet_arrets(
        db, payload.arrets_ordonnes, payload.service_id
    )
    service_nom = service.nom

    trajet = Trajet(**payload.model_dump())
    db.add(trajet)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un trajet avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(trajet)
    return _trajet_to_out(trajet, service_nom, arrets_by_id)


@router.get("/trajets/{trajet_id}", response_model=TrajetOut)
async def get_trajet(
    trajet_id: int,
    db: AsyncSession = Depends(get_db),
) -> TrajetOut:
    """Retourne le détail d'un trajet navette par son identifiant."""
    row = (
        await db.execute(
            select(Trajet, Service.nom)
            .join(Service, Trajet.service_id == Service.id)
            .where(Trajet.id == trajet_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "Trajet introuvable", "NOT_FOUND", field="trajet_id")
    trajet, service_nom = row

    arret_ids = list(trajet.arrets_ordonnes or [])
    arrets_by_id: dict[int, ArretNavette] = {}
    if arret_ids:
        arrets = (
            (
                await db.execute(
                    select(ArretNavette).where(ArretNavette.id.in_(arret_ids))
                )
            )
            .scalars()
            .all()
        )
        arrets_by_id = {arret.id: arret for arret in arrets}

    return _trajet_to_out(trajet, service_nom, arrets_by_id)


@router.put("/trajets/{trajet_id}", response_model=TrajetOut)
async def update_trajet(
    trajet_id: int,
    payload: TrajetUpdate,
    db: AsyncSession = Depends(get_db),
) -> TrajetOut:
    """Met à jour un trajet navette existant."""
    trajet = await _get_trajet_or_404(db, trajet_id)
    updates = payload.model_dump(exclude_unset=True)

    new_service_id = updates.get("service_id", trajet.service_id)
    new_arrets = updates.get("arrets_ordonnes", list(trajet.arrets_ordonnes or []))
    service, arrets_by_id = await _validate_trajet_arrets(
        db, new_arrets, new_service_id
    )
    service_nom = service.nom

    for field_name, value in updates.items():
        setattr(trajet, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un trajet avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(trajet)
    return _trajet_to_out(trajet, service_nom, arrets_by_id)


@router.delete("/trajets/{trajet_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_trajet(
    trajet_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un trajet navette."""
    trajet = await _get_trajet_or_404(db, trajet_id)
    await db.delete(trajet)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Affectations Agent → Arrêt
# ---------------------------------------------------------------------------


@router.get(
    "/affectations/agent-arret",
    response_model=PaginatedResponse[AffectationAgentArretOut],
)
async def list_agent_arret_affectations(
    service_id: int | None = Query(None),
    user_id: int | None = Query(None),
    arret_navette_id: int | None = Query(None),
    status_filter: Literal["all", "active", "upcoming", "past"] = Query(
        "all", alias="status"
    ),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AffectationAgentArretOut]:
    """Liste paginée et filtrée des affectations périodiques agent → arrêt navette."""
    today = date.today()
    filters: list[Any] = []
    if service_id is not None:
        filters.append(ArretNavette.service_id == service_id)
    if user_id is not None:
        filters.append(AffectationAgentArret.user_id == user_id)
    if arret_navette_id is not None:
        filters.append(AffectationAgentArret.arret_navette_id == arret_navette_id)
    _apply_status_filter(filters, status_filter, today)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.matricule.ilike(pattern),
                User.nom.ilike(pattern),
                User.prenom.ilike(pattern),
                ArretNavette.nom.ilike(pattern),
            )
        )

    count_stmt = (
        select(func.count(AffectationAgentArret.id))
        .join(User, AffectationAgentArret.user_id == User.id)
        .join(
            ArretNavette,
            AffectationAgentArret.arret_navette_id == ArretNavette.id,
        )
        .join(Service, ArretNavette.service_id == Service.id)
    )
    items_stmt = (
        select(
            AffectationAgentArret,
            User.matricule,
            User.nom,
            User.prenom,
            Service.id,
            Service.nom,
            ArretNavette.nom,
        )
        .join(User, AffectationAgentArret.user_id == User.id)
        .join(
            ArretNavette,
            AffectationAgentArret.arret_navette_id == ArretNavette.id,
        )
        .join(Service, ArretNavette.service_id == Service.id)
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
            AffectationAgentArret.date_debut.desc(),
            AffectationAgentArret.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[
            _aff_arret_to_out(
                aff,
                user_matricule=u_mat,
                user_nom=u_nom,
                user_prenom=u_prenom,
                service_id=srv_id,
                service_nom=srv_nom,
                arret_navette_nom=arret_nom,
                today=today,
            )
            for aff, u_mat, u_nom, u_prenom, srv_id, srv_nom, arret_nom in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/affectations/agent-arret",
    response_model=AffectationAgentArretOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_arret_affectation(
    payload: AffectationAgentArretCreate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentArretOut:
    """Crée une affectation périodique agent → arrêt navette sans chevauchement."""
    user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")
    if user.is_vacant_placeholder:
        raise AppError(
            422,
            "L'agent système Poste Vacant ne peut pas être affecté à un arrêt navette",
            "VACANT_AGENT_NOT_ALLOWED",
            field="user_id",
        )

    arret_row = (
        await db.execute(
            select(ArretNavette, Service)
            .join(Service, ArretNavette.service_id == Service.id)
            .where(ArretNavette.id == payload.arret_navette_id)
        )
    ).one_or_none()
    if arret_row is None:
        raise AppError(
            404,
            "Arrêt navette introuvable",
            "NOT_FOUND",
            field="arret_navette_id",
        )
    arret, service = arret_row

    await _check_agent_arret_overlap(
        db,
        user_id=payload.user_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    arret_nom = arret.nom

    aff = AffectationAgentArret(
        user_id=payload.user_id,
        arret_navette_id=payload.arret_navette_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )
    db.add(aff)
    await _commit_affectation_or_409(db)
    await db.refresh(aff)
    return _aff_arret_to_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        arret_navette_nom=arret_nom,
        today=date.today(),
    )


@router.put(
    "/affectations/agent-arret/{affectation_id}",
    response_model=AffectationAgentArretOut,
)
async def update_agent_arret_affectation(
    affectation_id: int,
    payload: AffectationAgentArretUpdate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentArretOut:
    """Met à jour une affectation périodique agent → arrêt navette."""
    row = (
        await db.execute(
            select(AffectationAgentArret, User, ArretNavette, Service)
            .join(User, AffectationAgentArret.user_id == User.id)
            .join(
                ArretNavette,
                AffectationAgentArret.arret_navette_id == ArretNavette.id,
            )
            .join(Service, ArretNavette.service_id == Service.id)
            .where(AffectationAgentArret.id == affectation_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="affectation_id"
        )
    aff, user, arret, service = row

    updates = payload.model_dump(exclude_unset=True)
    target_arret_id = updates.get("arret_navette_id", aff.arret_navette_id)
    if target_arret_id != aff.arret_navette_id:
        arret_row = (
            await db.execute(
                select(ArretNavette, Service)
                .join(Service, ArretNavette.service_id == Service.id)
                .where(ArretNavette.id == target_arret_id)
            )
        ).one_or_none()
        if arret_row is None:
            raise AppError(
                404,
                "Arrêt navette introuvable",
                "NOT_FOUND",
                field="arret_navette_id",
            )
        arret, service = arret_row

    new_debut = updates.get("date_debut", aff.date_debut)
    new_fin = updates["date_fin"] if "date_fin" in updates else aff.date_fin
    if new_fin is not None and new_fin < new_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    await _check_agent_arret_overlap(
        db,
        user_id=aff.user_id,
        date_debut=new_debut,
        date_fin=new_fin,
        exclude_id=affectation_id,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    arret_nom = arret.nom

    aff.arret_navette_id = target_arret_id
    aff.date_debut = new_debut
    aff.date_fin = new_fin

    await _commit_affectation_or_409(db)
    await db.refresh(aff)
    return _aff_arret_to_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        arret_navette_nom=arret_nom,
        today=date.today(),
    )


@router.delete(
    "/affectations/agent-arret/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_agent_arret_affectation(
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation périodique agent → arrêt navette."""
    aff = (
        await db.execute(
            select(AffectationAgentArret).where(
                AffectationAgentArret.id == affectation_id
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


# ---------------------------------------------------------------------------
# Configuration transport par service
# ---------------------------------------------------------------------------


@router.get("/transport/config", response_model=list[TransportConfigOut])
async def list_transport_configs(
    service_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[TransportConfigOut]:
    """Retourne la configuration transport de tous les services (ou d'un service) avec valeurs par défaut non persistées."""
    stmt = select(Service, TransportConfig).outerjoin(
        TransportConfig, TransportConfig.service_id == Service.id
    )
    if service_id is not None:
        stmt = stmt.where(Service.id == service_id)
    stmt = stmt.order_by(Service.nom.asc(), Service.id.asc())

    rows = (await db.execute(stmt)).all()
    return [
        TransportConfigOut(
            id=cfg.id if cfg is not None else None,
            service_id=svc.id,
            service_code=svc.code,
            service_nom=svc.nom,
            email_transporteur=cfg.email_transporteur if cfg is not None else None,
            email_interne=cfg.email_interne if cfg is not None else None,
            actif=cfg.actif if cfg is not None else True,
            created_at=cfg.created_at if cfg is not None else None,
            updated_at=cfg.updated_at if cfg is not None else None,
        )
        for svc, cfg in rows
    ]


@router.put("/transport/config/{service_id}", response_model=TransportConfigOut)
async def upsert_transport_config(
    service_id: int,
    payload: TransportConfigUpsert,
    db: AsyncSession = Depends(get_db),
) -> TransportConfigOut:
    """Crée ou met à jour la configuration transport d'un service (upsert)."""
    service = await _get_service_or_404(db, service_id)
    service_code = service.code
    service_nom = service.nom

    cfg = (
        await db.execute(
            select(TransportConfig).where(TransportConfig.service_id == service_id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = TransportConfig(
            service_id=service_id,
            email_transporteur=payload.email_transporteur,
            email_interne=payload.email_interne,
            actif=payload.actif,
        )
        db.add(cfg)
    else:
        cfg.email_transporteur = payload.email_transporteur
        cfg.email_interne = payload.email_interne
        cfg.actif = payload.actif

    await db.commit()
    await db.refresh(cfg)
    return TransportConfigOut(
        id=cfg.id,
        service_id=service_id,
        service_code=service_code,
        service_nom=service_nom,
        email_transporteur=cfg.email_transporteur,
        email_interne=cfg.email_interne,
        actif=cfg.actif,
        created_at=cfg.created_at,
        updated_at=cfg.updated_at,
    )
