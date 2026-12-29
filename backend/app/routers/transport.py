"""Endpoints API de gestion et de génération du Transport (/api/v1/transport)."""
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
from app.models.arret_navette import ArretNavette
from app.models.assignment import DemiJournee
from app.models.departement import Departement
from app.models.service import Service
from app.models.team import Team
from app.models.trajet import Trajet
from app.models.transport import Transport, TransportStatut, TypeTransport
from app.models.user import User, UserRole
from app.schemas.transport import (
    DailyTransportDayOut,
    TransportCreate,
    TransportGenerateOut,
    TransportGenerateRequest,
    TransportOut,
    TransportUpdate,
)
from app.services.transport_generator import generate_transports
from app.services.transport_lists import build_daily_transport_lists

router = APIRouter(tags=["transport"])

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


def _transport_to_out(
    tr: Transport,
    *,
    user: User,
    equipe_nom: str | None,
    service_nom: str,
    arret_nom: str,
    trajet_nom: str | None,
) -> TransportOut:
    return TransportOut(
        id=tr.id,
        user_id=tr.user_id,
        user_matricule=user.matricule,
        user_nom=user.nom,
        user_prenom=user.prenom,
        equipe_id=user.equipe_id,
        equipe_nom=equipe_nom,
        service_id=tr.service_id,
        service_nom=service_nom,
        date=tr.date,
        type=tr.type,
        arret_navette_id=tr.arret_navette_id,
        arret_navette_nom=arret_nom,
        trajet_id=tr.trajet_id,
        trajet_nom=trajet_nom,
        statut=tr.statut,
        heure_estimee=tr.heure_estimee,
        heure_sur_site=tr.heure_sur_site,
        display_date=tr.display_date,
        display_demi_journee=tr.display_demi_journee,
        is_manual=tr.is_manual,
        commentaire=tr.commentaire,
        created_at=tr.created_at,
        updated_at=tr.updated_at,
    )


async def _load_transport_out(db: AsyncSession, transport_id: int) -> TransportOut:
    row = (
        await db.execute(
            select(
                Transport,
                User,
                Team.nom,
                Service.nom,
                ArretNavette.nom,
                Trajet.nom,
            )
            .join(User, Transport.user_id == User.id)
            .join(Service, Transport.service_id == Service.id)
            .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
            .outerjoin(Team, User.equipe_id == Team.id)
            .outerjoin(Trajet, Transport.trajet_id == Trajet.id)
            .where(Transport.id == transport_id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(404, "Transport introuvable", "NOT_FOUND", field="transport_id")
    tr, user, eq_nom, svc_nom, arret_nom, trajet_nom = row
    return _transport_to_out(
        tr,
        user=user,
        equipe_nom=eq_nom,
        service_nom=svc_nom,
        arret_nom=arret_nom,
        trajet_nom=trajet_nom,
    )


async def _enforce_write_role(current_user: User) -> None:
    if current_user.role == UserRole.agent:
        raise AppError(
            403,
            "Vous n'avez pas les droits de modification sur le transport",
            "TRANSPORT_WRITE_DENIED",
        )


async def _validate_arret_and_trajet(
    db: AsyncSession,
    *,
    service_id: int,
    arret_navette_id: int | None = None,
    trajet_id: int | None = None,
) -> None:
    if arret_navette_id is not None:
        arret = await db.get(ArretNavette, arret_navette_id)
        if arret is None:
            raise AppError(
                404,
                "Arrêt navette introuvable",
                "NOT_FOUND",
                field="arret_navette_id",
            )
        if arret.service_id != service_id:
            raise AppError(
                422,
                "L'arrêt navette n'appartient pas au service sélectionné",
                "ARRET_SERVICE_MISMATCH",
                field="arret_navette_id",
            )

    if trajet_id is not None:
        trajet = await db.get(Trajet, trajet_id)
        if trajet is None:
            raise AppError(
                404,
                "Trajet introuvable",
                "NOT_FOUND",
                field="trajet_id",
            )
        if trajet.service_id != service_id:
            raise AppError(
                422,
                "Le trajet n'appartient pas au service sélectionné",
                "TRAJET_SERVICE_MISMATCH",
                field="trajet_id",
            )


@router.get("", response_model=list[TransportOut])
async def list_transports(
    service_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    user_id: int | None = Query(None),
    arret_navette_id: int | None = Query(None),
    type_transport: TypeTransport | None = Query(None, alias="type"),
    statut: TransportStatut | None = Query(None),
    date_debut: datetime.date | None = Query(None),
    date_fin: datetime.date | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TransportOut]:
    """Liste les transports filtrés selon les droits RBAC (défaut : mois courant)."""
    resolved_start, resolved_end = _resolve_date_range(date_debut, date_fin)

    filters: list[Any] = [
        Transport.date >= resolved_start,
        Transport.date <= resolved_end,
    ]

    if current_user.role == UserRole.agent:
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if equipe_id is not None and equipe_id != current_user.equipe_id:
            raise AppError(
                403,
                "Accès limité à votre équipe de rattachement",
                "TEAM_ACCESS_DENIED",
                field="equipe_id",
            )
        if user_id is not None and user_id != current_user.id:
            raise AppError(
                403,
                "Accès limité à vos propres transports",
                "ACCESS_DENIED",
                field="user_id",
            )
        filters.append(Transport.user_id == current_user.id)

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
        if equipe_id is not None:
            team_dept = (
                await db.execute(
                    select(Departement.service_id)
                    .join(Team, Team.departement_id == Departement.id)
                    .where(Team.id == equipe_id)
                )
            ).scalar_one_or_none()
            if team_dept is not None and team_dept != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="equipe_id",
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
        filters.append(Transport.service_id == current_user.service_id)

    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if equipe_id is not None and equipe_id not in allowed_team_ids:
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
                field="equipe_id",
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
            filters.append(Transport.service_id == current_user.service_id)

    if service_id is not None:
        filters.append(Transport.service_id == service_id)
    if equipe_id is not None:
        filters.append(User.equipe_id == equipe_id)
    if user_id is not None:
        filters.append(Transport.user_id == user_id)
    if arret_navette_id is not None:
        filters.append(Transport.arret_navette_id == arret_navette_id)
    if type_transport is not None:
        filters.append(Transport.type == type_transport)
    if statut is not None:
        filters.append(Transport.statut == statut)

    stmt = (
        select(
            Transport,
            User,
            Team.nom,
            Service.nom,
            ArretNavette.nom,
            Trajet.nom,
        )
        .join(User, Transport.user_id == User.id)
        .join(Service, Transport.service_id == Service.id)
        .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .outerjoin(Trajet, Transport.trajet_id == Trajet.id)
        .where(*filters)
        .order_by(
            Transport.date.asc(),
            Transport.type.asc(),
            User.nom.asc(),
            User.prenom.asc(),
            Transport.id.asc(),
        )
    )
    rows = (await db.execute(stmt)).all()
    return [
        _transport_to_out(
            tr,
            user=user,
            equipe_nom=eq_nom,
            service_nom=svc_nom,
            arret_nom=arret_nom,
            trajet_nom=trajet_nom,
        )
        for tr, user, eq_nom, svc_nom, arret_nom, trajet_nom in rows
    ]


@router.get("/daily-lists", response_model=list[DailyTransportDayOut])
async def get_daily_transport_lists(
    service_id: int | None = Query(None),
    departement_id: int | None = Query(None),
    equipe_id: int | None = Query(None),
    poste_id: int | None = Query(None),
    user_id: int | None = Query(None),
    date_debut: datetime.date | None = Query(None),
    date_fin: datetime.date | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DailyTransportDayOut]:
    """Listes journalières de transport regroupées par jour -> horaire -> trajet -> arrêt."""
    resolved_start, resolved_end = _resolve_date_range(date_debut, date_fin)
    days = await build_daily_transport_lists(
        db,
        current_user,
        start_date=resolved_start,
        end_date=resolved_end,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        poste_id=poste_id,
        user_id=user_id,
    )
    return [DailyTransportDayOut(**d) for d in days]


@router.post("/generate", response_model=TransportGenerateOut)
async def generate_service_transports(
    payload: TransportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportGenerateOut:
    """Génère (ou simule avec dry_run=True) les trajets navette sur la période demandée."""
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

    result = await generate_transports(
        db,
        current_user,
        service_id=payload.service_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        equipe_ids=effective_equipe_ids,
        conserver_modifications=payload.conserver_modifications,
        dry_run=payload.dry_run,
    )
    return TransportGenerateOut(**result)


@router.post("", response_model=TransportOut, status_code=status.HTTP_201_CREATED)
async def create_manual_transport(
    payload: TransportCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportOut:
    """Crée manuellement un trajet transport (marqué is_manual=True)."""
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

    user = await db.get(User, payload.user_id)
    if user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")
    if user.is_vacant_placeholder:
        raise AppError(
            422,
            "L'agent système Poste Vacant ne peut pas avoir de transport",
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

    await _validate_arret_and_trajet(
        db,
        service_id=payload.service_id,
        arret_navette_id=payload.arret_navette_id,
        trajet_id=payload.trajet_id,
    )

    display_date = payload.display_date or payload.date
    display_demi_journee = payload.display_demi_journee
    if display_demi_journee is None:
        ref_time = payload.heure_sur_site or payload.heure_estimee
        if ref_time is not None and (
            ref_time < datetime.time(7, 0) or ref_time >= datetime.time(19, 0)
        ):
            display_demi_journee = DemiJournee.nuit
        else:
            display_demi_journee = DemiJournee.jour

    transport = Transport(
        user_id=payload.user_id,
        service_id=payload.service_id,
        date=payload.date,
        type=payload.type,
        arret_navette_id=payload.arret_navette_id,
        trajet_id=payload.trajet_id,
        statut=payload.statut,
        heure_estimee=payload.heure_estimee,
        heure_sur_site=payload.heure_sur_site,
        display_date=display_date,
        display_demi_journee=display_demi_journee,
        is_manual=True,
        commentaire=payload.commentaire,
    )
    db.add(transport)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            409,
            "Un transport de ce type existe déjà pour cet agent à cette date",
            "CONFLICT_DUPLICATE",
            field="type",
        ) from exc
    await db.refresh(transport)
    return await _load_transport_out(db, transport.id)


@router.put("/{transport_id}", response_model=TransportOut)
async def update_manual_transport(
    transport_id: int,
    payload: TransportUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportOut:
    """Met à jour manuellement un trajet transport (marqué is_manual=True)."""
    await _enforce_write_role(current_user)

    transport = await db.get(Transport, transport_id)
    if transport is None:
        raise AppError(
            404, "Transport introuvable", "NOT_FOUND", field="transport_id"
        )
    target_user = await db.get(User, transport.user_id)

    if current_user.role == UserRole.cadre:
        if transport.service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
            )
    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if (
            transport.service_id != current_user.service_id
            or target_user is None
            or target_user.equipe_id not in allowed_team_ids
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )

    updates = payload.model_dump(exclude_unset=True)
    await _validate_arret_and_trajet(
        db,
        service_id=transport.service_id,
        arret_navette_id=updates.get("arret_navette_id"),
        trajet_id=updates.get("trajet_id"),
    )

    for field_name, value in updates.items():
        setattr(transport, field_name, value)
    transport.is_manual = True

    await db.commit()
    return await _load_transport_out(db, transport.id)


@router.delete("/{transport_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transport(
    transport_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un trajet transport."""
    await _enforce_write_role(current_user)

    transport = await db.get(Transport, transport_id)
    if transport is None:
        raise AppError(
            404, "Transport introuvable", "NOT_FOUND", field="transport_id"
        )
    target_user = await db.get(User, transport.user_id)

    if current_user.role == UserRole.cadre:
        if transport.service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
            )
    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if (
            transport.service_id != current_user.service_id
            or target_user is None
            or target_user.equipe_id not in allowed_team_ids
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "TEAM_ACCESS_DENIED",
            )

    await db.delete(transport)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
