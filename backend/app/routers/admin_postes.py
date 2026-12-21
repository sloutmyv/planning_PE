"""Endpoints CRUD d'administration pour les Postes (indépendants des équipes)."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.equipe_poste import EquipePoste
from app.models.equipe_poste_jour_ferie import EquipePosteJourFerie
from app.models.jour_ferie import JourFerie
from app.models.plan_roulement import PlanRoulement
from app.models.poste import Poste
from app.models.team import Team
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.poste import PosteCreate, PosteOut, PosteUpdate
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/postes",
    tags=["admin-postes"],
    dependencies=[Depends(require_admin)],
)


async def _get_poste_or_404(db: AsyncSession, poste_id: int) -> Poste:
    result = await db.execute(select(Poste).where(Poste.id == poste_id))
    poste = result.scalar_one_or_none()
    if poste is None:
        raise AppError(404, "Poste introuvable", "NOT_FOUND", field="poste_id")
    return poste


@router.get("", response_model=PaginatedResponse[PosteOut])
async def list_postes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    include_closed: bool = Query(True),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PosteOut]:
    """Liste paginée des postes avec recherche et filtre de clôture."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Poste.code.ilike(pattern), Poste.nom.ilike(pattern)))
    if not include_closed:
        filters.append(Poste.date_cloture.is_(None))

    count_stmt = select(func.count(Poste.id))
    items_stmt = select(Poste)
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Poste.nom, Poste.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    postes = (await db.execute(items_stmt)).scalars().all()
    return build_paginated(
        items=[PosteOut.model_validate(poste) for poste in postes],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{poste_id}", response_model=PosteOut)
async def get_poste(
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Retourne le détail d'un poste par son identifiant."""
    poste = await _get_poste_or_404(db, poste_id)
    return PosteOut.model_validate(poste)


@router.post("", response_model=PosteOut, status_code=status.HTTP_201_CREATED)
async def create_poste(
    payload: PosteCreate,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Crée un nouveau poste."""
    poste = Poste(**payload.model_dump())
    db.add(poste)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un poste avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(poste)
    return PosteOut.model_validate(poste)


@router.put("/{poste_id}", response_model=PosteOut)
async def update_poste(
    poste_id: int,
    payload: PosteUpdate,
    db: AsyncSession = Depends(get_db),
) -> PosteOut:
    """Met à jour un poste existant."""
    poste = await _get_poste_or_404(db, poste_id)
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(poste, field_name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un poste avec ce code existe déjà",
            "CONFLICT_DUPLICATE",
            field="code",
        ) from exc
    await db.refresh(poste)
    return PosteOut.model_validate(poste)


@router.delete("/{poste_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_poste(
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un poste s'il n'est référencé par aucun enregistrement."""
    poste = await _get_poste_or_404(db, poste_id)

    ep_count = int(
        (
            await db.execute(
                select(func.count(EquipePoste.id)).where(
                    EquipePoste.poste_id == poste_id
                )
            )
        ).scalar_one()
    )
    ep_rows = [
        (row.id, f"{row.code} — {row.nom}")
        for row in (
            await db.execute(
                select(Team.id, Team.code, Team.nom)
                .join(EquipePoste, EquipePoste.equipe_id == Team.id)
                .where(EquipePoste.poste_id == poste_id)
                .order_by(Team.nom, Team.id)
                .limit(10)
            )
        ).all()
    ]

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentPoste.id)).where(
                    AffectationAgentPoste.poste_id == poste_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(
                    AffectationAgentPoste.id,
                    User.matricule,
                    User.prenom,
                    User.nom,
                )
                .join(User, AffectationAgentPoste.user_id == User.id)
                .where(AffectationAgentPoste.poste_id == poste_id)
                .order_by(User.nom, User.prenom, AffectationAgentPoste.id)
                .limit(10)
            )
        ).all()
    ]

    aff_plan_count = int(
        (
            await db.execute(
                select(func.count(AffectationPlanPoste.id)).where(
                    AffectationPlanPoste.poste_id == poste_id
                )
            )
        ).scalar_one()
    )
    aff_plan_rows = [
        (row.id, f"{row.equipe_code} — {row.plan_nom}")
        for row in (
            await db.execute(
                select(
                    AffectationPlanPoste.id,
                    Team.code.label("equipe_code"),
                    PlanRoulement.nom.label("plan_nom"),
                )
                .join(Team, AffectationPlanPoste.equipe_id == Team.id)
                .join(
                    PlanRoulement,
                    AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
                )
                .where(AffectationPlanPoste.poste_id == poste_id)
                .order_by(Team.nom, PlanRoulement.nom, AffectationPlanPoste.id)
                .limit(10)
            )
        ).all()
    ]

    epjf_count = int(
        (
            await db.execute(
                select(func.count(EquipePosteJourFerie.id))
                .join(
                    EquipePoste,
                    EquipePosteJourFerie.equipe_poste_id == EquipePoste.id,
                )
                .where(EquipePoste.poste_id == poste_id)
            )
        ).scalar_one()
    )
    epjf_rows = [
        (row.id, f"{row.equipe_code} — {row.jf_nom}")
        for row in (
            await db.execute(
                select(
                    EquipePosteJourFerie.id,
                    Team.code.label("equipe_code"),
                    JourFerie.nom.label("jf_nom"),
                )
                .join(
                    EquipePoste,
                    EquipePosteJourFerie.equipe_poste_id == EquipePoste.id,
                )
                .join(Team, EquipePoste.equipe_id == Team.id)
                .join(
                    JourFerie,
                    EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                )
                .where(EquipePoste.poste_id == poste_id)
                .order_by(Team.nom, JourFerie.date, EquipePosteJourFerie.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="poste",
        entity_id=poste_id,
        field="poste_id",
        can_close=True,
        links=[
            build_link_group("equipe_postes", "Équipes associées", ep_rows, ep_count),
            build_link_group(
                "affectations_agent_poste",
                "Affectations agent-poste",
                aff_rows,
                aff_count,
            ),
            build_link_group(
                "affectations_plan_poste",
                "Plans de roulement affectés",
                aff_plan_rows,
                aff_plan_count,
            ),
            build_link_group(
                "equipe_poste_jours_feries",
                "Jours fériés associés",
                epjf_rows,
                epjf_count,
            ),
        ],
        detail="Impossible de supprimer ce poste car il est référencé par d'autres enregistrements",
    )

    await db.delete(poste)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Impossible de supprimer ce poste car il est référencé par d'autres enregistrements",
            "CONFLICT_IN_USE",
            field="poste_id",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{poste_id}/detach-links")
async def detach_poste_links(
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Supprime toutes les liaisons équipes, affectations et jours fériés d'un poste."""
    await _get_poste_or_404(db, poste_id)

    ep_ids_subq = select(EquipePoste.id).where(EquipePoste.poste_id == poste_id)
    epjf_res = await db.execute(
        delete(EquipePosteJourFerie).where(
            EquipePosteJourFerie.equipe_poste_id.in_(ep_ids_subq)
        )
    )
    aff_plan_res = await db.execute(
        delete(AffectationPlanPoste).where(
            AffectationPlanPoste.poste_id == poste_id
        )
    )
    aff_res = await db.execute(
        delete(AffectationAgentPoste).where(
            AffectationAgentPoste.poste_id == poste_id
        )
    )
    ep_res = await db.execute(
        delete(EquipePoste).where(EquipePoste.poste_id == poste_id)
    )
    await db.commit()

    return {
        "detached": {
            "affectations_agent_poste": int(aff_res.rowcount or 0),
            "affectations_plan_poste": int(aff_plan_res.rowcount or 0),
            "equipe_poste_jours_feries": int(epjf_res.rowcount or 0),
            "equipe_postes": int(ep_res.rowcount or 0),
        }
    }
