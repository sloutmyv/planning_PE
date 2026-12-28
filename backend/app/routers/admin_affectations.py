"""Endpoints CRUD centralisés d'administration pour les Affectations périodiques."""
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.plan_roulement import PlanRoulement
from app.models.poste import Poste
from app.models.service import Service
from app.models.team import Team
from app.models.user import User
from app.schemas.affectation import (
    AffectationAgentPosteCreate,
    AffectationAgentPosteOut,
    AffectationAgentPosteUpdate,
    AffectationPlanPosteCreate,
    AffectationPlanPosteOut,
    AffectationPlanPosteUpdate,
    AffectationsListOut,
    AffectationStatus,
)
from app.schemas.common import build_paginated

router = APIRouter(
    prefix="/affectations",
    tags=["admin-affectations"],
    dependencies=[Depends(require_admin)],
)


def _compute_status(
    date_debut: date, date_fin: date | None, today: date
) -> tuple[AffectationStatus, bool]:
    """Calcule le statut ('active', 'upcoming', 'past') et le booléen active."""
    if date_fin is not None and date_fin < today:
        return "past", False
    if date_debut > today:
        return "upcoming", False
    return "active", True


def _apply_status_filter(
    filters: list[Any], model: Any, status_filter: str, today: date
) -> None:
    """Ajoute les prédicats SQL correspondant au filtre de statut."""
    if status_filter == "active":
        filters.extend(
            [
                model.date_debut <= today,
                or_(model.date_fin.is_(None), model.date_fin >= today),
            ]
        )
    elif status_filter == "upcoming":
        filters.append(model.date_debut > today)
    elif status_filter == "past":
        filters.extend([model.date_fin.is_not(None), model.date_fin < today])


def _build_agent_poste_out(
    aff: AffectationAgentPoste,
    *,
    user_matricule: str,
    user_nom: str,
    user_prenom: str,
    service_id: int,
    service_nom: str,
    departement_id: int,
    departement_nom: str,
    equipe_nom: str,
    poste_nom: str,
    poste_ordre: int | None = None,
    today: date,
) -> AffectationAgentPosteOut:
    aff_status, active = _compute_status(aff.date_debut, aff.date_fin, today)
    return AffectationAgentPosteOut(
        id=aff.id,
        user_id=aff.user_id,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id,
        service_nom=service_nom,
        departement_id=departement_id,
        departement_nom=departement_nom,
        equipe_id=aff.equipe_id,
        equipe_nom=equipe_nom,
        equipe_poste_id=aff.equipe_poste_id,
        poste_id=aff.poste_id,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        status=aff_status,
        active=active,
        created_at=aff.created_at,
        updated_at=aff.updated_at,
    )


def _build_plan_poste_out(
    aff: AffectationPlanPoste,
    *,
    plan_roulement_nom: str,
    plan_duree_semaines: int,
    service_id: int,
    service_nom: str,
    departement_id: int,
    departement_nom: str,
    equipe_nom: str,
    poste_nom: str,
    poste_ordre: int | None = None,
    today: date,
) -> AffectationPlanPosteOut:
    aff_status, active = _compute_status(aff.date_debut, aff.date_fin, today)
    return AffectationPlanPosteOut(
        id=aff.id,
        plan_roulement_id=aff.plan_roulement_id,
        plan_roulement_nom=plan_roulement_nom,
        plan_duree_semaines=plan_duree_semaines,
        service_id=service_id,
        service_nom=service_nom,
        departement_id=departement_id,
        departement_nom=departement_nom,
        equipe_id=aff.equipe_id,
        equipe_nom=equipe_nom,
        equipe_poste_id=aff.equipe_poste_id,
        poste_id=aff.poste_id,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        date_debut=aff.date_debut,
        date_fin=aff.date_fin,
        status=aff_status,
        active=active,
        created_at=aff.created_at,
        updated_at=aff.updated_at,
    )


async def _get_slot_context(
    db: AsyncSession,
    equipe_id: int,
    poste_id: int | None = None,
    equipe_poste_id: int | None = None,
) -> tuple[Team, Departement, Service, EquipePoste, Poste]:
    """Résout et vérifie l'équipe, son département/service et l'instance équipe-poste."""
    row = (
        await db.execute(
            select(Team, Departement, Service)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .where(Team.id == equipe_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
    team, dept, service = row

    if equipe_poste_id is not None:
        ep_row = (
            await db.execute(
                select(EquipePoste, Poste)
                .join(Poste, EquipePoste.poste_id == Poste.id)
                .where(
                    EquipePoste.id == equipe_poste_id,
                    EquipePoste.equipe_id == equipe_id,
                )
            )
        ).one_or_none()
        if ep_row is None:
            raise AppError(
                404,
                "Cette instance de poste n'est pas rattachée à cette équipe",
                "NOT_FOUND",
                field="equipe_poste_id",
            )
        ep, poste = ep_row
        if poste_id is not None and ep.poste_id != poste_id:
            raise AppError(
                422,
                "Le poste indiqué ne correspond pas à cette instance d'équipe-poste",
                "VALIDATION_ERROR",
                field="poste_id",
            )
        return team, dept, service, ep, poste

    ep_rows = (
        await db.execute(
            select(EquipePoste, Poste)
            .join(Poste, EquipePoste.poste_id == Poste.id)
            .where(
                EquipePoste.equipe_id == equipe_id,
                EquipePoste.poste_id == poste_id,
            )
        )
    ).all()
    if not ep_rows:
        raise AppError(
            404,
            "Ce poste n'est pas rattaché à cette équipe",
            "NOT_FOUND",
            field="poste_id",
        )
    if len(ep_rows) > 1:
        raise AppError(
            409,
            "Ce poste est rattaché plusieurs fois à cette équipe ; veuillez préciser equipe_poste_id",
            "AMBIGUOUS_POSTE",
            field="poste_id",
        )
    ep, poste = ep_rows[0]
    return team, dept, service, ep, poste


async def _check_agent_poste_overlaps(
    db: AsyncSession,
    *,
    user_id: int,
    equipe_poste_id: int,
    date_debut: date,
    date_fin: date | None,
    exclude_id: int | None = None,
    allow_multi_poste: bool = False,
) -> None:
    """Vérifie le double anti-chevauchement (agent et instance équipe-poste)."""
    new_end = date_fin or date.max

    if not allow_multi_poste:
        user_conditions = [
            AffectationAgentPoste.user_id == user_id,
            AffectationAgentPoste.date_debut <= new_end,
            or_(
                AffectationAgentPoste.date_fin.is_(None),
                AffectationAgentPoste.date_fin >= date_debut,
            ),
        ]
        if exclude_id is not None:
            user_conditions.append(AffectationAgentPoste.id != exclude_id)

        user_overlap = (
            await db.execute(
                select(AffectationAgentPoste, User.prenom, User.nom, Team.nom, Poste.nom)
                .join(User, AffectationAgentPoste.user_id == User.id)
                .join(Team, AffectationAgentPoste.equipe_id == Team.id)
                .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
                .where(*user_conditions)
                .limit(1)
            )
        ).one_or_none()
        if user_overlap is not None:
            ov_aff, ov_prenom, ov_nom, ov_team_nom, ov_poste_nom = user_overlap
            debut_fr = ov_aff.date_debut.strftime("%d/%m/%Y")
            if ov_aff.date_fin is None:
                detail = (
                    f"{ov_prenom} {ov_nom} est déjà affecté au poste « {ov_poste_nom} » "
                    f"(équipe « {ov_team_nom} ») à partir du {debut_fr}"
                )
            else:
                fin_fr = ov_aff.date_fin.strftime("%d/%m/%Y")
                detail = (
                    f"{ov_prenom} {ov_nom} est déjà affecté au poste « {ov_poste_nom} » "
                    f"(équipe « {ov_team_nom} ») du {debut_fr} au {fin_fr}"
                )
            raise AppError(
                409,
                detail,
                "CONFLICT_OVERLAP",
                field="date_debut",
            )

    slot_conditions = [
        AffectationAgentPoste.equipe_poste_id == equipe_poste_id,
        AffectationAgentPoste.date_debut <= new_end,
        or_(
            AffectationAgentPoste.date_fin.is_(None),
            AffectationAgentPoste.date_fin >= date_debut,
        ),
    ]
    if exclude_id is not None:
        slot_conditions.append(AffectationAgentPoste.id != exclude_id)

    poste_occ = (
        await db.execute(
            select(User)
            .join(AffectationAgentPoste, AffectationAgentPoste.user_id == User.id)
            .where(*slot_conditions)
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


async def _check_plan_poste_overlap(
    db: AsyncSession,
    *,
    equipe_poste_id: int,
    date_debut: date,
    date_fin: date | None,
    exclude_id: int | None = None,
) -> None:
    """Vérifie l'anti-chevauchement sur l'instance équipe-poste pour un plan."""
    new_end = date_fin or date.max
    conditions = [
        AffectationPlanPoste.equipe_poste_id == equipe_poste_id,
        AffectationPlanPoste.date_debut <= new_end,
        or_(
            AffectationPlanPoste.date_fin.is_(None),
            AffectationPlanPoste.date_fin >= date_debut,
        ),
    ]
    if exclude_id is not None:
        conditions.append(AffectationPlanPoste.id != exclude_id)

    overlap = (
        await db.execute(select(AffectationPlanPoste.id).where(*conditions).limit(1))
    ).scalar_one_or_none()
    if overlap is not None:
        raise AppError(
            409,
            "Un plan de roulement est déjà affecté à ce poste sur cette période",
            "CONFLICT_OVERLAP",
            field="date_debut",
        )


async def _commit_or_409(db: AsyncSession) -> None:
    """Valide la transaction en convertissant un IntegrityError d'exclusion en 409 CONFLICT_OVERLAP."""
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


@router.get("", response_model=AffectationsListOut)
async def list_affectations(
    kind: Literal["all", "agent_poste", "plan_poste"] = Query("all"),
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    poste_id: int | None = Query(None),
    user_id: int | None = Query(None),
    plan_roulement_id: int | None = Query(None),
    status_filter: Literal["all", "active", "upcoming", "past"] = Query(
        "all", alias="status"
    ),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> AffectationsListOut:
    """Liste paginée et filtrée des affectations périodiques agent-poste et plan-poste."""
    today = date.today()
    search_pattern = f"%{search.strip()}%" if search is not None and search.strip() else None

    if kind == "plan_poste":
        agent_postes_out = build_paginated(
            items=[], total=0, page=page, page_size=page_size
        )
    else:
        ap_filters: list[Any] = []
        if service_id is not None:
            ap_filters.append(Service.id == service_id)
        if departement_id is not None:
            ap_filters.append(Departement.id == departement_id)
        if equipe_id is not None:
            ap_filters.append(Team.id == equipe_id)
        if poste_id is not None:
            ap_filters.append(Poste.id == poste_id)
        if user_id is not None:
            ap_filters.append(AffectationAgentPoste.user_id == user_id)
        _apply_status_filter(ap_filters, AffectationAgentPoste, status_filter, today)
        if search_pattern is not None:
            ap_filters.append(
                or_(
                    User.matricule.ilike(search_pattern),
                    User.nom.ilike(search_pattern),
                    User.prenom.ilike(search_pattern),
                    Poste.nom.ilike(search_pattern),
                    Team.nom.ilike(search_pattern),
                )
            )

        ap_count_stmt = (
            select(func.count(AffectationAgentPoste.id))
            .join(User, AffectationAgentPoste.user_id == User.id)
            .join(Team, AffectationAgentPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
        )
        ap_items_stmt = (
            select(
                AffectationAgentPoste,
                User.matricule,
                User.nom,
                User.prenom,
                Service.id,
                Service.nom,
                Departement.id,
                Departement.nom,
                Team.nom,
                Poste.nom,
                EquipePoste.ordre,
            )
            .join(User, AffectationAgentPoste.user_id == User.id)
            .join(Team, AffectationAgentPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
            .outerjoin(
                EquipePoste,
                EquipePoste.id == AffectationAgentPoste.equipe_poste_id,
            )
        )
        if ap_filters:
            ap_count_stmt = ap_count_stmt.where(*ap_filters)
            ap_items_stmt = ap_items_stmt.where(*ap_filters)

        ap_total = int((await db.execute(ap_count_stmt)).scalar_one())
        ap_items_stmt = (
            ap_items_stmt.order_by(
                Service.nom.asc(),
                Departement.ordre.asc(),
                Team.ordre.asc(),
                Team.nom.asc(),
                EquipePoste.ordre.asc().nullslast(),
                Poste.nom.asc(),
                AffectationAgentPoste.equipe_poste_id.asc(),
                AffectationAgentPoste.date_debut.desc(),
                AffectationAgentPoste.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        ap_rows = (await db.execute(ap_items_stmt)).all()
        agent_postes_out = build_paginated(
            items=[
                _build_agent_poste_out(
                    aff,
                    user_matricule=u_mat,
                    user_nom=u_nom,
                    user_prenom=u_prenom,
                    service_id=srv_id,
                    service_nom=srv_nom,
                    departement_id=dept_id,
                    departement_nom=dept_nom,
                    equipe_nom=eq_nom,
                    poste_nom=p_nom,
                    poste_ordre=p_ordre,
                    today=today,
                )
                for (
                    aff,
                    u_mat,
                    u_nom,
                    u_prenom,
                    srv_id,
                    srv_nom,
                    dept_id,
                    dept_nom,
                    eq_nom,
                    p_nom,
                    p_ordre,
                ) in ap_rows
            ],
            total=ap_total,
            page=page,
            page_size=page_size,
        )

    if kind == "agent_poste":
        plan_postes_out = build_paginated(
            items=[], total=0, page=page, page_size=page_size
        )
    else:
        pp_filters: list[Any] = []
        if service_id is not None:
            pp_filters.append(Service.id == service_id)
        if departement_id is not None:
            pp_filters.append(Departement.id == departement_id)
        if equipe_id is not None:
            pp_filters.append(Team.id == equipe_id)
        if poste_id is not None:
            pp_filters.append(Poste.id == poste_id)
        if plan_roulement_id is not None:
            pp_filters.append(
                AffectationPlanPoste.plan_roulement_id == plan_roulement_id
            )
        _apply_status_filter(pp_filters, AffectationPlanPoste, status_filter, today)
        if search_pattern is not None:
            pp_filters.append(
                or_(
                    PlanRoulement.nom.ilike(search_pattern),
                    Poste.nom.ilike(search_pattern),
                    Team.nom.ilike(search_pattern),
                )
            )

        pp_count_stmt = (
            select(func.count(AffectationPlanPoste.id))
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .join(Team, AffectationPlanPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationPlanPoste.poste_id == Poste.id)
        )
        pp_items_stmt = (
            select(
                AffectationPlanPoste,
                PlanRoulement.nom,
                PlanRoulement.duree_semaines,
                Service.id,
                Service.nom,
                Departement.id,
                Departement.nom,
                Team.nom,
                Poste.nom,
                EquipePoste.ordre,
            )
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .join(Team, AffectationPlanPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationPlanPoste.poste_id == Poste.id)
            .outerjoin(
                EquipePoste,
                EquipePoste.id == AffectationPlanPoste.equipe_poste_id,
            )
        )
        if pp_filters:
            pp_count_stmt = pp_count_stmt.where(*pp_filters)
            pp_items_stmt = pp_items_stmt.where(*pp_filters)

        pp_total = int((await db.execute(pp_count_stmt)).scalar_one())
        pp_items_stmt = (
            pp_items_stmt.order_by(
                Service.nom.asc(),
                Departement.ordre.asc(),
                Team.ordre.asc(),
                Team.nom.asc(),
                EquipePoste.ordre.asc().nullslast(),
                Poste.nom.asc(),
                AffectationPlanPoste.equipe_poste_id.asc(),
                AffectationPlanPoste.date_debut.desc(),
                AffectationPlanPoste.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        pp_rows = (await db.execute(pp_items_stmt)).all()
        plan_postes_out = build_paginated(
            items=[
                _build_plan_poste_out(
                    aff,
                    plan_roulement_nom=plan_nom,
                    plan_duree_semaines=plan_duree,
                    service_id=srv_id,
                    service_nom=srv_nom,
                    departement_id=dept_id,
                    departement_nom=dept_nom,
                    equipe_nom=eq_nom,
                    poste_nom=p_nom,
                    poste_ordre=p_ordre,
                    today=today,
                )
                for (
                    aff,
                    plan_nom,
                    plan_duree,
                    srv_id,
                    srv_nom,
                    dept_id,
                    dept_nom,
                    eq_nom,
                    p_nom,
                    p_ordre,
                ) in pp_rows
            ],
            total=pp_total,
            page=page,
            page_size=page_size,
        )

    return AffectationsListOut(
        agent_postes=agent_postes_out,
        plan_postes=plan_postes_out,
    )


@router.post(
    "/agent-poste",
    response_model=AffectationAgentPosteOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_poste_affectation(
    payload: AffectationAgentPosteCreate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentPosteOut:
    """Crée une affectation périodique agent-poste sans chevauchement."""
    team, dept, service, ep, poste = await _get_slot_context(
        db, payload.equipe_id, payload.poste_id, payload.equipe_poste_id
    )
    user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")

    await _check_agent_poste_overlaps(
        db,
        user_id=payload.user_id,
        equipe_poste_id=ep.id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        allow_multi_poste=user.is_vacant_placeholder,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    dept_id_val = dept.id
    dept_nom = dept.nom
    equipe_nom = team.nom
    poste_nom = poste.nom
    poste_ordre = ep.ordre

    aff = AffectationAgentPoste(
        user_id=payload.user_id,
        equipe_poste_id=ep.id,
        poste_id=ep.poste_id,
        equipe_id=payload.equipe_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        allow_multi_poste=user.is_vacant_placeholder,
    )
    db.add(aff)

    today = date.today()
    if (
        not user.is_vacant_placeholder
        and payload.date_debut <= today
        and (payload.date_fin is None or payload.date_fin >= today)
    ):
        user.equipe_id = team.id
        user.departement_id = dept_id_val
        user.service_id = service_id_val

    await _commit_or_409(db)
    await db.refresh(aff)
    return _build_agent_poste_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        departement_id=dept_id_val,
        departement_nom=dept_nom,
        equipe_nom=equipe_nom,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        today=today,
    )


@router.put(
    "/agent-poste/{affectation_id}",
    response_model=AffectationAgentPosteOut,
)
async def update_agent_poste_affectation(
    affectation_id: int,
    payload: AffectationAgentPosteUpdate,
    db: AsyncSession = Depends(get_db),
) -> AffectationAgentPosteOut:
    """Met à jour les dates d'une affectation périodique agent-poste."""
    row = (
        await db.execute(
            select(
                AffectationAgentPoste,
                User,
                Team,
                Departement,
                Service,
                Poste,
                EquipePoste.ordre,
            )
            .join(User, AffectationAgentPoste.user_id == User.id)
            .join(Team, AffectationAgentPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
            .outerjoin(
                EquipePoste,
                EquipePoste.id == AffectationAgentPoste.equipe_poste_id,
            )
            .where(AffectationAgentPoste.id == affectation_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="affectation_id"
        )
    aff, user, team, dept, service, poste, poste_ordre = row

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

    await _check_agent_poste_overlaps(
        db,
        user_id=aff.user_id,
        equipe_poste_id=aff.equipe_poste_id,
        date_debut=new_debut,
        date_fin=new_fin,
        exclude_id=affectation_id,
        allow_multi_poste=user.is_vacant_placeholder,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    dept_id_val = dept.id
    dept_nom = dept.nom
    equipe_nom = team.nom
    poste_nom = poste.nom

    aff.date_debut = new_debut
    aff.date_fin = new_fin
    aff.allow_multi_poste = user.is_vacant_placeholder

    today = date.today()
    if (
        not user.is_vacant_placeholder
        and new_debut <= today
        and (new_fin is None or new_fin >= today)
    ):
        user.equipe_id = team.id
        user.departement_id = dept_id_val
        user.service_id = service_id_val

    await _commit_or_409(db)
    await db.refresh(aff)
    return _build_agent_poste_out(
        aff,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        service_id=service_id_val,
        service_nom=service_nom,
        departement_id=dept_id_val,
        departement_nom=dept_nom,
        equipe_nom=equipe_nom,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        today=today,
    )


@router.delete(
    "/agent-poste/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_agent_poste_affectation(
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation périodique agent-poste."""
    aff = (
        await db.execute(
            select(AffectationAgentPoste).where(
                AffectationAgentPoste.id == affectation_id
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
    "/plan-poste",
    response_model=AffectationPlanPosteOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_plan_poste_affectation(
    payload: AffectationPlanPosteCreate,
    db: AsyncSession = Depends(get_db),
) -> AffectationPlanPosteOut:
    """Crée une affectation périodique plan-poste sans chevauchement."""
    team, dept, service, ep, poste = await _get_slot_context(
        db, payload.equipe_id, payload.poste_id, payload.equipe_poste_id
    )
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

    if plan.service_id != dept.service_id:
        raise AppError(
            422,
            "Ce plan de roulement n'appartient pas au service de l'équipe",
            "PLAN_ROULEMENT_SERVICE_MISMATCH",
            field="plan_roulement_id",
        )

    await _check_plan_poste_overlap(
        db,
        equipe_poste_id=ep.id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )

    plan_nom = plan.nom
    plan_duree = plan.duree_semaines
    service_id_val = service.id
    service_nom = service.nom
    dept_id_val = dept.id
    dept_nom = dept.nom
    equipe_nom = team.nom
    poste_nom = poste.nom
    poste_ordre = ep.ordre

    aff = AffectationPlanPoste(
        plan_roulement_id=plan.id,
        equipe_poste_id=ep.id,
        poste_id=ep.poste_id,
        equipe_id=payload.equipe_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
    )
    db.add(aff)

    await _commit_or_409(db)
    await db.refresh(aff)
    return _build_plan_poste_out(
        aff,
        plan_roulement_nom=plan_nom,
        plan_duree_semaines=plan_duree,
        service_id=service_id_val,
        service_nom=service_nom,
        departement_id=dept_id_val,
        departement_nom=dept_nom,
        equipe_nom=equipe_nom,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        today=date.today(),
    )


@router.put(
    "/plan-poste/{affectation_id}",
    response_model=AffectationPlanPosteOut,
)
async def update_plan_poste_affectation(
    affectation_id: int,
    payload: AffectationPlanPosteUpdate,
    db: AsyncSession = Depends(get_db),
) -> AffectationPlanPosteOut:
    """Met à jour les dates d'une affectation périodique plan-poste."""
    row = (
        await db.execute(
            select(
                AffectationPlanPoste,
                PlanRoulement,
                Team,
                Departement,
                Service,
                Poste,
                EquipePoste.ordre,
            )
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .join(Team, AffectationPlanPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationPlanPoste.poste_id == Poste.id)
            .outerjoin(
                EquipePoste,
                EquipePoste.id == AffectationPlanPoste.equipe_poste_id,
            )
            .where(AffectationPlanPoste.id == affectation_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            404,
            "Affectation de plan introuvable",
            "NOT_FOUND",
            field="affectation_id",
        )
    aff, plan, team, dept, service, poste, poste_ordre = row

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

    await _check_plan_poste_overlap(
        db,
        equipe_poste_id=aff.equipe_poste_id,
        date_debut=new_debut,
        date_fin=new_fin,
        exclude_id=affectation_id,
    )

    plan_nom = plan.nom
    plan_duree = plan.duree_semaines
    service_id_val = service.id
    service_nom = service.nom
    dept_id_val = dept.id
    dept_nom = dept.nom
    equipe_nom = team.nom
    poste_nom = poste.nom

    aff.date_debut = new_debut
    aff.date_fin = new_fin

    await _commit_or_409(db)
    await db.refresh(aff)
    return _build_plan_poste_out(
        aff,
        plan_roulement_nom=plan_nom,
        plan_duree_semaines=plan_duree,
        service_id=service_id_val,
        service_nom=service_nom,
        departement_id=dept_id_val,
        departement_nom=dept_nom,
        equipe_nom=equipe_nom,
        poste_nom=poste_nom,
        poste_ordre=poste_ordre,
        today=date.today(),
    )


@router.delete(
    "/plan-poste/{affectation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_plan_poste_affectation(
    affectation_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une affectation périodique plan-poste."""
    aff = (
        await db.execute(
            select(AffectationPlanPoste).where(
                AffectationPlanPoste.id == affectation_id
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
