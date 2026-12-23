"""Endpoints CRUD d'administration pour les Services."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.arret_navette import ArretNavette
from app.models.chambre import Chambre
from app.models.departement import Departement
from app.models.jour_ferie import JourFerie
from app.models.mise_a_blanc import MiseABlanc
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.service import Service
from app.models.trajet import Trajet
from app.models.transport import Transport
from app.models.transport_config import TransportConfig
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.service import (
    ServiceCreate,
    ServiceDetachLinksRequest,
    ServiceOut,
    ServiceUpdate,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/services",
    tags=["admin-services"],
    dependencies=[Depends(require_admin)],
)


async def _get_service_or_404(
    db: AsyncSession, service_id: int, field: str = "service_id"
) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field=field)
    return service


@router.get("", response_model=PaginatedResponse[ServiceOut])
async def list_services(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ServiceOut]:
    """Liste paginée des services avec recherche optionnelle sur code ou nom."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Service.code.ilike(pattern), Service.nom.ilike(pattern)))

    count_stmt = select(func.count(Service.id))
    items_stmt = select(Service)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Service.nom, Service.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).scalars().all()
    return build_paginated(
        items=[ServiceOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{service_id}", response_model=ServiceOut)
async def get_service(
    service_id: int,
    db: AsyncSession = Depends(get_db),
) -> ServiceOut:
    """Retourne le détail d'un service par son identifiant."""
    service = await _get_service_or_404(db, service_id)
    return ServiceOut.model_validate(service)


@router.post("", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreate,
    db: AsyncSession = Depends(get_db),
) -> ServiceOut:
    """Crée un nouveau service."""
    service = Service(**payload.model_dump())
    db.add(service)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un service avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(service)
    return ServiceOut.model_validate(service)


@router.put("/{service_id}", response_model=ServiceOut)
async def update_service(
    service_id: int,
    payload: ServiceUpdate,
    db: AsyncSession = Depends(get_db),
) -> ServiceOut:
    """Met à jour un service existant."""
    service = await _get_service_or_404(db, service_id)
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(service, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un service avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(service)
    return ServiceOut.model_validate(service)


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(
    service_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un service s'il n'est référencé par aucun enregistrement."""
    service = await _get_service_or_404(db, service_id)

    dept_count = int(
        (
            await db.execute(
                select(func.count(Departement.id)).where(
                    Departement.service_id == service_id
                )
            )
        ).scalar_one()
    )
    dept_rows = [
        (row.id, f"{row.code} — {row.nom}")
        for row in (
            await db.execute(
                select(Departement.id, Departement.code, Departement.nom)
                .where(Departement.service_id == service_id)
                .order_by(Departement.nom, Departement.id)
                .limit(10)
            )
        ).all()
    ]

    user_count = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.service_id == service_id)
            )
        ).scalar_one()
    )
    user_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(User.id, User.matricule, User.prenom, User.nom)
                .where(User.service_id == service_id)
                .order_by(User.nom, User.prenom, User.id)
                .limit(10)
            )
        ).all()
    ]

    pj_count = int(
        (
            await db.execute(
                select(func.count(PlanRoulementJournalier.id)).where(
                    PlanRoulementJournalier.service_id == service_id
                )
            )
        ).scalar_one()
    )
    pj_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(PlanRoulementJournalier.id, PlanRoulementJournalier.nom)
                .where(PlanRoulementJournalier.service_id == service_id)
                .order_by(PlanRoulementJournalier.nom, PlanRoulementJournalier.id)
                .limit(10)
            )
        ).all()
    ]

    pr_count = int(
        (
            await db.execute(
                select(func.count(PlanRoulement.id)).where(
                    PlanRoulement.service_id == service_id
                )
            )
        ).scalar_one()
    )
    pr_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(PlanRoulement.id, PlanRoulement.nom)
                .where(PlanRoulement.service_id == service_id)
                .order_by(PlanRoulement.nom, PlanRoulement.id)
                .limit(10)
            )
        ).all()
    ]

    jf_count = int(
        (
            await db.execute(
                select(func.count(JourFerie.id)).where(
                    JourFerie.service_id == service_id
                )
            )
        ).scalar_one()
    )
    jf_rows = [
        (
            row.id,
            f"{row.date.isoformat() if row.date is not None else f'{row.jour:02d}/{row.mois:02d}'} — {row.nom}",
        )
        for row in (
            await db.execute(
                select(
                    JourFerie.id,
                    JourFerie.jour,
                    JourFerie.mois,
                    JourFerie.date,
                    JourFerie.nom,
                )
                .where(JourFerie.service_id == service_id)
                .order_by(
                    JourFerie.mois.asc().nullslast(),
                    JourFerie.jour.asc().nullslast(),
                    JourFerie.date.asc().nullslast(),
                    JourFerie.nom,
                    JourFerie.id,
                )
                .limit(10)
            )
        ).all()
    ]

    arret_count = int(
        (
            await db.execute(
                select(func.count(ArretNavette.id)).where(
                    ArretNavette.service_id == service_id
                )
            )
        ).scalar_one()
    )
    arret_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(ArretNavette.id, ArretNavette.nom)
                .where(ArretNavette.service_id == service_id)
                .order_by(ArretNavette.nom, ArretNavette.id)
                .limit(10)
            )
        ).all()
    ]

    trajet_count = int(
        (
            await db.execute(
                select(func.count(Trajet.id)).where(Trajet.service_id == service_id)
            )
        ).scalar_one()
    )
    trajet_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Trajet.id, Trajet.nom)
                .where(Trajet.service_id == service_id)
                .order_by(Trajet.nom, Trajet.id)
                .limit(10)
            )
        ).all()
    ]

    tc_count = int(
        (
            await db.execute(
                select(func.count(TransportConfig.id)).where(
                    TransportConfig.service_id == service_id
                )
            )
        ).scalar_one()
    )
    tc_rows = [
        (
            row.id,
            row.email_transporteur or row.email_interne or "Configuration transport",
        )
        for row in (
            await db.execute(
                select(
                    TransportConfig.id,
                    TransportConfig.email_transporteur,
                    TransportConfig.email_interne,
                )
                .where(TransportConfig.service_id == service_id)
                .order_by(TransportConfig.id)
                .limit(10)
            )
        ).all()
    ]

    transport_count = int(
        (
            await db.execute(
                select(func.count(Transport.id)).where(
                    Transport.service_id == service_id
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
                .where(Transport.service_id == service_id)
                .order_by(Transport.date, Transport.type, Transport.id)
                .limit(10)
            )
        ).all()
    ]

    chambre_count = int(
        (
            await db.execute(
                select(func.count(Chambre.id)).where(
                    Chambre.service_id == service_id
                )
            )
        ).scalar_one()
    )
    chambre_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Chambre.id, Chambre.nom)
                .where(Chambre.service_id == service_id)
                .order_by(Chambre.nom, Chambre.id)
                .limit(10)
            )
        ).all()
    ]

    mab_count = int(
        (
            await db.execute(
                select(func.count(MiseABlanc.id)).where(
                    MiseABlanc.service_id == service_id
                )
            )
        ).scalar_one()
    )
    mab_rows = [
        (row.id, f"{row.date.isoformat()} — {row.chambre_nom}")
        for row in (
            await db.execute(
                select(
                    MiseABlanc.id,
                    MiseABlanc.date,
                    Chambre.nom.label("chambre_nom"),
                )
                .join(Chambre, MiseABlanc.chambre_id == Chambre.id)
                .where(MiseABlanc.service_id == service_id)
                .order_by(MiseABlanc.date, MiseABlanc.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="service",
        entity_id=service_id,
        field="service_id",
        can_close=False,
        links=[
            build_link_group("departements", "Départements", dept_rows, dept_count),
            build_link_group("users", "Agents", user_rows, user_count),
            build_link_group(
                "plans_journalier", "Roulements journaliers", pj_rows, pj_count
            ),
            build_link_group(
                "plans_roulement", "Plans de roulement", pr_rows, pr_count
            ),
            build_link_group("jours_feries", "Jours fériés", jf_rows, jf_count),
            build_link_group(
                "arrets_navette", "Arrêts navette", arret_rows, arret_count
            ),
            build_link_group("trajets", "Trajets", trajet_rows, trajet_count),
            build_link_group(
                "transport_configs", "Configuration transport", tc_rows, tc_count
            ),
            build_link_group("transports", "Transports", transport_rows, transport_count),
            build_link_group("chambres", "Chambres", chambre_rows, chambre_count),
            build_link_group("mises_a_blanc", "Mises à blanc", mab_rows, mab_count),
        ],
        detail="Impossible de supprimer ce service car il est référencé par d'autres enregistrements",
    )

    await db.delete(service)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce service car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="service_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{service_id}/detach-links")
async def detach_service_links(
    service_id: int,
    payload: ServiceDetachLinksRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Réaffecte toutes les entités liées à un service vers un autre service cible."""
    await _get_service_or_404(db, service_id)
    if payload.target_service_id == service_id:
        raise AppError(
            422,
            "Le service cible doit être différent du service source",
            "VALIDATION_ERROR",
            field="target_service_id",
        )
    await _get_service_or_404(
        db, payload.target_service_id, field="target_service_id"
    )

    dept_res = await db.execute(
        update(Departement)
        .where(Departement.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    user_res = await db.execute(
        update(User)
        .where(User.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    pj_res = await db.execute(
        update(PlanRoulementJournalier)
        .where(PlanRoulementJournalier.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    pr_res = await db.execute(
        update(PlanRoulement)
        .where(PlanRoulement.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    jf_res = await db.execute(
        update(JourFerie)
        .where(JourFerie.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    arret_res = await db.execute(
        update(ArretNavette)
        .where(ArretNavette.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    trajet_res = await db.execute(
        update(Trajet)
        .where(Trajet.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    transport_res = await db.execute(
        update(Transport)
        .where(Transport.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    chambre_res = await db.execute(
        update(Chambre)
        .where(Chambre.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    mab_res = await db.execute(
        update(MiseABlanc)
        .where(MiseABlanc.service_id == service_id)
        .values(service_id=payload.target_service_id)
    )
    target_tc_exists = (
        await db.execute(
            select(TransportConfig.id).where(
                TransportConfig.service_id == payload.target_service_id
            )
        )
    ).scalar_one_or_none()
    if target_tc_exists is None:
        tc_res = await db.execute(
            update(TransportConfig)
            .where(TransportConfig.service_id == service_id)
            .values(service_id=payload.target_service_id)
        )
        tc_moved = int(tc_res.rowcount or 0)
    else:
        await db.execute(
            delete(TransportConfig).where(TransportConfig.service_id == service_id)
        )
        tc_moved = 0

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de transférer les liaisons : un code ou nom identique existe déjà dans le service cible",
            "CONFLICT_DUPLICATE",
            field="target_service_id",
        ) from exc

    moved: dict[str, int] = {
        "departements": int(dept_res.rowcount or 0),
        "users": int(user_res.rowcount or 0),
        "plans_journalier": int(pj_res.rowcount or 0),
        "plans_roulement": int(pr_res.rowcount or 0),
        "jours_feries": int(jf_res.rowcount or 0),
    }
    arret_moved = int(arret_res.rowcount or 0)
    trajet_moved = int(trajet_res.rowcount or 0)
    transport_moved = int(transport_res.rowcount or 0)
    chambre_moved = int(chambre_res.rowcount or 0)
    mab_moved = int(mab_res.rowcount or 0)
    if arret_moved > 0:
        moved["arrets_navette"] = arret_moved
    if trajet_moved > 0:
        moved["trajets"] = trajet_moved
    if tc_moved > 0:
        moved["transport_configs"] = tc_moved
    if transport_moved > 0:
        moved["transports"] = transport_moved
    if chambre_moved > 0:
        moved["chambres"] = chambre_moved
    if mab_moved > 0:
        moved["mises_a_blanc"] = mab_moved

    return {"moved": moved}
