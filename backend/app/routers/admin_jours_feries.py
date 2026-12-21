"""Endpoints CRUD d'administration pour les Jours fériés."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.equipe_poste_jour_ferie import EquipePosteJourFerie
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.poste import Poste
from app.models.service import Service
from app.models.team import Team
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.jour_ferie import (
    JourFerieCreate,
    JourFerieOut,
    JourFerieUpdate,
    validate_jour_ferie_consistency,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/jours-feries",
    tags=["admin-jours-feries"],
    dependencies=[Depends(require_admin)],
)


def _to_out(jour_ferie: JourFerie, service_nom: str | None) -> JourFerieOut:
    return JourFerieOut(
        id=jour_ferie.id,
        nom=jour_ferie.nom,
        jour=jour_ferie.jour,
        mois=jour_ferie.mois,
        date=jour_ferie.date,
        type=jour_ferie.type,
        service_id=jour_ferie.service_id,
        service_nom=service_nom,
        created_at=jour_ferie.created_at,
        updated_at=jour_ferie.updated_at,
    )


async def _get_service_or_404(db: AsyncSession, service_id: int) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
    return service


async def _get_jour_ferie_or_404(
    db: AsyncSession, jour_ferie_id: int
) -> JourFerie:
    result = await db.execute(
        select(JourFerie).where(JourFerie.id == jour_ferie_id)
    )
    jf = result.scalar_one_or_none()
    if jf is None:
        raise AppError(
            404, "Jour férié introuvable", "NOT_FOUND", field="jour_ferie_id"
        )
    return jf


@router.get("", response_model=PaginatedResponse[JourFerieOut])
async def list_jours_feries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    service_id: int | None = Query(None),
    type: TypeJourFerie | None = Query(None),
    include_global: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[JourFerieOut]:
    """Liste paginée des jours fériés avec filtres et jointure service."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(JourFerie.nom.ilike(pattern))
    if service_id is not None:
        if include_global:
            filters.append(
                or_(JourFerie.service_id == service_id, JourFerie.service_id.is_(None))
            )
        else:
            filters.append(JourFerie.service_id == service_id)
    if type is not None:
        filters.append(JourFerie.type == type)

    count_stmt = select(func.count(JourFerie.id))
    items_stmt = select(JourFerie, Service.nom).outerjoin(
        Service, JourFerie.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(
            case((JourFerie.type == TypeJourFerie.date_annuel, 0), else_=1),
            JourFerie.mois.asc().nullslast(),
            JourFerie.jour.asc().nullslast(),
            JourFerie.date.asc().nullslast(),
            JourFerie.nom.asc(),
            JourFerie.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_to_out(jf, service_nom) for jf, service_nom in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{jour_ferie_id}", response_model=JourFerieOut)
async def get_jour_ferie(
    jour_ferie_id: int,
    db: AsyncSession = Depends(get_db),
) -> JourFerieOut:
    """Retourne le détail d'un jour férié par son identifiant."""
    result = await db.execute(
        select(JourFerie, Service.nom)
        .outerjoin(Service, JourFerie.service_id == Service.id)
        .where(JourFerie.id == jour_ferie_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Jour férié introuvable", "NOT_FOUND", field="jour_ferie_id"
        )
    jf, service_nom = row
    return _to_out(jf, service_nom)


@router.post("", response_model=JourFerieOut, status_code=status.HTTP_201_CREATED)
async def create_jour_ferie(
    payload: JourFerieCreate,
    db: AsyncSession = Depends(get_db),
) -> JourFerieOut:
    """Crée un nouveau jour férié (global ou rattaché à un service)."""
    service_nom: str | None = None
    if payload.service_id is not None:
        service = await _get_service_or_404(db, payload.service_id)
        service_nom = service.nom

    jf = JourFerie(**payload.model_dump())
    db.add(jf)
    await db.commit()
    await db.refresh(jf)
    return _to_out(jf, service_nom)


@router.put("/{jour_ferie_id}", response_model=JourFerieOut)
async def update_jour_ferie(
    jour_ferie_id: int,
    payload: JourFerieUpdate,
    db: AsyncSession = Depends(get_db),
) -> JourFerieOut:
    """Met à jour un jour férié existant."""
    jf = await _get_jour_ferie_or_404(db, jour_ferie_id)
    updates = payload.model_dump(exclude_unset=True)

    target_service_id = (
        updates["service_id"] if "service_id" in updates else jf.service_id
    )
    service_nom: str | None = None
    if target_service_id is not None:
        service = await _get_service_or_404(db, target_service_id)
        service_nom = service.nom
        if target_service_id != jf.service_id:
            mismatch = (
                await db.execute(
                    select(EquipePosteJourFerie.id)
                    .join(
                        EquipePoste,
                        EquipePosteJourFerie.equipe_poste_id == EquipePoste.id,
                    )
                    .join(Team, EquipePoste.equipe_id == Team.id)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(
                        EquipePosteJourFerie.jour_ferie_id == jour_ferie_id,
                        Departement.service_id != target_service_id,
                    )
                )
            ).scalar_one_or_none()
            if mismatch is not None:
                raise AppError(
                    422,
                    "Ce jour férié est associé à des postes d'équipe d'un autre service",
                    "JOUR_FERIE_SERVICE_MISMATCH",
                    field="service_id",
                )

    new_type = updates.get("type", jf.type)
    if new_type != jf.type:
        if new_type == TypeJourFerie.chome_specifique:
            new_date = updates["date"] if "date" in updates else jf.date
            new_jour = updates["jour"] if "jour" in updates else None
            new_mois = updates["mois"] if "mois" in updates else None
        else:
            new_jour = updates["jour"] if "jour" in updates else jf.jour
            new_mois = updates["mois"] if "mois" in updates else jf.mois
            new_date = updates["date"] if "date" in updates else None
    else:
        new_jour = updates["jour"] if "jour" in updates else jf.jour
        new_mois = updates["mois"] if "mois" in updates else jf.mois
        new_date = updates["date"] if "date" in updates else jf.date

    try:
        validate_jour_ferie_consistency(new_type, new_jour, new_mois, new_date)
    except ValueError as exc:
        raise AppError(422, str(exc), "VALIDATION_ERROR") from exc

    if "nom" in updates:
        jf.nom = updates["nom"]
    if "service_id" in updates:
        jf.service_id = updates["service_id"]
    jf.type = new_type
    jf.jour = new_jour
    jf.mois = new_mois
    jf.date = new_date
    await db.commit()
    await db.refresh(jf)
    return _to_out(jf, service_nom)


@router.delete("/{jour_ferie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_jour_ferie(
    jour_ferie_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un jour férié s'il n'est associé à aucun poste d'équipe."""
    jf = await _get_jour_ferie_or_404(db, jour_ferie_id)

    ep_count = int(
        (
            await db.execute(
                select(func.count(EquipePosteJourFerie.id)).where(
                    EquipePosteJourFerie.jour_ferie_id == jour_ferie_id
                )
            )
        ).scalar_one()
    )
    ep_rows = [
        (row.id, f"{row.team_code} / {row.poste_code} — {row.poste_nom}")
        for row in (
            await db.execute(
                select(
                    EquipePosteJourFerie.id,
                    Team.code.label("team_code"),
                    Poste.code.label("poste_code"),
                    Poste.nom.label("poste_nom"),
                )
                .join(
                    EquipePoste,
                    EquipePosteJourFerie.equipe_poste_id == EquipePoste.id,
                )
                .join(Team, EquipePoste.equipe_id == Team.id)
                .join(Poste, EquipePoste.poste_id == Poste.id)
                .where(EquipePosteJourFerie.jour_ferie_id == jour_ferie_id)
                .order_by(Team.nom, Poste.nom, EquipePosteJourFerie.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="jour_ferie",
        entity_id=jour_ferie_id,
        field="jour_ferie_id",
        can_close=False,
        links=[
            build_link_group(
                "equipe_postes",
                "Postes d'équipe associés",
                ep_rows,
                ep_count,
            )
        ],
        detail="Impossible de supprimer ce jour férié car il est associé à des postes d'équipe",
    )

    await db.delete(jf)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce jour férié car il est associé à des postes d'équipe",
            "CONFLICT_IN_USE",
            field="jour_ferie_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{jour_ferie_id}/detach-links")
async def detach_jour_ferie_links(
    jour_ferie_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Supprime toutes les associations de ce jour férié aux postes d'équipe."""
    await _get_jour_ferie_or_404(db, jour_ferie_id)
    res = await db.execute(
        delete(EquipePosteJourFerie).where(
            EquipePosteJourFerie.jour_ferie_id == jour_ferie_id
        )
    )
    await db.commit()
    return {
        "detached": {
            "equipe_poste_jours_feries": int(res.rowcount or 0),
        }
    }
