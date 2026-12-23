"""Endpoints API de gestion et de génération Base Vie (/api/v1/base-vie)."""
import calendar
import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.models.chambre import Chambre
from app.models.mise_a_blanc import MiseABlanc, MiseABlancStatut
from app.models.service import Service
from app.models.team import Team
from app.models.user import User, UserRole
from app.schemas.base_vie import (
    BaseVieGenerateOut,
    BaseVieGenerateRequest,
    MiseABlancCreate,
    MiseABlancOut,
    MiseABlancUpdate,
)
from app.services.base_vie_generator import generate_mises_a_blanc

router = APIRouter(tags=["base-vie"])

_MAX_QUERY_DAYS = 366


def _resolve_date_range(
    date_debut: datetime.date | None,
    date_fin: datetime.date | None,
) -> tuple[datetime.date, datetime.date]:
    if date_debut is None and date_fin is None:
        today = datetime.date.today()
        start = today.replace(day=1)
        end = datetime.date(
            today.year, today.month, calendar.monthrange(today.year, today.month)[1]
        )
    elif date_debut is not None and date_fin is None:
        start = date_debut
        end = datetime.date(
            date_debut.year,
            date_debut.month,
            calendar.monthrange(date_debut.year, date_debut.month)[1],
        )
    elif date_debut is None and date_fin is not None:
        start = date_fin.replace(day=1)
        end = date_fin
    else:
        assert date_debut is not None and date_fin is not None
        start = date_debut
        end = date_fin

    if end < start:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    if (end - start).days > _MAX_QUERY_DAYS:
        raise AppError(
            422,
            f"La période demandée ne peut pas dépasser {_MAX_QUERY_DAYS} jours",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    return start, end


async def _get_manager_team_ids(db: AsyncSession, manager: User) -> set[int]:
    conds = [Team.manager_id == manager.id]
    if manager.equipe_id is not None:
        conds.append(Team.id == manager.equipe_id)
    rows = (
        await db.execute(select(Team.id).where(or_(*conds)))
    ).scalars().all()
    return set(rows)


def _mab_to_out(
    mab: MiseABlanc,
    *,
    chambre_nom: str,
    service_nom: str,
    user: User | None,
) -> MiseABlancOut:
    return MiseABlancOut(
        id=mab.id,
        chambre_id=mab.chambre_id,
        chambre_nom=chambre_nom,
        service_id=mab.service_id,
        service_nom=service_nom,
        user_id=mab.user_id,
        user_matricule=user.matricule if user is not None else None,
        user_nom=user.nom if user is not None else None,
        user_prenom=user.prenom if user is not None else None,
        date=mab.date,
        statut=mab.statut,
        is_manual=mab.is_manual,
        commentaire=mab.commentaire,
        created_at=mab.created_at,
        updated_at=mab.updated_at,
    )


async def _load_mab_out(db: AsyncSession, mab_id: int) -> MiseABlancOut:
    row = (
        await db.execute(
            select(MiseABlanc, Chambre.nom, Service.nom, User)
            .join(Chambre, MiseABlanc.chambre_id == Chambre.id)
            .join(Service, MiseABlanc.service_id == Service.id)
            .outerjoin(User, MiseABlanc.user_id == User.id)
            .where(MiseABlanc.id == mab_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            404,
            "Mise à blanc introuvable",
            "NOT_FOUND",
            field="mise_a_blanc_id",
        )
    mab, chambre_nom, service_nom, user = row
    return _mab_to_out(
        mab,
        chambre_nom=chambre_nom,
        service_nom=service_nom,
        user=user,
    )


async def _enforce_write_role(current_user: User) -> None:
    if current_user.role == UserRole.agent:
        raise AppError(
            403,
            "Vous n'avez pas les droits de modification sur la base vie",
            "BASE_VIE_WRITE_DENIED",
        )


async def _validate_user_for_mab(
    db: AsyncSession,
    *,
    user_id: int,
    current_user: User,
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")
    if user.is_vacant_placeholder:
        raise AppError(
            422,
            "L'agent système Poste Vacant ne peut pas être associé à une mise à blanc",
            "VACANT_AGENT_NOT_ALLOWED",
            field="user_id",
        )
    if current_user.role == UserRole.cadre:
        if user.service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="user_id",
            )
    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if user.equipe_id not in allowed_team_ids:
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
                field="user_id",
            )
    return user


@router.get("/mises-a-blanc", response_model=list[MiseABlancOut])
async def list_mises_a_blanc(
    service_id: int | None = Query(None),
    chambre_id: int | None = Query(None),
    user_id: int | None = Query(None),
    statut: MiseABlancStatut | None = Query(None),
    date_debut: datetime.date | None = Query(None),
    date_fin: datetime.date | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MiseABlancOut]:
    """Liste les mises à blanc filtrées selon les droits RBAC (défaut : mois courant)."""
    resolved_start, resolved_end = _resolve_date_range(date_debut, date_fin)

    filters: list[Any] = [
        MiseABlanc.date >= resolved_start,
        MiseABlanc.date <= resolved_end,
    ]

    if current_user.role == UserRole.agent:
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if user_id is not None and user_id != current_user.id:
            raise AppError(
                403,
                "Accès limité à vos propres mises à blanc",
                "ACCESS_DENIED",
                field="user_id",
            )
        filters.append(MiseABlanc.user_id == current_user.id)

    elif current_user.role == UserRole.cadre:
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if current_user.service_id is None:
            return []
        if chambre_id is not None:
            target_chambre = await db.get(Chambre, chambre_id)
            if (
                target_chambre is not None
                and target_chambre.service_id != current_user.service_id
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="chambre_id",
                )
        if user_id is not None:
            target_user = await db.get(User, user_id)
            if (
                target_user is not None
                and target_user.service_id != current_user.service_id
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="user_id",
                )
        filters.append(MiseABlanc.service_id == current_user.service_id)

    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if chambre_id is not None and current_user.service_id is not None:
            target_chambre = await db.get(Chambre, chambre_id)
            if (
                target_chambre is not None
                and target_chambre.service_id != current_user.service_id
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="chambre_id",
                )
        if user_id is not None:
            target_user = await db.get(User, user_id)
            if not allowed_team_ids or (
                target_user is not None
                and target_user.equipe_id not in allowed_team_ids
            ):
                raise AppError(
                    403,
                    "Accès limité à vos équipes",
                    "ACCESS_DENIED",
                    field="user_id",
                )
        if not allowed_team_ids:
            return []
        filters.append(User.equipe_id.in_(allowed_team_ids))
        if current_user.service_id is not None:
            filters.append(MiseABlanc.service_id == current_user.service_id)

    if service_id is not None:
        filters.append(MiseABlanc.service_id == service_id)
    if chambre_id is not None:
        filters.append(MiseABlanc.chambre_id == chambre_id)
    if user_id is not None:
        filters.append(MiseABlanc.user_id == user_id)
    if statut is not None:
        filters.append(MiseABlanc.statut == statut)

    stmt = (
        select(MiseABlanc, Chambre.nom, Service.nom, User)
        .join(Chambre, MiseABlanc.chambre_id == Chambre.id)
        .join(Service, MiseABlanc.service_id == Service.id)
        .outerjoin(User, MiseABlanc.user_id == User.id)
        .where(*filters)
        .order_by(
            MiseABlanc.date.asc(),
            Chambre.nom.asc(),
            MiseABlanc.id.asc(),
        )
    )
    rows = (await db.execute(stmt)).all()
    return [
        _mab_to_out(
            mab,
            chambre_nom=chambre_nom,
            service_nom=service_nom,
            user=user,
        )
        for mab, chambre_nom, service_nom, user in rows
    ]


@router.post("/generate", response_model=BaseVieGenerateOut)
async def generate_service_mises_a_blanc(
    payload: BaseVieGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BaseVieGenerateOut:
    """Génère (ou simule avec dry_run=True) les mises à blanc sur la période demandée."""
    await _enforce_write_role(current_user)

    effective_equipe_ids = payload.equipe_ids

    if current_user.role == UserRole.cadre:
        if current_user.service_id != payload.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
    elif current_user.role == UserRole.manager:
        if current_user.service_id != payload.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if not allowed_team_ids:
            raise AppError(
                403,
                "Aucune équipe rattachée à votre périmètre de gestion",
                "TEAM_ACCESS_DENIED",
            )
        if effective_equipe_ids is not None:
            for eq_id in effective_equipe_ids:
                if eq_id not in allowed_team_ids:
                    raise AppError(
                        403,
                        "Accès limité à vos équipes",
                        "TEAM_ACCESS_DENIED",
                        field="equipe_ids",
                    )
        else:
            effective_equipe_ids = sorted(allowed_team_ids)

    result = await generate_mises_a_blanc(
        db,
        current_user,
        service_id=payload.service_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        equipe_ids=effective_equipe_ids,
        conserver_modifications=payload.conserver_modifications,
        dry_run=payload.dry_run,
    )
    return BaseVieGenerateOut(**result)


@router.post(
    "/mises-a-blanc",
    response_model=MiseABlancOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_manual_mise_a_blanc(
    payload: MiseABlancCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MiseABlancOut:
    """Crée manuellement une mise à blanc de chambre (marquée is_manual=True)."""
    await _enforce_write_role(current_user)

    if current_user.role in (UserRole.cadre, UserRole.manager):
        if current_user.service_id != payload.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )

    service = await db.get(Service, payload.service_id)
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")

    chambre = await db.get(Chambre, payload.chambre_id)
    if chambre is None:
        raise AppError(404, "Chambre introuvable", "NOT_FOUND", field="chambre_id")
    if chambre.service_id != payload.service_id:
        raise AppError(
            422,
            "La chambre n'appartient pas au service sélectionné",
            "CHAMBRE_SERVICE_MISMATCH",
            field="chambre_id",
        )

    if payload.user_id is not None:
        await _validate_user_for_mab(
            db, user_id=payload.user_id, current_user=current_user
        )

    mab = MiseABlanc(
        chambre_id=payload.chambre_id,
        service_id=payload.service_id,
        user_id=payload.user_id,
        date=payload.date,
        statut=payload.statut,
        is_manual=True,
        commentaire=payload.commentaire,
    )
    db.add(mab)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Une mise à blanc existe déjà pour cette chambre à cette date",
            "CONFLICT_DUPLICATE",
            field="date",
        ) from exc
    await db.refresh(mab)
    return await _load_mab_out(db, mab.id)


@router.put("/mises-a-blanc/{mise_a_blanc_id}", response_model=MiseABlancOut)
async def update_manual_mise_a_blanc(
    mise_a_blanc_id: int,
    payload: MiseABlancUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MiseABlancOut:
    """Met à jour manuellement une mise à blanc existante (marquée is_manual=True)."""
    await _enforce_write_role(current_user)

    mab = await db.get(MiseABlanc, mise_a_blanc_id)
    if mab is None:
        raise AppError(
            404,
            "Mise à blanc introuvable",
            "NOT_FOUND",
            field="mise_a_blanc_id",
        )
    target_user = (
        await db.get(User, mab.user_id) if mab.user_id is not None else None
    )

    if current_user.role == UserRole.cadre:
        if mab.service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
            )
    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if mab.service_id != current_user.service_id or not allowed_team_ids:
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )
        if (
            mab.user_id is not None
            and (target_user is None or target_user.equipe_id not in allowed_team_ids)
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )

    updates = payload.model_dump(exclude_unset=True)
    if "user_id" in updates and updates["user_id"] is not None:
        await _validate_user_for_mab(
            db, user_id=updates["user_id"], current_user=current_user
        )

    for field_name, value in updates.items():
        setattr(mab, field_name, value)
    mab.is_manual = True

    await db.commit()
    return await _load_mab_out(db, mab.id)


@router.delete(
    "/mises-a-blanc/{mise_a_blanc_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_mise_a_blanc(
    mise_a_blanc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime une mise à blanc."""
    await _enforce_write_role(current_user)

    mab = await db.get(MiseABlanc, mise_a_blanc_id)
    if mab is None:
        raise AppError(
            404,
            "Mise à blanc introuvable",
            "NOT_FOUND",
            field="mise_a_blanc_id",
        )
    target_user = (
        await db.get(User, mab.user_id) if mab.user_id is not None else None
    )

    if current_user.role == UserRole.cadre:
        if mab.service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
            )
    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if mab.service_id != current_user.service_id or not allowed_team_ids:
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )
        if (
            mab.user_id is not None
            and (target_user is None or target_user.equipe_id not in allowed_team_ids)
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )

    await db.delete(mab)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
