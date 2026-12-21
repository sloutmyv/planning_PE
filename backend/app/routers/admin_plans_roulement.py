"""Endpoints CRUD d'administration pour les Plans de roulement multi-semaines."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.plan_roulement import PlanRoulement, TypePlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.poste import Poste
from app.models.service import Service
from app.models.team import Team
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.plan_roulement import (
    PlanRoulementCreate,
    PlanRoulementOut,
    PlanRoulementUpdate,
    SequenceSemaine,
    validate_sequence_against_duration,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/plans-roulement",
    tags=["admin-plans-roulement"],
    dependencies=[Depends(require_admin)],
)


def _to_out(plan: PlanRoulement, service_nom: str | None) -> PlanRoulementOut:
    return PlanRoulementOut(
        id=plan.id,
        nom=plan.nom,
        description=plan.description,
        type=plan.type,
        temps_pause=plan.temps_pause,
        duree_semaines=plan.duree_semaines,
        sequence=[SequenceSemaine.model_validate(s) for s in plan.sequence],
        service_id=plan.service_id,
        service_nom=service_nom,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


async def _get_service_or_404(db: AsyncSession, service_id: int) -> Service:
    result = await db.execute(select(Service).where(Service.id == service_id))
    service = result.scalar_one_or_none()
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
    return service


async def _get_plan_or_404(db: AsyncSession, plan_id: int) -> PlanRoulement:
    result = await db.execute(
        select(PlanRoulement).where(PlanRoulement.id == plan_id)
    )
    plan = result.scalar_one_or_none()
    if plan is None:
        raise AppError(
            404, "Plan de roulement introuvable", "NOT_FOUND", field="plan_id"
        )
    return plan


async def _validate_sequence_plans(
    db: AsyncSession,
    sequence: list[SequenceSemaine],
    service_id: int,
) -> Service:
    """Vérifie l'existence du service et la validité métier des plans journaliers référencés."""
    service = await _get_service_or_404(db, service_id)

    plan_ids = {
        jour.plan_journalier_id
        for semaine in sequence
        for jour in semaine.jours
        if jour.plan_journalier_id is not None
    }
    if not plan_ids:
        return service

    plans = (
        await db.execute(
            select(PlanRoulementJournalier)
            .options(joinedload(PlanRoulementJournalier.type_horaire))
            .where(PlanRoulementJournalier.id.in_(plan_ids))
        )
    ).unique().scalars().all()
    plans_by_id = {plan.id: plan for plan in plans}

    missing_ids = sorted(plan_ids - set(plans_by_id))
    if missing_ids:
        raise AppError(
            404,
            f"Plan journalier introuvable : {missing_ids}",
            "PLAN_JOURNALIER_NOT_FOUND",
            field="sequence",
        )

    for pid in sorted(plan_ids):
        plan = plans_by_id[pid]
        if plan.service_id != service_id:
            raise AppError(
                422,
                f"Le plan journalier '{plan.nom}' (id={plan.id}) n'appartient pas au service sélectionné",
                "PLAN_JOURNALIER_SERVICE_MISMATCH",
                field="sequence",
            )
        if not plan.type_horaire.utilisable_dans_roulement:
            raise AppError(
                422,
                f"Le type d'horaire '{plan.type_horaire.code}' du plan journalier '{plan.nom}' n'est pas utilisable dans un roulement",
                "SHIFT_TYPE_NOT_ROTATION_ELIGIBLE",
                field="sequence",
            )

    return service


@router.get("", response_model=PaginatedResponse[PlanRoulementOut])
async def list_plans_roulement(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    service_id: int | None = Query(None),
    type: TypePlanRoulement | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PlanRoulementOut]:
    """Liste paginée des plans de roulement avec filtres et jointure service."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                PlanRoulement.nom.ilike(pattern),
                PlanRoulement.description.ilike(pattern),
            )
        )
    if service_id is not None:
        filters.append(PlanRoulement.service_id == service_id)
    if type is not None:
        filters.append(PlanRoulement.type == type)

    count_stmt = select(func.count(PlanRoulement.id))
    items_stmt = select(PlanRoulement, Service.nom).join(
        Service, PlanRoulement.service_id == Service.id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(PlanRoulement.nom, PlanRoulement.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    return build_paginated(
        items=[_to_out(plan, service_nom) for plan, service_nom in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{plan_id}", response_model=PlanRoulementOut)
async def get_plan_roulement(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> PlanRoulementOut:
    """Retourne le détail d'un plan de roulement par son identifiant."""
    result = await db.execute(
        select(PlanRoulement, Service.nom)
        .join(Service, PlanRoulement.service_id == Service.id)
        .where(PlanRoulement.id == plan_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(
            404, "Plan de roulement introuvable", "NOT_FOUND", field="plan_id"
        )
    plan, service_nom = row
    return _to_out(plan, service_nom)


@router.post("", response_model=PlanRoulementOut, status_code=status.HTTP_201_CREATED)
async def create_plan_roulement(
    payload: PlanRoulementCreate,
    db: AsyncSession = Depends(get_db),
) -> PlanRoulementOut:
    """Crée un nouveau plan de roulement rattaché à un service."""
    try:
        validate_sequence_against_duration(payload.sequence, payload.duree_semaines)
    except ValueError as exc:
        raise AppError(422, str(exc), "INVALID_SEQUENCE", field="sequence") from exc
    service = await _validate_sequence_plans(
        db, payload.sequence, payload.service_id
    )

    plan = PlanRoulement(**payload.model_dump())
    db.add(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un plan de roulement avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, service.nom)


@router.put("/{plan_id}", response_model=PlanRoulementOut)
async def update_plan_roulement(
    plan_id: int,
    payload: PlanRoulementUpdate,
    db: AsyncSession = Depends(get_db),
) -> PlanRoulementOut:
    """Met à jour un plan de roulement existant."""
    plan = await _get_plan_or_404(db, plan_id)
    updates = payload.model_dump(exclude_unset=True)

    new_service_id = updates.get("service_id", plan.service_id)
    new_duree_semaines = updates.get("duree_semaines", plan.duree_semaines)
    new_sequence = (
        payload.sequence
        if "sequence" in updates and payload.sequence is not None
        else [SequenceSemaine.model_validate(s) for s in plan.sequence]
    )

    try:
        validate_sequence_against_duration(new_sequence, new_duree_semaines)
    except ValueError as exc:
        raise AppError(422, str(exc), "INVALID_SEQUENCE", field="sequence") from exc
    service = await _validate_sequence_plans(db, new_sequence, new_service_id)

    for field_name, value in updates.items():
        setattr(plan, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un plan de roulement avec ce nom existe déjà sur ce service",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(plan)
    return _to_out(plan, service.nom)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan_roulement(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un plan de roulement s'il n'est référencé par aucun enregistrement."""
    plan = await _get_plan_or_404(db, plan_id)

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationPlanPoste.id)).where(
                    AffectationPlanPoste.plan_roulement_id == plan_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (row.id, f"{row.equipe_code} — {row.poste_nom}")
        for row in (
            await db.execute(
                select(
                    AffectationPlanPoste.id,
                    Team.code.label("equipe_code"),
                    Poste.nom.label("poste_nom"),
                )
                .join(Team, AffectationPlanPoste.equipe_id == Team.id)
                .join(Poste, AffectationPlanPoste.poste_id == Poste.id)
                .where(AffectationPlanPoste.plan_roulement_id == plan_id)
                .order_by(Team.nom, Poste.nom, AffectationPlanPoste.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="plan_roulement",
        entity_id=plan_id,
        field="plan_id",
        can_close=False,
        links=[
            build_link_group(
                "affectations_plan_poste",
                "Postes d'équipe affectés",
                aff_rows,
                aff_count,
            )
        ],
        detail="Impossible de supprimer ce plan de roulement car il est affecté à des postes d'équipe",
    )

    await db.delete(plan)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce plan de roulement car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="plan_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{plan_id}/detach-links")
async def detach_plan_roulement_links(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Supprime toutes les affectations de ce plan de roulement aux postes d'équipe."""
    await _get_plan_or_404(db, plan_id)
    res = await db.execute(
        delete(AffectationPlanPoste).where(
            AffectationPlanPoste.plan_roulement_id == plan_id
        )
    )
    await db.commit()
    return {
        "detached": {
            "affectations_plan_poste": int(res.rowcount or 0),
        }
    }
