"""Endpoints CRUD d'administration pour les Agents (Users)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_chambre import AffectationAgentChambre
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment
from app.models.chambre import Chambre
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.mise_a_blanc import MiseABlanc
from app.models.poste import Poste
from app.models.service import Service
from app.models.team import Team, TeamManager
from app.models.transport import Transport
from app.models.user import TypeAgent, User, UserRole, UserStatut
from app.schemas.agent import (
    AgentAffectationOut,
    AgentCreate,
    AgentOut,
    AgentTransferOut,
    AgentTransferRequest,
    AgentUpdate,
)
from app.schemas.common import PaginatedResponse, build_paginated
from app.services.deletion_guard import build_link_group, raise_conflict_in_use

router = APIRouter(
    prefix="/agents",
    tags=["admin-agents"],
    dependencies=[Depends(require_admin)],
)


def _to_out(
    user: User,
    service_nom: str | None,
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
        acces_planning=user.acces_planning,
        date_depart=user.date_depart,
        service_id=user.service_id,
        service_nom=service_nom,
        departement_id=user.departement_id,
        departement_nom=departement_nom,
        equipe_id=user.equipe_id,
        equipe_nom=equipe_nom,
        is_local_account=user.is_local_account,
        is_active=user.is_active,
        is_vacant_placeholder=user.is_vacant_placeholder,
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
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
) -> None:
    if service_id is not None:
        exists = (
            await db.execute(select(Service.id).where(Service.id == service_id))
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")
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
        select(User, Service.nom, Departement.nom, Team.nom)
        .outerjoin(Service, User.service_id == Service.id)
        .outerjoin(Departement, User.departement_id == Departement.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .where(User.id == user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="agent_id")
    user, service_nom, departement_nom, equipe_nom = row
    return _to_out(user, service_nom, departement_nom, equipe_nom)


@router.get("", response_model=PaginatedResponse[AgentOut])
async def list_agents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None),
    include_departed: bool = Query(False),
    statut: UserStatut | None = Query(None),
    type_agent: TypeAgent | None = Query(None),
    role: UserRole | None = Query(None),
    service_id: int | None = Query(None),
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
    if service_id is not None:
        filters.append(User.service_id == service_id)
    if departement_id is not None:
        filters.append(User.departement_id == departement_id)
    if equipe_id is not None:
        filters.append(User.equipe_id == equipe_id)

    count_stmt = select(func.count(User.id))
    items_stmt = (
        select(User, Service.nom, Departement.nom, Team.nom)
        .outerjoin(Service, User.service_id == Service.id)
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
            _to_out(user, service_nom, departement_nom, equipe_nom)
            for user, service_nom, departement_nom, equipe_nom in rows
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
    await _validate_fks(
        db, payload.service_id, payload.departement_id, payload.equipe_id
    )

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

    if agent.is_vacant_placeholder:
        changes_matricule = (
            "matricule" in updates and updates["matricule"] != agent.matricule
        )
        sets_depart = "date_depart" in updates and updates["date_depart"] is not None
        deactivates = "is_active" in updates and updates["is_active"] is False
        if changes_matricule or sets_depart or deactivates:
            raise AppError(
                422,
                "Impossible de modifier ces champs sur l'agent système Poste Vacant",
                "SYSTEM_AGENT_IMMUTABLE",
            )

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
        updates.get("service_id") if "service_id" in updates else None,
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
    if agent.is_vacant_placeholder:
        raise AppError(
            409,
            "Impossible de supprimer l'agent système Poste Vacant",
            "CANNOT_DELETE_SYSTEM_AGENT",
        )
    if agent.id == current_user.id:
        raise AppError(
            409,
            "Impossible de supprimer votre propre compte",
            "CANNOT_DELETE_SELF",
        )

    is_manager_cond = or_(
        Team.manager_id == agent_id,
        Team.id.in_(
            select(TeamManager.team_id).where(TeamManager.user_id == agent_id)
        ),
    )
    mgr_count = int(
        (await db.execute(select(func.count(Team.id)).where(is_manager_cond))).scalar_one()
    )
    mgr_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Team.id, Team.nom)
                .where(is_manager_cond)
                .order_by(Team.nom, Team.id)
                .limit(10)
            )
        ).all()
    ]

    aff_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentPoste.id)).where(
                    AffectationAgentPoste.user_id == agent_id
                )
            )
        ).scalar_one()
    )
    aff_rows = [
        (row.id, f"{row.team_nom} / {row.poste_nom}")
        for row in (
            await db.execute(
                select(
                    AffectationAgentPoste.id,
                    Team.nom.label("team_nom"),
                    Poste.nom.label("poste_nom"),
                )
                .join(Team, AffectationAgentPoste.equipe_id == Team.id)
                .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
                .where(AffectationAgentPoste.user_id == agent_id)
                .order_by(AffectationAgentPoste.date_debut, AffectationAgentPoste.id)
                .limit(10)
            )
        ).all()
    ]

    assign_count = int(
        (
            await db.execute(
                select(func.count(Assignment.id)).where(Assignment.user_id == agent_id)
            )
        ).scalar_one()
    )
    assign_rows = [
        (row.id, f"{row.date.isoformat()} ({row.demi_journee.value})")
        for row in (
            await db.execute(
                select(Assignment.id, Assignment.date, Assignment.demi_journee)
                .where(Assignment.user_id == agent_id)
                .order_by(Assignment.date, Assignment.demi_journee, Assignment.id)
                .limit(10)
            )
        ).all()
    ]

    aff_arret_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentArret.id)).where(
                    AffectationAgentArret.user_id == agent_id
                )
            )
        ).scalar_one()
    )
    aff_arret_rows = [
        (row.id, f"{row.arret_nom} ({row.date_debut.isoformat()})")
        for row in (
            await db.execute(
                select(
                    AffectationAgentArret.id,
                    AffectationAgentArret.date_debut,
                    ArretNavette.nom.label("arret_nom"),
                )
                .join(
                    ArretNavette,
                    AffectationAgentArret.arret_navette_id == ArretNavette.id,
                )
                .where(AffectationAgentArret.user_id == agent_id)
                .order_by(AffectationAgentArret.date_debut, AffectationAgentArret.id)
                .limit(10)
            )
        ).all()
    ]

    transport_count = int(
        (
            await db.execute(
                select(func.count(Transport.id)).where(Transport.user_id == agent_id)
            )
        ).scalar_one()
    )
    transport_rows = [
        (row.id, f"{row.date.isoformat()} ({row.type.value}) — {row.arret_nom}")
        for row in (
            await db.execute(
                select(
                    Transport.id,
                    Transport.date,
                    Transport.type,
                    ArretNavette.nom.label("arret_nom"),
                )
                .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
                .where(Transport.user_id == agent_id)
                .order_by(Transport.date, Transport.type, Transport.id)
                .limit(10)
            )
        ).all()
    ]

    aff_chambre_count = int(
        (
            await db.execute(
                select(func.count(AffectationAgentChambre.id)).where(
                    AffectationAgentChambre.user_id == agent_id
                )
            )
        ).scalar_one()
    )
    aff_chambre_rows = [
        (row.id, f"{row.chambre_nom} ({row.date_debut.isoformat()})")
        for row in (
            await db.execute(
                select(
                    AffectationAgentChambre.id,
                    AffectationAgentChambre.date_debut,
                    Chambre.nom.label("chambre_nom"),
                )
                .join(
                    Chambre,
                    AffectationAgentChambre.chambre_id == Chambre.id,
                )
                .where(AffectationAgentChambre.user_id == agent_id)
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
                    MiseABlanc.user_id == agent_id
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
                .where(MiseABlanc.user_id == agent_id)
                .order_by(MiseABlanc.date, MiseABlanc.id)
                .limit(10)
            )
        ).all()
    ]

    raise_conflict_in_use(
        entity="agent",
        entity_id=agent_id,
        field="agent_id",
        can_close=True,
        links=[
            build_link_group(
                "managed_teams", "Équipes managées", mgr_rows, mgr_count
            ),
            build_link_group(
                "affectations_agent_poste",
                "Affectations sur postes",
                aff_rows,
                aff_count,
            ),
            build_link_group(
                "assignments",
                "Créneaux de planning",
                assign_rows,
                assign_count,
            ),
            build_link_group(
                "affectations_agent_arret",
                "Affectations arrêt navette",
                aff_arret_rows,
                aff_arret_count,
            ),
            build_link_group(
                "transports",
                "Transports",
                transport_rows,
                transport_count,
            ),
            build_link_group(
                "affectations_agent_chambre",
                "Affectations chambre",
                aff_chambre_rows,
                aff_chambre_count,
            ),
            build_link_group(
                "mises_a_blanc",
                "Mises à blanc",
                mab_rows,
                mab_count,
            ),
        ],
        detail="Impossible de supprimer cet agent car il est référencé par d'autres enregistrements",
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


@router.post("/{agent_id}/detach-links")
async def detach_agent_links(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict[str, dict[str, int]]:
    """Détache un agent des équipes dont il est manager et supprime ses affectations."""
    await _get_agent_or_404(db, agent_id)

    affected_team_ids = set(
        (
            await db.execute(
                select(Team.id).where(
                    or_(
                        Team.manager_id == agent_id,
                        Team.id.in_(
                            select(TeamManager.team_id).where(
                                TeamManager.user_id == agent_id
                            )
                        ),
                    )
                )
            )
        ).scalars().all()
    )
    managed_teams_count = len(affected_team_ids)

    await db.execute(delete(TeamManager).where(TeamManager.user_id == agent_id))
    await db.flush()

    primary_teams = (
        await db.execute(select(Team).where(Team.manager_id == agent_id))
    ).scalars().all()
    if primary_teams:
        primary_team_ids = [t.id for t in primary_teams]
        remaining_rows = (
            await db.execute(
                select(TeamManager.team_id, TeamManager.user_id)
                .where(TeamManager.team_id.in_(primary_team_ids))
                .order_by(TeamManager.team_id.asc(), TeamManager.id.asc())
            )
        ).all()
        next_mgr_by_team: dict[int, int] = {}
        for tid, uid in remaining_rows:
            next_mgr_by_team.setdefault(tid, uid)
        for t in primary_teams:
            t.manager_id = next_mgr_by_team.get(t.id)
    aff_res = await db.execute(
        delete(AffectationAgentPoste).where(
            AffectationAgentPoste.user_id == agent_id
        )
    )
    assign_res = await db.execute(
        delete(Assignment).where(Assignment.user_id == agent_id)
    )
    aff_arret_res = await db.execute(
        delete(AffectationAgentArret).where(
            AffectationAgentArret.user_id == agent_id
        )
    )
    transport_res = await db.execute(
        delete(Transport).where(Transport.user_id == agent_id)
    )
    aff_chambre_res = await db.execute(
        delete(AffectationAgentChambre).where(
            AffectationAgentChambre.user_id == agent_id
        )
    )
    mab_res = await db.execute(
        update(MiseABlanc).where(MiseABlanc.user_id == agent_id).values(user_id=None)
    )
    await db.commit()

    detached: dict[str, int] = {
        "managed_teams": managed_teams_count,
        "affectations_agent_poste": int(aff_res.rowcount or 0),
        "assignments": int(assign_res.rowcount or 0),
    }
    aff_arret_detached = int(aff_arret_res.rowcount or 0)
    transport_detached = int(transport_res.rowcount or 0)
    aff_chambre_detached = int(aff_chambre_res.rowcount or 0)
    mab_detached = int(mab_res.rowcount or 0)
    if aff_arret_detached > 0:
        detached["affectations_agent_arret"] = aff_arret_detached
    if transport_detached > 0:
        detached["transports"] = transport_detached
    if aff_chambre_detached > 0:
        detached["affectations_agent_chambre"] = aff_chambre_detached
    if mab_detached > 0:
        detached["mises_a_blanc"] = mab_detached

    return {"detached": detached}


@router.get("/{agent_id}/affectations", response_model=list[AgentAffectationOut])
async def list_agent_affectations(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
) -> list[AgentAffectationOut]:
    """Liste l'historique des affectations poste d'un agent (plus récentes en premier)."""
    await _get_agent_or_404(db, agent_id)
    rows = (
        await db.execute(
            select(
                AffectationAgentPoste,
                Team.nom,
                Departement.id,
                Departement.nom,
                Service.id,
                Service.nom,
                Poste.nom,
            )
            .join(Team, AffectationAgentPoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .join(Service, Departement.service_id == Service.id)
            .join(Poste, AffectationAgentPoste.poste_id == Poste.id)
            .where(AffectationAgentPoste.user_id == agent_id)
            .order_by(
                AffectationAgentPoste.date_debut.desc(),
                AffectationAgentPoste.id.desc(),
            )
        )
    ).all()

    today = date.today()
    return [
        AgentAffectationOut(
            id=aff.id,
            equipe_id=aff.equipe_id,
            equipe_nom=equipe_nom,
            departement_id=dept_id,
            departement_nom=dept_nom,
            service_id=service_id,
            service_nom=service_nom,
            poste_id=aff.poste_id,
            equipe_poste_id=aff.equipe_poste_id,
            poste_nom=poste_nom,
            date_debut=aff.date_debut,
            date_fin=aff.date_fin,
            active=aff.date_debut <= today
            and (aff.date_fin is None or aff.date_fin >= today),
        )
        for aff, equipe_nom, dept_id, dept_nom, service_id, service_nom, poste_nom in rows
    ]


@router.post("/{agent_id}/transfer", response_model=AgentTransferOut)
async def transfer_agent(
    agent_id: int,
    payload: AgentTransferRequest,
    db: AsyncSession = Depends(get_db),
) -> AgentTransferOut:
    """Mute un agent vers un nouveau service/département/équipe/poste à une date d'effet."""
    agent = await _get_agent_or_404(db, agent_id)
    if agent.is_vacant_placeholder:
        raise AppError(
            422,
            "Impossible de muter l'agent système Poste Vacant",
            "SYSTEM_AGENT_IMMUTABLE",
        )
    agent_pk = agent.id

    service_exists = (
        await db.execute(select(Service.id).where(Service.id == payload.service_id))
    ).scalar_one_or_none()
    if service_exists is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")

    target_departement_id: int | None
    target_equipe_id: int | None
    if payload.equipe_id is not None:
        team_row = (
            await db.execute(
                select(Team, Departement)
                .join(Departement, Team.departement_id == Departement.id)
                .where(Team.id == payload.equipe_id)
            )
        ).one_or_none()
        if team_row is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
        team, dept = team_row
        if dept.service_id != payload.service_id:
            raise AppError(
                422,
                "Cette équipe n'appartient pas au service cible",
                "VALIDATION_ERROR",
                field="equipe_id",
            )
        if (
            payload.departement_id is not None
            and payload.departement_id != team.departement_id
        ):
            raise AppError(
                422,
                "Cette équipe n'appartient pas au département sélectionné",
                "VALIDATION_ERROR",
                field="departement_id",
            )
        target_departement_id = team.departement_id
        target_equipe_id = team.id
    elif payload.departement_id is not None:
        dept = (
            await db.execute(
                select(Departement).where(Departement.id == payload.departement_id)
            )
        ).scalar_one_or_none()
        if dept is None:
            raise AppError(
                404,
                "Département introuvable",
                "NOT_FOUND",
                field="departement_id",
            )
        if dept.service_id != payload.service_id:
            raise AppError(
                422,
                "Ce département n'appartient pas au service cible",
                "VALIDATION_ERROR",
                field="departement_id",
            )
        target_departement_id = dept.id
        target_equipe_id = None
    else:
        target_departement_id = None
        target_equipe_id = None

    target_ep: EquipePoste | None = None
    if payload.equipe_poste_id is not None:
        target_ep = (
            await db.execute(
                select(EquipePoste).where(
                    EquipePoste.id == payload.equipe_poste_id,
                    EquipePoste.equipe_id == target_equipe_id,
                )
            )
        ).scalar_one_or_none()
        if target_ep is None:
            raise AppError(
                404,
                "Cette instance de poste n'est pas rattachée à l'équipe cible",
                "NOT_FOUND",
                field="equipe_poste_id",
            )
        if payload.poste_id is not None and target_ep.poste_id != payload.poste_id:
            raise AppError(
                422,
                "Le poste indiqué ne correspond pas à cette instance d'équipe-poste",
                "VALIDATION_ERROR",
                field="poste_id",
            )
    elif payload.poste_id is not None:
        ep_rows = (
            await db.execute(
                select(EquipePoste).where(
                    EquipePoste.equipe_id == target_equipe_id,
                    EquipePoste.poste_id == payload.poste_id,
                )
            )
        ).scalars().all()
        if not ep_rows:
            raise AppError(
                404,
                "Ce poste n'est pas rattaché à l'équipe cible",
                "NOT_FOUND",
                field="poste_id",
            )
        if len(ep_rows) > 1:
            raise AppError(
                409,
                "Ce poste est rattaché plusieurs fois à l'équipe cible ; veuillez préciser equipe_poste_id",
                "AMBIGUOUS_POSTE",
                field="poste_id",
            )
        target_ep = ep_rows[0]

    overlapping_affs = (
        (
            await db.execute(
                select(AffectationAgentPoste)
                .where(
                    AffectationAgentPoste.user_id == agent_pk,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= payload.date_effet,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.asc(),
                    AffectationAgentPoste.id.asc(),
                )
            )
        )
        .scalars()
        .all()
    )

    for aff in overlapping_affs:
        if aff.date_debut >= payload.date_effet:
            raise AppError(
                409,
                (
                    f"Cet agent possède déjà une affectation débutant le {aff.date_debut.isoformat()} "
                    f"(date d'effet demandée : {payload.date_effet.isoformat()}). "
                    "Choisissez une date d'effet postérieure ou supprimez d'abord cette affectation."
                ),
                "CONFLICT_OVERLAP",
                field="date_effet",
            )

    closed_affectations = 0
    close_date = payload.date_effet - timedelta(days=1)
    for aff in overlapping_affs:
        aff.date_fin = close_date
        closed_affectations += 1

    await db.flush()

    created_affectation_id: int | None = None
    if target_ep is not None:
        assert target_equipe_id is not None
        occ_user = (
            await db.execute(
                select(User)
                .join(
                    AffectationAgentPoste,
                    AffectationAgentPoste.user_id == User.id,
                )
                .where(
                    AffectationAgentPoste.equipe_poste_id == target_ep.id,
                    AffectationAgentPoste.date_debut <= date.max,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= payload.date_effet,
                    ),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if occ_user is not None:
            occ_prenom = occ_user.prenom
            occ_nom = occ_user.nom
            await db.rollback()
            raise AppError(
                409,
                f"Ce poste est déjà occupé par {occ_prenom} {occ_nom} dans cette équipe sur cette période",
                "CONFLICT_OVERLAP",
                field="poste_id",
            )

        new_aff = AffectationAgentPoste(
            user_id=agent_pk,
            equipe_id=target_equipe_id,
            equipe_poste_id=target_ep.id,
            poste_id=target_ep.poste_id,
            date_debut=payload.date_effet,
            date_fin=None,
        )
        db.add(new_aff)
        await db.flush()
        created_affectation_id = new_aff.id

    today = date.today()
    effective_immediately = (target_ep is None) or (payload.date_effet <= today)
    if effective_immediately:
        agent.service_id = payload.service_id
        agent.departement_id = target_departement_id
        agent.equipe_id = target_equipe_id

    await db.commit()
    return AgentTransferOut(
        agent=await _load_agent_out(db, agent_pk),
        closed_affectations=closed_affectations,
        created_affectation_id=created_affectation_id,
        effective_immediately=effective_immediately,
    )
