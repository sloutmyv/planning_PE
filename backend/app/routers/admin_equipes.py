"""Endpoints CRUD d'administration et de composition pour les Équipes."""
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import case, delete, func, or_, select, union, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.equipe_poste_jour_ferie import EquipePosteJourFerie
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.plan_roulement import PlanRoulement
from app.models.poste import Poste
from app.models.service import Service
from app.models.team import Team
from app.models.user import User
from app.schemas.common import PaginatedResponse, build_paginated
from app.schemas.team import (
    AgentPosteAssignRequest,
    AgentPosteUpdateRequest,
    CompositionAgentOut,
    CompositionJourFerieOut,
    CompositionPlanOut,
    CompositionPosteOut,
    CompositionUnassignedAgentOut,
    EquipePosteJourFerieAttachRequest,
    ManagerOptionOut,
    PlanPosteAssignRequest,
    PlanPosteUpdateRequest,
    TeamCompositionOut,
    TeamCreate,
    TeamDetachLinksRequest,
    TeamOut,
    TeamPosteAttachRequest,
    TeamPosteLinkOut,
    TeamPosteOrdreOut,
    TeamPosteOrdreUpdateRequest,
    TeamUpdate,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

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
    postes_count: int = 0,
    agents_count: int = 0,
    service_id: int | None = None,
    service_nom: str | None = None,
) -> TeamOut:
    return TeamOut(
        id=team.id,
        nom=team.nom,
        description=team.description,
        departement_id=team.departement_id,
        departement_nom=departement_nom,
        service_id=service_id,
        service_nom=service_nom,
        couleur=team.couleur,
        ordre=team.ordre,
        manager_id=team.manager_id,
        manager_nom=_format_manager_nom(manager),
        effectif_cible=team.effectif_cible,
        postes_count=postes_count,
        agents_count=agents_count,
        created_at=team.created_at,
        updated_at=team.updated_at,
    )


async def _get_team_counts(
    db: AsyncSession, team_ids: list[int]
) -> tuple[dict[int, int], dict[int, int]]:
    if not team_ids:
        return {}, {}

    ep_rows = (
        await db.execute(
            select(EquipePoste.equipe_id, func.count(EquipePoste.id))
            .where(EquipePoste.equipe_id.in_(team_ids))
            .group_by(EquipePoste.equipe_id)
        )
    ).all()
    postes_counts = {int(eq_id): int(cnt) for eq_id, cnt in ep_rows}

    users_q = select(
        User.equipe_id.label("equipe_id"),
        User.id.label("user_id"),
    ).where(User.equipe_id.in_(team_ids))
    aff_q = select(
        AffectationAgentPoste.equipe_id.label("equipe_id"),
        AffectationAgentPoste.user_id.label("user_id"),
    ).where(AffectationAgentPoste.equipe_id.in_(team_ids))
    agents_union = union(users_q, aff_q).subquery()

    ag_rows = (
        await db.execute(
            select(agents_union.c.equipe_id, func.count()).group_by(
                agents_union.c.equipe_id
            )
        )
    ).all()
    agents_counts = {int(eq_id): int(cnt) for eq_id, cnt in ag_rows}

    return postes_counts, agents_counts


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


async def _get_team_or_404(
    db: AsyncSession, team_id: int, field: str = "team_id"
) -> Team:
    result = await db.execute(select(Team).where(Team.id == team_id))
    team = result.scalar_one_or_none()
    if team is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field=field)
    return team


async def _get_equipe_poste_or_404(
    db: AsyncSession, team_id: int, poste_id: int
) -> EquipePoste:
    ep = (
        await db.execute(
            select(EquipePoste).where(
                EquipePoste.equipe_id == team_id,
                EquipePoste.poste_id == poste_id,
            )
        )
    ).scalar_one_or_none()
    if ep is None:
        raise AppError(
            404,
            "Ce poste n'est pas rattaché à cette équipe",
            "NOT_FOUND",
            field="poste_id",
        )
    return ep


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
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TeamOut]:
    """Liste paginée des équipes avec filtres, département, service, responsable et compteurs."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(Team.nom.ilike(pattern))
    if service_id is not None:
        filters.append(Departement.service_id == service_id)
    if departement_id is not None:
        filters.append(Team.departement_id == departement_id)

    count_stmt = select(func.count(Team.id))
    if service_id is not None:
        count_stmt = count_stmt.join(
            Departement, Team.departement_id == Departement.id
        )
    items_stmt = (
        select(Team, Departement.nom, Service.id, Service.nom, User)
        .join(Departement, Team.departement_id == Departement.id)
        .join(Service, Departement.service_id == Service.id)
        .outerjoin(User, Team.manager_id == User.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    items_stmt = (
        items_stmt.order_by(Team.ordre.asc(), Team.nom.asc(), Team.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).all()
    team_ids = [team.id for team, _, _, _, _ in rows]
    postes_counts, agents_counts = await _get_team_counts(db, team_ids)

    return build_paginated(
        items=[
            _to_out(
                team,
                dept_nom,
                manager,
                postes_count=postes_counts.get(team.id, 0),
                agents_count=agents_counts.get(team.id, 0),
                service_id=svc_id,
                service_nom=svc_nom,
            )
            for team, dept_nom, svc_id, svc_nom, manager in rows
        ],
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
        select(Team, Departement.nom, Service.id, Service.nom, User)
        .join(Departement, Team.departement_id == Departement.id)
        .join(Service, Departement.service_id == Service.id)
        .outerjoin(User, Team.manager_id == User.id)
        .where(Team.id == team_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="team_id")
    team, dept_nom, svc_id, svc_nom, manager = row
    postes_counts, agents_counts = await _get_team_counts(db, [team.id])
    return _to_out(
        team,
        dept_nom,
        manager,
        postes_count=postes_counts.get(team.id, 0),
        agents_count=agents_counts.get(team.id, 0),
        service_id=svc_id,
        service_nom=svc_nom,
    )


@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
async def create_equipe(
    payload: TeamCreate,
    db: AsyncSession = Depends(get_db),
) -> TeamOut:
    """Crée une nouvelle équipe rattachée à un département existant."""
    departement = await _get_departement_or_404(db, payload.departement_id)
    service = await db.get(Service, departement.service_id)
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
            "Une équipe avec ce nom existe déjà dans ce département",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(team)
    return _to_out(
        team,
        departement.nom,
        manager,
        service_id=departement.service_id,
        service_nom=service.nom if service else None,
    )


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
    service = await db.get(Service, departement.service_id)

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
            "Une équipe avec ce nom existe déjà dans ce département",
            "CONFLICT_DUPLICATE",
            field="nom",
        ) from exc
    await db.refresh(team)
    postes_counts, agents_counts = await _get_team_counts(db, [team.id])
    return _to_out(
        team,
        departement.nom,
        manager,
        postes_count=postes_counts.get(team.id, 0),
        agents_count=agents_counts.get(team.id, 0),
        service_id=departement.service_id,
        service_nom=service.nom if service else None,
    )


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_equipe(
    team_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une équipe si elle n'est référencée par aucun enregistrement."""
    team = await _get_team_or_404(db, team_id)

    ep_count = int(
        (
            await db.execute(
                select(func.count(EquipePoste.id)).where(
                    EquipePoste.equipe_id == team_id
                )
            )
        ).scalar_one()
    )
    ep_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Poste.id, Poste.nom)
                .join(EquipePoste, EquipePoste.poste_id == Poste.id)
                .where(EquipePoste.equipe_id == team_id)
                .order_by(Poste.nom, Poste.id)
                .limit(10)
            )
        ).all()
    ]

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentPoste.id)).where(
                    AffectationAgentPoste.equipe_id == team_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (
            row.id,
            f"{row.matricule} — {row.prenom} {row.nom} ({row.poste_nom})",
        )
        for row in (
            await db.execute(
                select(
                    AffectationAgentPoste.id,
                    User.matricule,
                    User.prenom,
                    User.nom,
                    Poste.nom.label("poste_nom"),
                )
                .join(User, AffectationAgentPoste.user_id == User.id)
                .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
                .where(AffectationAgentPoste.equipe_id == team_id)
                .order_by(User.nom, User.prenom, AffectationAgentPoste.id)
                .limit(10)
            )
        ).all()
    ]

    aff_plan_count = int(
        (
            await db.execute(
                select(func.count(AffectationPlanPoste.id)).where(
                    AffectationPlanPoste.equipe_id == team_id
                )
            )
        ).scalar_one()
    )
    aff_plan_rows = [
        (row.id, f"{row.poste_nom} — {row.plan_nom}")
        for row in (
            await db.execute(
                select(
                    AffectationPlanPoste.id,
                    Poste.nom.label("poste_nom"),
                    PlanRoulement.nom.label("plan_nom"),
                )
                .join(Poste, AffectationPlanPoste.poste_id == Poste.id)
                .join(
                    PlanRoulement,
                    AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
                )
                .where(AffectationPlanPoste.equipe_id == team_id)
                .order_by(Poste.nom, PlanRoulement.nom, AffectationPlanPoste.id)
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
                .where(EquipePoste.equipe_id == team_id)
            )
        ).scalar_one()
    )
    epjf_rows = [
        (row.id, f"{row.poste_nom} — {row.jf_nom}")
        for row in (
            await db.execute(
                select(
                    EquipePosteJourFerie.id,
                    Poste.nom.label("poste_nom"),
                    JourFerie.nom.label("jf_nom"),
                )
                .join(
                    EquipePoste,
                    EquipePosteJourFerie.equipe_poste_id == EquipePoste.id,
                )
                .join(Poste, EquipePoste.poste_id == Poste.id)
                .join(
                    JourFerie,
                    EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                )
                .where(EquipePoste.equipe_id == team_id)
                .order_by(Poste.nom, JourFerie.date, EquipePosteJourFerie.id)
                .limit(10)
            )
        ).all()
    ]

    user_count = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.equipe_id == team_id)
            )
        ).scalar_one()
    )
    user_rows = [
        (row.id, f"{row.matricule} — {row.prenom} {row.nom}")
        for row in (
            await db.execute(
                select(User.id, User.matricule, User.prenom, User.nom)
                .where(User.equipe_id == team_id)
                .order_by(User.nom, User.prenom, User.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="equipe",
        entity_id=team_id,
        field="team_id",
        can_close=False,
        links=[
            build_link_group("equipe_postes", "Postes rattachés", ep_rows, ep_count),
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
            build_link_group("users", "Agents rattachés", user_rows, user_count),
        ],
        detail="Impossible de supprimer cette équipe car elle est référencée par d'autres enregistrements",
    )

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


@router.post("/{team_id}/detach-links")
async def detach_equipe_links(
    team_id: int,
    payload: TeamDetachLinksRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Détache ou migre vers une équipe cible les postes, affectations, plans, jours fériés et agents liés."""
    await _get_team_or_404(db, team_id)

    if payload.target_equipe_id is not None:
        if payload.target_equipe_id == team_id:
            raise AppError(
                422,
                "L'équipe cible doit être différente de l'équipe source",
                "VALIDATION_ERROR",
                field="target_equipe_id",
            )
        target_team = await _get_team_or_404(
            db, payload.target_equipe_id, field="target_equipe_id"
        )
        target_dept = await _get_departement_or_404(db, target_team.departement_id)

        target_eps_list = (
            (
                await db.execute(
                    select(EquipePoste).where(EquipePoste.equipe_id == target_team.id)
                )
            )
            .scalars()
            .all()
        )
        target_eps_by_poste = {ep.poste_id: ep for ep in target_eps_list}

        source_eps = (
            (
                await db.execute(
                    select(EquipePoste).where(EquipePoste.equipe_id == team_id)
                )
            )
            .scalars()
            .all()
        )
        moved_ep = 0
        moved_epjf = 0
        for ep in source_eps:
            source_epjfs = (
                await db.execute(
                    select(EquipePosteJourFerie, JourFerie)
                    .join(
                        JourFerie,
                        EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                    )
                    .where(EquipePosteJourFerie.equipe_poste_id == ep.id)
                )
            ).all()

            if ep.poste_id in target_eps_by_poste:
                target_ep = target_eps_by_poste[ep.poste_id]
                existing_target_jf_ids = set(
                    (
                        await db.execute(
                            select(EquipePosteJourFerie.jour_ferie_id).where(
                                EquipePosteJourFerie.equipe_poste_id == target_ep.id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for epjf, jf in source_epjfs:
                    compatible = (
                        jf.service_id is None
                        or jf.service_id == target_dept.service_id
                    )
                    if (
                        not compatible
                        or epjf.jour_ferie_id in existing_target_jf_ids
                    ):
                        await db.delete(epjf)
                    else:
                        epjf.equipe_poste_id = target_ep.id
                        existing_target_jf_ids.add(epjf.jour_ferie_id)
                        moved_epjf += 1
                await db.flush()
                await db.delete(ep)
            else:
                ep.equipe_id = target_team.id
                target_eps_by_poste[ep.poste_id] = ep
                moved_ep += 1
                for epjf, jf in source_epjfs:
                    if (
                        jf.service_id is not None
                        and jf.service_id != target_dept.service_id
                    ):
                        await db.delete(epjf)
                    else:
                        moved_epjf += 1

        source_plan_affs = (
            await db.execute(
                select(AffectationPlanPoste, PlanRoulement)
                .join(
                    PlanRoulement,
                    AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
                )
                .where(AffectationPlanPoste.equipe_id == team_id)
            )
        ).all()
        moved_aff_plan = 0
        for aff_plan, plan in source_plan_affs:
            if plan.service_id != target_dept.service_id:
                await db.rollback()
                raise AppError(
                    422,
                    "Un plan de roulement affecté n'appartient pas au service de l'équipe cible",
                    "PLAN_ROULEMENT_SERVICE_MISMATCH",
                    field="target_equipe_id",
                )
            aff_end = aff_plan.date_fin or date.max
            overlap = (
                await db.execute(
                    select(AffectationPlanPoste.id).where(
                        AffectationPlanPoste.equipe_id == target_team.id,
                        AffectationPlanPoste.poste_id == aff_plan.poste_id,
                        AffectationPlanPoste.date_debut <= aff_end,
                        or_(
                            AffectationPlanPoste.date_fin.is_(None),
                            AffectationPlanPoste.date_fin >= aff_plan.date_debut,
                        ),
                    )
                )
            ).scalar_one_or_none()
            if overlap is not None:
                await db.rollback()
                raise AppError(
                    409,
                    "Chevauchement de plan de roulement détecté dans l'équipe cible",
                    "CONFLICT_OVERLAP",
                    field="target_equipe_id",
                )
            aff_plan.equipe_id = target_team.id
            moved_aff_plan += 1

        source_affs = (
            await db.execute(
                select(AffectationAgentPoste, User.is_vacant_placeholder)
                .join(User, AffectationAgentPoste.user_id == User.id)
                .where(AffectationAgentPoste.equipe_id == team_id)
            )
        ).all()
        moved_aff = 0
        for aff, is_vacant in source_affs:
            aff_end = aff.date_fin or date.max
            if not is_vacant:
                overlap = (
                    await db.execute(
                        select(AffectationAgentPoste.id)
                        .where(
                            AffectationAgentPoste.equipe_id == target_team.id,
                            AffectationAgentPoste.user_id == aff.user_id,
                            AffectationAgentPoste.date_debut <= aff_end,
                            or_(
                                AffectationAgentPoste.date_fin.is_(None),
                                AffectationAgentPoste.date_fin >= aff.date_debut,
                            ),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if overlap is not None:
                    await db.rollback()
                    raise AppError(
                        409,
                        "Chevauchement d'affectation détecté dans l'équipe cible",
                        "CONFLICT_OVERLAP",
                        field="target_equipe_id",
                    )
            poste_overlap = (
                await db.execute(
                    select(AffectationAgentPoste.id)
                    .where(
                        AffectationAgentPoste.equipe_id == target_team.id,
                        AffectationAgentPoste.poste_id == aff.poste_id,
                        AffectationAgentPoste.date_debut <= aff_end,
                        or_(
                            AffectationAgentPoste.date_fin.is_(None),
                            AffectationAgentPoste.date_fin >= aff.date_debut,
                        ),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if poste_overlap is not None:
                await db.rollback()
                raise AppError(
                    409,
                    "Chevauchement d'affectation sur un poste détecté dans l'équipe cible",
                    "CONFLICT_OVERLAP",
                    field="target_equipe_id",
                )
            aff.equipe_id = target_team.id
            await db.flush()
            moved_aff += 1

        user_res = await db.execute(
            update(User)
            .where(User.equipe_id == team_id)
            .values(
                equipe_id=target_team.id,
                departement_id=target_team.departement_id,
                service_id=target_dept.service_id,
            )
        )
        await db.commit()
        return {
            "moved": {
                "equipe_postes": moved_ep,
                "affectations_agent_poste": moved_aff,
                "affectations_plan_poste": moved_aff_plan,
                "equipe_poste_jours_feries": moved_epjf,
                "users": int(user_res.rowcount or 0),
            }
        }

    ep_ids_subq = select(EquipePoste.id).where(EquipePoste.equipe_id == team_id)
    epjf_res = await db.execute(
        delete(EquipePosteJourFerie).where(
            EquipePosteJourFerie.equipe_poste_id.in_(ep_ids_subq)
        )
    )
    aff_plan_res = await db.execute(
        delete(AffectationPlanPoste).where(AffectationPlanPoste.equipe_id == team_id)
    )
    aff_res = await db.execute(
        delete(AffectationAgentPoste).where(AffectationAgentPoste.equipe_id == team_id)
    )
    ep_res = await db.execute(
        delete(EquipePoste).where(EquipePoste.equipe_id == team_id)
    )
    user_res = await db.execute(
        update(User).where(User.equipe_id == team_id).values(equipe_id=None)
    )
    await db.commit()
    return {
        "detached": {
            "equipe_postes": int(ep_res.rowcount or 0),
            "affectations_agent_poste": int(aff_res.rowcount or 0),
            "affectations_plan_poste": int(aff_plan_res.rowcount or 0),
            "equipe_poste_jours_feries": int(epjf_res.rowcount or 0),
            "users": int(user_res.rowcount or 0),
        }
    }


@router.get("/{team_id}/composition", response_model=TeamCompositionOut)
async def get_equipe_composition(
    team_id: int,
    db: AsyncSession = Depends(get_db),
) -> TeamCompositionOut:
    """Retourne l'équipe, ses postes rattachés (agents, plans, jours fériés) et les agents non affectés."""
    team_row = (
        await db.execute(
            select(Team, Departement.nom, User)
            .join(Departement, Team.departement_id == Departement.id)
            .outerjoin(User, Team.manager_id == User.id)
            .where(Team.id == team_id)
        )
    ).one_or_none()
    if team_row is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="team_id")

    team, dept_nom, manager = team_row
    postes_counts, agents_counts = await _get_team_counts(db, [team.id])
    team_out = _to_out(
        team,
        dept_nom,
        manager,
        postes_count=postes_counts.get(team.id, 0),
        agents_count=agents_counts.get(team.id, 0),
    )

    ep_rows = (
        await db.execute(
            select(EquipePoste, Poste)
            .join(Poste, EquipePoste.poste_id == Poste.id)
            .where(EquipePoste.equipe_id == team_id)
            .order_by(EquipePoste.ordre.asc(), Poste.nom.asc(), EquipePoste.id.asc())
        )
    ).all()

    aff_rows = (
        await db.execute(
            select(AffectationAgentPoste, User)
            .join(User, AffectationAgentPoste.user_id == User.id)
            .where(AffectationAgentPoste.equipe_id == team_id)
            .order_by(
                AffectationAgentPoste.date_debut.asc(),
                User.nom.asc(),
                User.prenom.asc(),
                AffectationAgentPoste.id.asc(),
            )
        )
    ).all()

    today = date.today()
    agents_by_poste: dict[int, list[CompositionAgentOut]] = {}
    agents_hist_by_poste: dict[int, list[CompositionAgentOut]] = {}
    assigned_user_ids: set[int] = set()
    for aff, user in aff_rows:
        is_current_or_future = aff.date_fin is None or aff.date_fin >= today
        if is_current_or_future:
            assigned_user_ids.add(user.id)
            is_active_today = aff.date_debut <= today
            agents_by_poste.setdefault(aff.poste_id, []).append(
                CompositionAgentOut(
                    affectation_id=aff.id,
                    user_id=user.id,
                    matricule=user.matricule,
                    nom=user.nom,
                    prenom=user.prenom,
                    role=user.role.value,
                    date_debut=aff.date_debut,
                    date_fin=aff.date_fin,
                    active=is_active_today,
                    is_vacant_placeholder=user.is_vacant_placeholder,
                )
            )
        else:
            agents_hist_by_poste.setdefault(aff.poste_id, []).append(
                CompositionAgentOut(
                    affectation_id=aff.id,
                    user_id=user.id,
                    matricule=user.matricule,
                    nom=user.nom,
                    prenom=user.prenom,
                    role=user.role.value,
                    date_debut=aff.date_debut,
                    date_fin=aff.date_fin,
                    active=False,
                    is_vacant_placeholder=user.is_vacant_placeholder,
                )
            )

    for hist_list in agents_hist_by_poste.values():
        hist_list.sort(
            key=lambda item: (
                -(item.date_fin.toordinal() if item.date_fin else 0),
                -item.date_debut.toordinal(),
                item.nom,
                item.prenom,
                item.affectation_id,
            )
        )

    plan_rows = (
        await db.execute(
            select(AffectationPlanPoste, PlanRoulement)
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .where(AffectationPlanPoste.equipe_id == team_id)
            .order_by(
                AffectationPlanPoste.date_debut.asc(),
                PlanRoulement.nom.asc(),
                AffectationPlanPoste.id.asc(),
            )
        )
    ).all()

    plans_by_poste: dict[int, list[CompositionPlanOut]] = {}
    plans_hist_by_poste: dict[int, list[CompositionPlanOut]] = {}
    for aff_p, plan in plan_rows:
        is_current_or_future = aff_p.date_fin is None or aff_p.date_fin >= today
        out = CompositionPlanOut(
            affectation_id=aff_p.id,
            plan_roulement_id=plan.id,
            nom=plan.nom,
            duree_semaines=plan.duree_semaines,
            date_debut=aff_p.date_debut,
            date_fin=aff_p.date_fin,
            active=is_current_or_future and aff_p.date_debut <= today,
        )
        if is_current_or_future:
            plans_by_poste.setdefault(aff_p.poste_id, []).append(out)
        else:
            plans_hist_by_poste.setdefault(aff_p.poste_id, []).append(out)

    for hist_list in plans_hist_by_poste.values():
        hist_list.sort(
            key=lambda item: (
                -(item.date_fin.toordinal() if item.date_fin else 0),
                -item.date_debut.toordinal(),
                item.nom,
                item.affectation_id,
            )
        )

    ep_ids = [ep.id for ep, _ in ep_rows]
    jfs_by_ep_id: dict[int, list[CompositionJourFerieOut]] = {}
    if ep_ids:
        jf_rows = (
            await db.execute(
                select(EquipePosteJourFerie.equipe_poste_id, JourFerie)
                .join(
                    JourFerie,
                    EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                )
                .where(EquipePosteJourFerie.equipe_poste_id.in_(ep_ids))
                .order_by(
                    case((JourFerie.type == TypeJourFerie.date_annuel, 0), else_=1),
                    JourFerie.mois.asc().nullslast(),
                    JourFerie.jour.asc().nullslast(),
                    JourFerie.date.asc().nullslast(),
                    JourFerie.nom.asc(),
                    JourFerie.id.asc(),
                )
            )
        ).all()
        for ep_id, jf in jf_rows:
            jfs_by_ep_id.setdefault(int(ep_id), []).append(
                CompositionJourFerieOut(
                    id=jf.id,
                    nom=jf.nom,
                    jour=jf.jour,
                    mois=jf.mois,
                    date=jf.date,
                    type=jf.type.value,
                    service_id=jf.service_id,
                )
            )

    postes_out = [
        CompositionPosteOut(
            id=ep.id,
            poste_id=poste.id,
            nom=poste.nom,
            ordre=ep.ordre,
            agents=agents_by_poste.get(poste.id, []),
            agents_historique=agents_hist_by_poste.get(poste.id, []),
            plans_roulement=plans_by_poste.get(poste.id, []),
            plans_roulement_historique=plans_hist_by_poste.get(poste.id, []),
            jours_feries=jfs_by_ep_id.get(ep.id, []),
        )
        for ep, poste in ep_rows
    ]

    unassigned_stmt = select(User).where(User.equipe_id == team_id)
    if assigned_user_ids:
        unassigned_stmt = unassigned_stmt.where(User.id.notin_(assigned_user_ids))
    unassigned_stmt = unassigned_stmt.order_by(User.nom, User.prenom, User.id)
    unassigned_rows = (await db.execute(unassigned_stmt)).scalars().all()
    unassigned_out = [
        CompositionUnassignedAgentOut(
            id=u.id,
            matricule=u.matricule,
            nom=u.nom,
            prenom=u.prenom,
            role=u.role.value,
        )
        for u in unassigned_rows
    ]

    return TeamCompositionOut(
        team=team_out,
        postes=postes_out,
        unassigned_agents=unassigned_out,
    )


@router.post(
    "/{team_id}/postes",
    response_model=TeamPosteLinkOut,
    status_code=status.HTTP_201_CREATED,
)
async def attach_poste_to_equipe(
    team_id: int,
    payload: TeamPosteAttachRequest,
    db: AsyncSession = Depends(get_db),
) -> TeamPosteLinkOut:
    """Associe un poste existant à une équipe."""
    await _get_team_or_404(db, team_id)
    poste = (
        await db.execute(select(Poste).where(Poste.id == payload.poste_id))
    ).scalar_one_or_none()
    if poste is None:
        raise AppError(404, "Poste introuvable", "NOT_FOUND", field="poste_id")

    ep = EquipePoste(
        equipe_id=team_id, poste_id=payload.poste_id, ordre=payload.ordre
    )
    db.add(ep)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Ce poste est déjà rattaché à cette équipe",
            "CONFLICT_DUPLICATE",
            field="poste_id",
        ) from exc
    await db.refresh(ep)
    return TeamPosteLinkOut(
        id=ep.id,
        equipe_id=ep.equipe_id,
        poste_id=poste.id,
        nom=poste.nom,
        ordre=ep.ordre,
    )


@router.put("/{team_id}/postes/{poste_id}", response_model=TeamPosteOrdreOut)
async def update_equipe_poste_ordre(
    team_id: int,
    poste_id: int,
    payload: TeamPosteOrdreUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> TeamPosteOrdreOut:
    """Met à jour l'ordre d'affichage d'un poste dans une équipe."""
    await _get_team_or_404(db, team_id)
    ep = await _get_equipe_poste_or_404(db, team_id, poste_id)
    ep.ordre = payload.ordre
    await db.commit()
    await db.refresh(ep)
    return TeamPosteOrdreOut(
        id=ep.id,
        equipe_id=ep.equipe_id,
        poste_id=ep.poste_id,
        ordre=ep.ordre,
    )


@router.delete("/{team_id}/postes/{poste_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_poste_from_equipe(
    team_id: int,
    poste_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Détache un poste d'une équipe s'il n'a aucune affectation ni jour férié associé."""
    await _get_team_or_404(db, team_id)
    ep = await _get_equipe_poste_or_404(db, team_id, poste_id)

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentPoste.id)).where(
                    AffectationAgentPoste.equipe_id == team_id,
                    AffectationAgentPoste.poste_id == poste_id,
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
                .where(
                    AffectationAgentPoste.equipe_id == team_id,
                    AffectationAgentPoste.poste_id == poste_id,
                )
                .order_by(User.nom, User.prenom, AffectationAgentPoste.id)
                .limit(10)
            )
        ).all()
    ]

    aff_plan_count = int(
        (
            await db.execute(
                select(func.count(AffectationPlanPoste.id)).where(
                    AffectationPlanPoste.equipe_id == team_id,
                    AffectationPlanPoste.poste_id == poste_id,
                )
            )
        ).scalar_one()
    )
    aff_plan_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(AffectationPlanPoste.id, PlanRoulement.nom)
                .join(
                    PlanRoulement,
                    AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
                )
                .where(
                    AffectationPlanPoste.equipe_id == team_id,
                    AffectationPlanPoste.poste_id == poste_id,
                )
                .order_by(PlanRoulement.nom, AffectationPlanPoste.id)
                .limit(10)
            )
        ).all()
    ]

    epjf_count = int(
        (
            await db.execute(
                select(func.count(EquipePosteJourFerie.id)).where(
                    EquipePosteJourFerie.equipe_poste_id == ep.id
                )
            )
        ).scalar_one()
    )
    epjf_rows = [
        (
            row.id,
            f"{row.date.isoformat() if row.date is not None else f'{row.jour:02d}/{row.mois:02d}'} — {row.nom}",
        )
        for row in (
            await db.execute(
                select(
                    EquipePosteJourFerie.id,
                    JourFerie.jour,
                    JourFerie.mois,
                    JourFerie.date,
                    JourFerie.nom,
                )
                .join(
                    JourFerie,
                    EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                )
                .where(EquipePosteJourFerie.equipe_poste_id == ep.id)
                .order_by(
                    JourFerie.mois.asc().nullslast(),
                    JourFerie.jour.asc().nullslast(),
                    JourFerie.date.asc().nullslast(),
                    JourFerie.nom,
                    EquipePosteJourFerie.id,
                )
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="equipe_poste",
        entity_id=ep.id,
        field="poste_id",
        can_close=False,
        links=[
            build_link_group(
                "affectations_agent_poste",
                "Agents affectés à ce poste",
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
        detail="Impossible de détacher ce poste car des affectations ou jours fériés y sont associés dans cette équipe",
    )

    await db.delete(ep)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{team_id}/postes/{poste_id}/agents",
    response_model=CompositionAgentOut,
    status_code=status.HTTP_201_CREATED,
)
async def assign_agent_to_equipe_poste(
    team_id: int,
    poste_id: int,
    payload: AgentPosteAssignRequest,
    db: AsyncSession = Depends(get_db),
) -> CompositionAgentOut:
    """Affecte un agent à un poste d'une équipe sur une période sans chevauchement."""
    team = await _get_team_or_404(db, team_id)
    await _get_equipe_poste_or_404(db, team_id, poste_id)

    user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")

    new_end = payload.date_fin or date.max
    if not user.is_vacant_placeholder:
        overlap = (
            await db.execute(
                select(AffectationAgentPoste.id).where(
                    AffectationAgentPoste.user_id == payload.user_id,
                    AffectationAgentPoste.date_debut <= new_end,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= payload.date_debut,
                    ),
                )
            )
        ).scalar_one_or_none()
        if overlap is not None:
            raise AppError(
                409,
                "Cet agent est déjà affecté à un poste sur cette période",
                "CONFLICT_OVERLAP",
                field="date_debut",
            )

    poste_occ = (
        await db.execute(
            select(User)
            .join(AffectationAgentPoste, AffectationAgentPoste.user_id == User.id)
            .where(
                AffectationAgentPoste.equipe_id == team_id,
                AffectationAgentPoste.poste_id == poste_id,
                AffectationAgentPoste.date_debut <= new_end,
                or_(
                    AffectationAgentPoste.date_fin.is_(None),
                    AffectationAgentPoste.date_fin >= payload.date_debut,
                ),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if poste_occ is not None:
        raise AppError(
            409,
            f"Ce poste est déjà occupé par {poste_occ.prenom} {poste_occ.nom} dans cette équipe sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )

    aff = AffectationAgentPoste(
        user_id=payload.user_id,
        poste_id=poste_id,
        equipe_id=team_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        allow_multi_poste=user.is_vacant_placeholder,
    )
    db.add(aff)

    today = date.today()
    is_active_today = payload.date_debut <= today and (
        payload.date_fin is None or payload.date_fin >= today
    )
    if is_active_today and not user.is_vacant_placeholder:
        dept = await _get_departement_or_404(db, team.departement_id)
        user.equipe_id = team.id
        user.departement_id = team.departement_id
        user.service_id = dept.service_id

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Chevauchement d'affectation détecté sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        ) from exc
    await db.refresh(aff)
    return CompositionAgentOut(
        affectation_id=aff.id,
        user_id=user.id,
        matricule=user.matricule,
        nom=user.nom,
        prenom=user.prenom,
        role=user.role.value,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        active=is_active_today,
        is_vacant_placeholder=user.is_vacant_placeholder,
    )


@router.put(
    "/{team_id}/affectations/{affectation_id}",
    response_model=CompositionAgentOut,
)
async def update_equipe_affectation(
    team_id: int,
    affectation_id: int,
    payload: AgentPosteUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> CompositionAgentOut:
    """Met à jour les dates d'une affectation agent-poste (clôture ou modification)."""
    team = await _get_team_or_404(db, team_id)
    aff = (
        await db.execute(
            select(AffectationAgentPoste).where(
                AffectationAgentPoste.id == affectation_id,
                AffectationAgentPoste.equipe_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if aff is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="affectation_id"
        )

    updates = payload.model_dump(exclude_unset=True)
    new_debut = updates.get("date_debut", aff.date_debut)
    new_fin = updates["date_fin"] if "date_fin" in updates else aff.date_fin

    if new_fin is not None and new_fin < new_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    user = (
        await db.execute(select(User).where(User.id == aff.user_id))
    ).scalar_one()

    new_end = new_fin or date.max
    if not user.is_vacant_placeholder:
        overlap = (
            await db.execute(
                select(AffectationAgentPoste.id).where(
                    AffectationAgentPoste.user_id == aff.user_id,
                    AffectationAgentPoste.id != affectation_id,
                    AffectationAgentPoste.date_debut <= new_end,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= new_debut,
                    ),
                )
            )
        ).scalar_one_or_none()
        if overlap is not None:
            raise AppError(
                409,
                "Cet agent est déjà affecté à un poste sur cette période",
                "CONFLICT_OVERLAP",
                field="date_debut",
            )

    poste_occ = (
        await db.execute(
            select(User)
            .join(AffectationAgentPoste, AffectationAgentPoste.user_id == User.id)
            .where(
                AffectationAgentPoste.equipe_id == team_id,
                AffectationAgentPoste.poste_id == aff.poste_id,
                AffectationAgentPoste.id != affectation_id,
                AffectationAgentPoste.date_debut <= new_end,
                or_(
                    AffectationAgentPoste.date_fin.is_(None),
                    AffectationAgentPoste.date_fin >= new_debut,
                ),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if poste_occ is not None:
        raise AppError(
            409,
            f"Ce poste est déjà occupé par {poste_occ.prenom} {poste_occ.nom} dans cette équipe sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )

    aff.date_debut = new_debut
    aff.date_fin = new_fin
    aff.allow_multi_poste = user.is_vacant_placeholder

    today = date.today()
    is_active_today = new_debut <= today and (
        new_fin is None or new_fin >= today
    )
    if is_active_today and not user.is_vacant_placeholder:
        dept = await _get_departement_or_404(db, team.departement_id)
        user.equipe_id = team.id
        user.departement_id = team.departement_id
        user.service_id = dept.service_id

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Chevauchement d'affectation détecté sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        ) from exc
    await db.refresh(aff)
    return CompositionAgentOut(
        affectation_id=aff.id,
        user_id=user.id,
        matricule=user.matricule,
        nom=user.nom,
        prenom=user.prenom,
        role=user.role.value,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        active=is_active_today,
        is_vacant_placeholder=user.is_vacant_placeholder,
    )


@router.delete(
    "/{team_id}/affectations/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_equipe_affectation(
    team_id: int,
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation agent-poste appartenant à l'équipe."""
    aff = (
        await db.execute(
            select(AffectationAgentPoste).where(
                AffectationAgentPoste.id == affectation_id,
                AffectationAgentPoste.equipe_id == team_id,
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


@router.post(
    "/{team_id}/postes/{poste_id}/plans-roulement",
    response_model=CompositionPlanOut,
    status_code=status.HTTP_201_CREATED,
)
async def assign_plan_to_equipe_poste(
    team_id: int,
    poste_id: int,
    payload: PlanPosteAssignRequest,
    db: AsyncSession = Depends(get_db),
) -> CompositionPlanOut:
    """Affecte un plan de roulement à un poste d'équipe sur une période sans chevauchement."""
    team = await _get_team_or_404(db, team_id)
    await _get_equipe_poste_or_404(db, team_id, poste_id)

    plan = (
        await db.execute(
            select(PlanRoulement).where(PlanRoulement.id == payload.plan_roulement_id)
        )
    ).scalar_one_or_none()
    if plan is None:
        raise AppError(
            404,
            "Plan de roulement introuvable",
            "NOT_FOUND",
            field="plan_roulement_id",
        )

    dept = await _get_departement_or_404(db, team.departement_id)
    if plan.service_id != dept.service_id:
        raise AppError(
            422,
            "Ce plan de roulement n'appartient pas au service de l'équipe",
            "PLAN_ROULEMENT_SERVICE_MISMATCH",
            field="plan_roulement_id",
        )

    new_end = payload.date_fin or date.max
    overlap = (
        await db.execute(
            select(AffectationPlanPoste.id).where(
                AffectationPlanPoste.equipe_id == team_id,
                AffectationPlanPoste.poste_id == poste_id,
                AffectationPlanPoste.date_debut <= new_end,
                or_(
                    AffectationPlanPoste.date_fin.is_(None),
                    AffectationPlanPoste.date_fin >= payload.date_debut,
                ),
            )
        )
    ).scalar_one_or_none()
    if overlap is not None:
        raise AppError(
            409,
            "Un plan de roulement est déjà affecté à ce poste sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )

    aff = AffectationPlanPoste(
        plan_roulement_id=plan.id,
        poste_id=poste_id,
        equipe_id=team_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )
    db.add(aff)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Chevauchement d'affectation détecté sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        ) from exc
    await db.refresh(aff)

    today = date.today()
    is_active_today = aff.date_debut <= today and (
        aff.date_fin is None or aff.date_fin >= today
    )
    return CompositionPlanOut(
        affectation_id=aff.id,
        plan_roulement_id=plan.id,
        nom=plan.nom,
        duree_semaines=plan.duree_semaines,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        active=is_active_today,
    )


@router.put(
    "/{team_id}/affectations-plan/{affectation_id}",
    response_model=CompositionPlanOut,
)
async def update_equipe_plan_affectation(
    team_id: int,
    affectation_id: int,
    payload: PlanPosteUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> CompositionPlanOut:
    """Met à jour les dates d'une affectation plan-poste."""
    await _get_team_or_404(db, team_id)
    aff = (
        await db.execute(
            select(AffectationPlanPoste).where(
                AffectationPlanPoste.id == affectation_id,
                AffectationPlanPoste.equipe_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if aff is None:
        raise AppError(
            404,
            "Affectation de plan introuvable",
            "NOT_FOUND",
            field="affectation_id",
        )

    updates = payload.model_dump(exclude_unset=True)
    new_debut = updates.get("date_debut", aff.date_debut)
    new_fin = updates["date_fin"] if "date_fin" in updates else aff.date_fin

    if new_fin is not None and new_fin < new_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    new_end = new_fin or date.max
    overlap = (
        await db.execute(
            select(AffectationPlanPoste.id).where(
                AffectationPlanPoste.equipe_id == team_id,
                AffectationPlanPoste.poste_id == aff.poste_id,
                AffectationPlanPoste.id != affectation_id,
                AffectationPlanPoste.date_debut <= new_end,
                or_(
                    AffectationPlanPoste.date_fin.is_(None),
                    AffectationPlanPoste.date_fin >= new_debut,
                ),
            )
        )
    ).scalar_one_or_none()
    if overlap is not None:
        raise AppError(
            409,
            "Un plan de roulement est déjà affecté à ce poste sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )

    aff.date_debut = new_debut
    aff.date_fin = new_fin
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Chevauchement d'affectation détecté sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        ) from exc
    await db.refresh(aff)

    plan = (
        await db.execute(
            select(PlanRoulement).where(PlanRoulement.id == aff.plan_roulement_id)
        )
    ).scalar_one()

    today = date.today()
    is_active_today = new_debut <= today and (
        new_fin is None or new_fin >= today
    )
    return CompositionPlanOut(
        affectation_id=aff.id,
        plan_roulement_id=plan.id,
        nom=plan.nom,
        duree_semaines=plan.duree_semaines,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        active=is_active_today,
    )


@router.delete(
    "/{team_id}/affectations-plan/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_equipe_plan_affectation(
    team_id: int,
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation plan-poste appartenant à l'équipe."""
    aff = (
        await db.execute(
            select(AffectationPlanPoste).where(
                AffectationPlanPoste.id == affectation_id,
                AffectationPlanPoste.equipe_id == team_id,
            )
        )
    ).scalar_one_or_none()
    if aff is None:
        raise AppError(
            404,
            "Affectation de plan introuvable",
            "NOT_FOUND",
            field="affectation_id",
        )

    await db.delete(aff)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{team_id}/postes/{poste_id}/jours-feries",
    response_model=CompositionJourFerieOut,
    status_code=status.HTTP_201_CREATED,
)
async def attach_jour_ferie_to_equipe_poste(
    team_id: int,
    poste_id: int,
    payload: EquipePosteJourFerieAttachRequest,
    db: AsyncSession = Depends(get_db),
) -> CompositionJourFerieOut:
    """Associe un jour férié à un poste d'une équipe."""
    team = await _get_team_or_404(db, team_id)
    ep = await _get_equipe_poste_or_404(db, team_id, poste_id)

    jf = (
        await db.execute(
            select(JourFerie).where(JourFerie.id == payload.jour_ferie_id)
        )
    ).scalar_one_or_none()
    if jf is None:
        raise AppError(
            404, "Jour férié introuvable", "NOT_FOUND", field="jour_ferie_id"
        )

    dept = await _get_departement_or_404(db, team.departement_id)
    if jf.service_id is not None and jf.service_id != dept.service_id:
        raise AppError(
            422,
            "Ce jour férié n'appartient pas au service de l'équipe",
            "JOUR_FERIE_SERVICE_MISMATCH",
            field="jour_ferie_id",
        )

    link = EquipePosteJourFerie(equipe_poste_id=ep.id, jour_ferie_id=jf.id)
    db.add(link)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Ce jour férié est déjà associé à ce poste",
            "CONFLICT_DUPLICATE",
            field="jour_ferie_id",
        ) from exc

    return CompositionJourFerieOut(
        id=jf.id,
        nom=jf.nom,
        jour=jf.jour,
        mois=jf.mois,
        date=jf.date,
        type=jf.type.value,
        service_id=jf.service_id,
    )


@router.delete(
    "/{team_id}/postes/{poste_id}/jours-feries/{jour_ferie_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def detach_jour_ferie_from_equipe_poste(
    team_id: int,
    poste_id: int,
    jour_ferie_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Dissocie un jour férié d'un poste d'une équipe."""
    await _get_team_or_404(db, team_id)
    ep = await _get_equipe_poste_or_404(db, team_id, poste_id)

    link = (
        await db.execute(
            select(EquipePosteJourFerie).where(
                EquipePosteJourFerie.equipe_poste_id == ep.id,
                EquipePosteJourFerie.jour_ferie_id == jour_ferie_id,
            )
        )
    ).scalar_one_or_none()
    if link is None:
        raise AppError(
            404,
            "Ce jour férié n'est pas associé à ce poste",
            "NOT_FOUND",
            field="jour_ferie_id",
        )

    await db.delete(link)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
