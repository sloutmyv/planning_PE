"""Endpoints CRUD d'administration pour les référentiels Transport (Bloc 6.1)."""
from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.arret_navette import ArretNavette
from app.models.service import Service
from app.models.trajet import (
    DirectionTrajet,
    Trajet,
    TrajetArret,
    TrajetHoraire,
    TrajetParent,
)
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
    TrajetArretInput,
    TrajetArretPassageOut,
    TrajetCreate,
    TrajetEnfantSummaryOut,
    TrajetHoraireInput,
    TrajetHoraireOut,
    TrajetOut,
    TrajetParentSummaryOut,
    TrajetUpdate,
    TransportAutoGenerateRunOut,
    TransportAutoGenerateRunRequest,
    TransportAutoGenerateServiceResultOut,
    TransportConfigOut,
    TransportConfigUpsert,
)
from app.services.deletion_guard import build_link_group, raise_conflict_in_use
from app.services.transport_scheduler import (
    compute_next_trigger_utc,
    extract_effective_schedule,
    resolve_service_tz,
    run_auto_generate_for_service,
)
from app.services.trajet_schedule import (
    ComputedHoraire,
    TrajetScheduleInput,
    build_horaire_specs,
    build_stop_specs,
    compute_trajet_schedule,
)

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


def _computed_horaire_to_out(item: ComputedHoraire) -> TrajetHoraireOut:
    return TrajetHoraireOut(
        id=item.id,
        heure_sur_site=item.heure_sur_site,
        heure_depart_theorique=item.heure_depart_theorique,
        heure_depart_calculee=item.heure_depart_calculee,
        heure_depart_effective=item.heure_depart_effective,
        is_manual_override=item.is_manual_override,
        inherited_from_parent=item.inherited_from_parent,
        heure_correspondance=item.heure_correspondance,
        passages_arrets=[
            TrajetArretPassageOut(
                arret_navette_id=p.arret_navette_id,
                arret_nom=p.arret_nom,
                ordre=p.ordre,
                heure_passage=p.heure_passage,
            )
            for p in item.passages_arrets
        ],
    )


async def _hydrate_trajets_out(
    db: AsyncSession,
    rows: list[tuple[Trajet, str]],
) -> list[TrajetOut]:
    """Hydrate une liste de trajets en batch (zéro N+1 / zéro lazy load)."""
    if not rows:
        return []

    trajet_ids = [trajet.id for trajet, _ in rows]

    parent_link_rows = (
        await db.execute(
            select(TrajetParent.enfant_trajet_id, TrajetParent.parent_trajet_id)
            .where(TrajetParent.enfant_trajet_id.in_(trajet_ids))
            .order_by(TrajetParent.id.asc())
        )
    ).all()
    parent_ids_by_enfant: dict[int, list[int]] = {}
    for eid, pid in parent_link_rows:
        bucket = parent_ids_by_enfant.setdefault(eid, [])
        if pid not in bucket:
            bucket.append(pid)

    for trajet, _ in rows:
        if trajet.id not in parent_ids_by_enfant and trajet.parent_trajet_id is not None:
            parent_ids_by_enfant[trajet.id] = [trajet.parent_trajet_id]

    parent_ids: set[int] = set()
    for pid_list in parent_ids_by_enfant.values():
        parent_ids.update(pid_list)

    load_ids = set(trajet_ids) | parent_ids

    parents_by_id: dict[int, Trajet] = {}
    if parent_ids:
        missing_parent_ids = parent_ids - set(trajet_ids)
        for trajet, _ in rows:
            if trajet.id in parent_ids:
                parents_by_id[trajet.id] = trajet
        if missing_parent_ids:
            parent_rows = (
                await db.execute(select(Trajet).where(Trajet.id.in_(missing_parent_ids)))
            ).scalars().all()
            for parent in parent_rows:
                parents_by_id[parent.id] = parent

    enfants_map_by_parent: dict[int, dict[int, TrajetEnfantSummaryOut]] = {}
    child_link_rows = (
        await db.execute(
            select(
                TrajetParent.parent_trajet_id,
                Trajet.id,
                Trajet.nom,
                Trajet.actif,
            )
            .join(Trajet, TrajetParent.enfant_trajet_id == Trajet.id)
            .where(TrajetParent.parent_trajet_id.in_(trajet_ids))
        )
    ).all()
    for pid, cid, cnom, cactif in child_link_rows:
        enfants_map_by_parent.setdefault(pid, {})[cid] = TrajetEnfantSummaryOut(
            id=cid, nom=cnom, actif=cactif
        )

    legacy_child_rows = (
        await db.execute(
            select(Trajet.id, Trajet.nom, Trajet.actif, Trajet.parent_trajet_id)
            .where(Trajet.parent_trajet_id.in_(trajet_ids))
        )
    ).all()
    for cid, cnom, cactif, pid in legacy_child_rows:
        if pid is not None:
            enfants_map_by_parent.setdefault(pid, {}).setdefault(
                cid, TrajetEnfantSummaryOut(id=cid, nom=cnom, actif=cactif)
            )

    enfants_by_parent: dict[int, list[TrajetEnfantSummaryOut]] = {
        pid: sorted(children.values(), key=lambda c: (c.nom, c.id))
        for pid, children in enfants_map_by_parent.items()
    }

    ta_rows = (
        await db.execute(
            select(TrajetArret)
            .where(TrajetArret.trajet_id.in_(load_ids))
            .order_by(TrajetArret.trajet_id.asc(), TrajetArret.ordre.asc(), TrajetArret.id.asc())
        )
    ).scalars().all()
    ta_by_trajet: dict[int, list[TrajetArret]] = {}
    for ta in ta_rows:
        ta_by_trajet.setdefault(ta.trajet_id, []).append(ta)

    th_rows = (
        await db.execute(
            select(TrajetHoraire)
            .where(TrajetHoraire.trajet_id.in_(load_ids))
            .order_by(
                TrajetHoraire.trajet_id.asc(),
                TrajetHoraire.heure_sur_site.asc(),
                TrajetHoraire.id.asc(),
            )
        )
    ).scalars().all()
    th_by_trajet: dict[int, list[TrajetHoraire]] = {}
    for th in th_rows:
        th_by_trajet.setdefault(th.trajet_id, []).append(th)

    all_arret_ids: set[int] = set()
    for ta in ta_rows:
        all_arret_ids.add(ta.arret_navette_id)
    for trajet, _ in rows:
        all_arret_ids.update(trajet.arrets_ordonnes or [])
    for parent in parents_by_id.values():
        all_arret_ids.update(parent.arrets_ordonnes or [])

    arrets_by_id: dict[int, ArretNavette] = {}
    if all_arret_ids:
        arrets = (
            await db.execute(
                select(ArretNavette).where(ArretNavette.id.in_(all_arret_ids))
            )
        ).scalars().all()
        arrets_by_id = {arret.id: arret for arret in arrets}

    schedule_inputs: dict[int, TrajetScheduleInput] = {}
    for tid in load_ids:
        trajet_obj = parents_by_id.get(tid)
        if trajet_obj is None:
            for t, _ in rows:
                if t.id == tid:
                    trajet_obj = t
                    break
        if trajet_obj is None:
            continue
        stops = build_stop_specs(trajet_obj, arrets_by_id, ta_by_trajet.get(tid))
        horaires = build_horaire_specs(th_by_trajet.get(tid))
        schedule_inputs[tid] = TrajetScheduleInput(
            direction=trajet_obj.direction,
            temps_vers_service_minutes=int(trajet_obj.temps_vers_service_minutes or 0),
            stops=stops,
            horaires=horaires,
        )

    result: list[TrajetOut] = []
    for trajet, service_nom in rows:
        spec = schedule_inputs[trajet.id]
        p_ids = parent_ids_by_enfant.get(trajet.id, [])
        parent_objs = [parents_by_id[pid] for pid in p_ids if pid in parents_by_id]
        parent_specs = [
            schedule_inputs[p.id] for p in parent_objs if p.id in schedule_inputs
        ]
        duree_totale, own_horaires, eff_horaires = compute_trajet_schedule(
            spec, parent_specs=parent_specs
        )
        arrets_ordonnes = (
            [s.arret_navette_id for s in spec.stops]
            if ta_by_trajet.get(trajet.id)
            else list(trajet.arrets_ordonnes or [])
        )
        arrets_details = [
            TrajetArretDetailOut(
                id=s.arret_navette_id,
                nom=arret.nom,
                actif=arret.actif,
                ordre=s.ordre,
                temps_precedent_minutes=s.temps_precedent_minutes,
            )
            for s in spec.stops
            if (arret := arrets_by_id.get(s.arret_navette_id)) is not None
        ]
        first_parent = parent_objs[0] if parent_objs else None
        result.append(
            TrajetOut(
                id=trajet.id,
                nom=trajet.nom,
                direction=trajet.direction,
                arrets_ordonnes=arrets_ordonnes,
                arrets_details=arrets_details,
                heure_depart=trajet.heure_depart,
                parent_trajet_id=first_parent.id if first_parent is not None else None,
                parent_trajet_nom=first_parent.nom if first_parent is not None else None,
                parent_trajet_ids=[p.id for p in parent_objs],
                parents=[
                    TrajetParentSummaryOut(id=p.id, nom=p.nom, actif=p.actif)
                    for p in parent_objs
                ],
                enfants=enfants_by_parent.get(trajet.id, []),
                temps_vers_service_minutes=int(trajet.temps_vers_service_minutes or 0),
                duree_totale_minutes=duree_totale,
                horaires=[_computed_horaire_to_out(h) for h in own_horaires],
                horaires_effectifs=[_computed_horaire_to_out(h) for h in eff_horaires],
                service_id=trajet.service_id,
                service_nom=service_nom,
                actif=trajet.actif,
                created_at=trajet.created_at,
                updated_at=trajet.updated_at,
            )
        )
    return result


def _resolve_parent_ids_input(
    payload_ids: list[int] | None,
    payload_id: int | None,
    *,
    ids_provided: bool,
    id_provided: bool,
    fallback: list[int],
) -> list[int]:
    if ids_provided:
        return list(dict.fromkeys(payload_ids or []))
    if id_provided:
        return [payload_id] if payload_id is not None else []
    return list(fallback)


async def _trajet_has_children(db: AsyncSession, trajet_id: int) -> bool:
    child_id = (
        await db.execute(
            select(Trajet.id)
            .where(
                or_(
                    Trajet.parent_trajet_id == trajet_id,
                    Trajet.id.in_(
                        select(TrajetParent.enfant_trajet_id).where(
                            TrajetParent.parent_trajet_id == trajet_id
                        )
                    ),
                )
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return child_id is not None


async def _validate_trajet_parents(
    db: AsyncSession,
    *,
    parent_trajet_ids: list[int],
    service_id: int,
    direction: DirectionTrajet,
    trajet_id: int | None = None,
) -> list[int]:
    deduped = list(dict.fromkeys(parent_trajet_ids))
    if not deduped:
        return []

    if trajet_id is not None and trajet_id in deduped:
        raise AppError(
            422,
            "Un trajet ne peut pas être son propre trajet parent",
            "TRAJET_PARENT_CYCLE",
            field="parent_trajet_ids",
        )

    if trajet_id is not None and await _trajet_has_children(db, trajet_id):
        raise AppError(
            422,
            "Un trajet qui possède déjà des trajets fille ne peut pas être rattaché à un trajet parent",
            "TRAJET_PARENT_HAS_CHILDREN",
            field="parent_trajet_ids",
        )

    parent_rows = (
        await db.execute(select(Trajet).where(Trajet.id.in_(deduped)))
    ).scalars().all()
    parents_by_id = {p.id: p for p in parent_rows}

    parents_with_parent = set(
        (
            await db.execute(
                select(TrajetParent.enfant_trajet_id).where(
                    TrajetParent.enfant_trajet_id.in_(deduped)
                )
            )
        )
        .scalars()
        .all()
    )

    for pid in deduped:
        parent = parents_by_id.get(pid)
        if parent is None:
            raise AppError(
                404,
                "Trajet parent introuvable",
                "NOT_FOUND",
                field="parent_trajet_ids",
            )
        if parent.parent_trajet_id is not None or pid in parents_with_parent:
            raise AppError(
                422,
                "La hiérarchie de trajets est limitée à un seul niveau (parent → fille)",
                "TRAJET_PARENT_DEPTH_EXCEEDED",
                field="parent_trajet_ids",
            )
        if parent.service_id != service_id:
            raise AppError(
                422,
                "Le trajet fille doit appartenir au même service que son trajet parent",
                "TRAJET_PARENT_SERVICE_MISMATCH",
                field="parent_trajet_ids",
            )
        if parent.direction != direction:
            raise AppError(
                422,
                "Le trajet fille doit avoir la même direction que son trajet parent",
                "TRAJET_PARENT_DIRECTION_MISMATCH",
                field="parent_trajet_ids",
            )

    return deduped


async def _sync_trajet_parents(
    db: AsyncSession,
    trajet: Trajet,
    parent_ids: list[int],
    *,
    replace_existing: bool,
) -> None:
    if replace_existing:
        await db.execute(
            delete(TrajetParent).where(TrajetParent.enfant_trajet_id == trajet.id)
        )
        await db.flush()
    for pid in parent_ids:
        db.add(
            TrajetParent(
                enfant_trajet_id=trajet.id,
                parent_trajet_id=pid,
            )
        )


def _resolve_arrets_input(
    arrets: list[TrajetArretInput] | None,
    arrets_ordonnes: list[int] | None,
) -> list[TrajetArretInput]:
    if arrets is not None:
        return [
            TrajetArretInput(
                arret_navette_id=item.arret_navette_id,
                ordre=idx + 1,
                temps_precedent_minutes=0 if idx == 0 else int(item.temps_precedent_minutes),
            )
            for idx, item in enumerate(arrets)
        ]
    return [
        TrajetArretInput(
            arret_navette_id=aid,
            ordre=idx + 1,
            temps_precedent_minutes=0,
        )
        for idx, aid in enumerate(arrets_ordonnes or [])
    ]


async def _sync_trajet_children(
    db: AsyncSession,
    trajet: Trajet,
    *,
    arrets_spec: list[TrajetArretInput] | None,
    horaires_spec: list[TrajetHoraireInput] | None,
    replace_existing: bool,
) -> None:
    if arrets_spec is not None:
        if replace_existing:
            await db.execute(
                delete(TrajetArret).where(TrajetArret.trajet_id == trajet.id)
            )
            await db.flush()
        for idx, item in enumerate(arrets_spec):
            db.add(
                TrajetArret(
                    trajet_id=trajet.id,
                    arret_navette_id=item.arret_navette_id,
                    ordre=idx + 1,
                    temps_precedent_minutes=0 if idx == 0 else int(item.temps_precedent_minutes),
                )
            )

    if horaires_spec is not None:
        if replace_existing:
            await db.execute(
                delete(TrajetHoraire).where(TrajetHoraire.trajet_id == trajet.id)
            )
            await db.flush()
        for item in horaires_spec:
            db.add(
                TrajetHoraire(
                    trajet_id=trajet.id,
                    heure_sur_site=item.heure_sur_site,
                    heure_depart_theorique=item.heure_depart_theorique,
                )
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

    overlap_row = (
        await db.execute(
            select(
                AffectationAgentArret,
                User.prenom,
                User.nom,
                ArretNavette.nom,
            )
            .join(User, AffectationAgentArret.user_id == User.id)
            .join(
                ArretNavette,
                AffectationAgentArret.arret_navette_id == ArretNavette.id,
            )
            .where(*conditions)
            .limit(1)
        )
    ).one_or_none()
    if overlap_row is not None:
        ov_aff, ov_prenom, ov_nom, ov_arret_nom = overlap_row
        debut_fr = ov_aff.date_debut.strftime("%d/%m/%Y")
        if ov_aff.date_fin is None:
            detail = (
                f"{ov_prenom} {ov_nom} est déjà affecté à l'arrêt « {ov_arret_nom} » "
                f"à partir du {debut_fr}"
            )
        else:
            fin_fr = ov_aff.date_fin.strftime("%d/%m/%Y")
            detail = (
                f"{ov_prenom} {ov_nom} est déjà affecté à l'arrêt « {ov_arret_nom} » "
                f"du {debut_fr} au {fin_fr}"
            )
        raise AppError(
            409,
            detail,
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

    ta_trajet_ids = {
        row[0]
        for row in (
            await db.execute(
                select(TrajetArret.trajet_id).where(
                    TrajetArret.arret_navette_id == arret_id
                )
            )
        ).all()
    }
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
        if trajet_id in ta_trajet_ids or arret_id in (arrets_ordonnes or [])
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
    hydrated = await _hydrate_trajets_out(
        db, [(trajet, service_nom) for trajet, service_nom in rows]
    )
    return build_paginated(
        items=hydrated,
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
    arrets_spec = _resolve_arrets_input(payload.arrets, payload.arrets_ordonnes)
    arret_ids = [item.arret_navette_id for item in arrets_spec]

    service, _arrets_by_id = await _validate_trajet_arrets(
        db, arret_ids, payload.service_id
    )
    resolved_parent_ids = _resolve_parent_ids_input(
        payload.parent_trajet_ids,
        payload.parent_trajet_id,
        ids_provided="parent_trajet_ids" in payload.model_fields_set,
        id_provided="parent_trajet_id" in payload.model_fields_set,
        fallback=[],
    )
    resolved_parent_ids = await _validate_trajet_parents(
        db,
        parent_trajet_ids=resolved_parent_ids,
        service_id=payload.service_id,
        direction=payload.direction,
        trajet_id=None,
    )
    service_nom = service.nom

    trajet = Trajet(
        nom=payload.nom,
        direction=payload.direction,
        arrets_ordonnes=arret_ids,
        heure_depart=payload.heure_depart,
        parent_trajet_id=resolved_parent_ids[0] if resolved_parent_ids else None,
        temps_vers_service_minutes=payload.temps_vers_service_minutes,
        service_id=payload.service_id,
        actif=payload.actif,
    )
    db.add(trajet)
    try:
        await db.flush()
        await _sync_trajet_parents(
            db, trajet, resolved_parent_ids, replace_existing=False
        )
        await _sync_trajet_children(
            db,
            trajet,
            arrets_spec=arrets_spec,
            horaires_spec=payload.horaires if payload.horaires is not None else [],
            replace_existing=False,
        )
        await db.flush()
        if payload.horaires and payload.heure_depart is None:
            await db.refresh(trajet)
            hydrated_tmp = (await _hydrate_trajets_out(db, [(trajet, service_nom)]))[0]
            if hydrated_tmp.horaires_effectifs:
                trajet.heure_depart = hydrated_tmp.horaires_effectifs[0].heure_depart_effective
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
    return (await _hydrate_trajets_out(db, [(trajet, service_nom)]))[0]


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
    return (await _hydrate_trajets_out(db, [(trajet, service_nom)]))[0]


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
    new_direction = updates.get("direction", trajet.direction)
    existing_parent_ids = list(
        (
            await db.execute(
                select(TrajetParent.parent_trajet_id)
                .where(TrajetParent.enfant_trajet_id == trajet_id)
                .order_by(TrajetParent.id.asc())
            )
        )
        .scalars()
        .all()
    )
    if not existing_parent_ids and trajet.parent_trajet_id is not None:
        existing_parent_ids = [trajet.parent_trajet_id]

    ids_provided = "parent_trajet_ids" in updates
    id_provided = "parent_trajet_id" in updates
    resolved_parent_ids = _resolve_parent_ids_input(
        updates.get("parent_trajet_ids"),
        updates.get("parent_trajet_id"),
        ids_provided=ids_provided,
        id_provided=id_provided,
        fallback=existing_parent_ids,
    )

    if new_service_id != trajet.service_id or new_direction != trajet.direction:
        if await _trajet_has_children(db, trajet_id):
            raise AppError(
                422,
                "Impossible de modifier le service ou la direction d'un trajet qui possède des trajets fille",
                "TRAJET_PARENT_MODIFICATION_BLOCKED",
                field="service_id" if new_service_id != trajet.service_id else "direction",
            )

    resolved_parent_ids = await _validate_trajet_parents(
        db,
        parent_trajet_ids=resolved_parent_ids,
        service_id=new_service_id,
        direction=new_direction,
        trajet_id=trajet_id,
    )

    arrets_spec: list[TrajetArretInput] | None = None
    if "arrets" in updates or "arrets_ordonnes" in updates:
        arrets_spec = _resolve_arrets_input(
            payload.arrets if "arrets" in updates else None,
            payload.arrets_ordonnes if "arrets_ordonnes" in updates else None,
        )
        new_arret_ids = [item.arret_navette_id for item in arrets_spec]
    else:
        existing_ta_ids = (
            await db.execute(
                select(TrajetArret.arret_navette_id)
                .where(TrajetArret.trajet_id == trajet_id)
                .order_by(TrajetArret.ordre.asc(), TrajetArret.id.asc())
            )
        ).scalars().all()
        new_arret_ids = list(existing_ta_ids) if existing_ta_ids else list(trajet.arrets_ordonnes or [])

    service, _arrets_by_id = await _validate_trajet_arrets(
        db, new_arret_ids, new_service_id
    )
    service_nom = service.nom

    horaires_spec: list[TrajetHoraireInput] | None = (
        payload.horaires if "horaires" in updates else None
    )

    for scalar_field in (
        "nom",
        "direction",
        "temps_vers_service_minutes",
        "service_id",
        "actif",
    ):
        if scalar_field in updates:
            setattr(trajet, scalar_field, updates[scalar_field])
    if ids_provided or id_provided:
        trajet.parent_trajet_id = (
            resolved_parent_ids[0] if resolved_parent_ids else None
        )
    if "heure_depart" in updates:
        trajet.heure_depart = updates["heure_depart"]
    if arrets_spec is not None:
        trajet.arrets_ordonnes = [item.arret_navette_id for item in arrets_spec]

    try:
        await db.flush()
        if ids_provided or id_provided:
            await _sync_trajet_parents(
                db, trajet, resolved_parent_ids, replace_existing=True
            )
        await _sync_trajet_children(
            db,
            trajet,
            arrets_spec=arrets_spec,
            horaires_spec=horaires_spec,
            replace_existing=True,
        )
        await db.flush()
        if horaires_spec and (
            "heure_depart" not in updates or updates.get("heure_depart") is None
        ):
            await db.refresh(trajet)
            hydrated_tmp = (await _hydrate_trajets_out(db, [(trajet, service_nom)]))[0]
            if hydrated_tmp.horaires_effectifs:
                trajet.heure_depart = hydrated_tmp.horaires_effectifs[0].heure_depart_effective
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
    return (await _hydrate_trajets_out(db, [(trajet, service_nom)]))[0]


@router.delete("/trajets/{trajet_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_trajet(
    trajet_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un trajet navette (bloqué si des trajets fille y sont rattachés)."""
    trajet = await _get_trajet_or_404(db, trajet_id)

    child_filter = or_(
        Trajet.parent_trajet_id == trajet_id,
        Trajet.id.in_(
            select(TrajetParent.enfant_trajet_id).where(
                TrajetParent.parent_trajet_id == trajet_id
            )
        ),
    )
    child_count = int(
        (
            await db.execute(
                select(func.count(Trajet.id)).where(child_filter)
            )
        ).scalar_one()
    )
    child_rows = [
        (row.id, row.nom)
        for row in (
            await db.execute(
                select(Trajet.id, Trajet.nom)
                .where(child_filter)
                .order_by(Trajet.nom.asc(), Trajet.id.asc())
                .limit(10)
            )
        ).all()
    ]
    raise_conflict_in_use(
        entity="trajet",
        entity_id=trajet_id,
        field="trajet_id",
        can_close=False,
        links=[
            build_link_group(
                "trajets_filles",
                "Trajets fille",
                child_rows,
                child_count,
            )
        ],
        detail="Impossible de supprimer ce trajet car il possède des trajets fille rattachés",
    )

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

    prev_open: AffectationAgentArret | None = None
    if payload.close_previous:
        prev_open = (
            await db.execute(
                select(AffectationAgentArret)
                .where(
                    AffectationAgentArret.user_id == payload.user_id,
                    AffectationAgentArret.date_fin.is_(None),
                    AffectationAgentArret.date_debut < payload.date_debut,
                )
                .order_by(
                    AffectationAgentArret.date_debut.desc(),
                    AffectationAgentArret.id.desc(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

    await _check_agent_arret_overlap(
        db,
        user_id=payload.user_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        exclude_id=prev_open.id if prev_open is not None else None,
    )

    user_matricule = user.matricule
    user_nom = user.nom
    user_prenom = user.prenom
    service_id_val = service.id
    service_nom = service.nom
    arret_nom = arret.nom

    if prev_open is not None:
        prev_open.date_fin = payload.date_debut - timedelta(days=1)
        await db.flush()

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


def _build_transport_config_out(
    service: Service, cfg: TransportConfig | None
) -> TransportConfigOut:
    eff = extract_effective_schedule(cfg)
    tz = resolve_service_tz(service.fuseau_horaire)
    next_run = compute_next_trigger_utc(
        enabled=eff["auto_generate_enabled"],
        actif=eff["actif"],
        frequency=eff["auto_generate_frequency"],
        exec_time=eff["auto_generate_time"],
        weekday=eff["auto_generate_weekday"],
        tz=tz,
    )
    return TransportConfigOut(
        id=cfg.id if cfg is not None else None,
        service_id=service.id,
        service_code=service.code,
        service_nom=service.nom,
        service_fuseau_horaire=service.fuseau_horaire,
        email_transporteur=cfg.email_transporteur if cfg is not None else None,
        email_interne=cfg.email_interne if cfg is not None else None,
        actif=eff["actif"],
        auto_generate_enabled=eff["auto_generate_enabled"],
        auto_generate_frequency=eff["auto_generate_frequency"],
        auto_generate_time=eff["auto_generate_time"],
        auto_generate_weekday=eff["auto_generate_weekday"],
        horizon_mois=eff["horizon_mois"],
        purge_previous_months=eff["purge_previous_months"],
        last_auto_generated_at=eff["last_auto_generated_at"],
        last_auto_generate_summary=eff["last_auto_generate_summary"],
        next_auto_generate_at=next_run,
        created_at=cfg.created_at if cfg is not None else None,
        updated_at=cfg.updated_at if cfg is not None else None,
    )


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
    return [_build_transport_config_out(svc, cfg) for svc, cfg in rows]


@router.put("/transport/config/{service_id}", response_model=TransportConfigOut)
async def upsert_transport_config(
    service_id: int,
    payload: TransportConfigUpsert,
    db: AsyncSession = Depends(get_db),
) -> TransportConfigOut:
    """Crée ou met à jour partiellement la configuration transport d'un service (upsert)."""
    service = await _get_service_or_404(db, service_id)
    updates = payload.model_dump(exclude_unset=True)

    cfg = (
        await db.execute(
            select(TransportConfig).where(TransportConfig.service_id == service_id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = TransportConfig(
            service_id=service_id,
            email_transporteur=updates.get("email_transporteur"),
            email_interne=updates.get("email_interne"),
            actif=updates.get("actif", True),
            auto_generate_enabled=updates.get("auto_generate_enabled", True),
            auto_generate_frequency=updates.get("auto_generate_frequency", "daily"),
            auto_generate_time=updates.get("auto_generate_time")
            or extract_effective_schedule(None)["auto_generate_time"],
            auto_generate_weekday=updates.get("auto_generate_weekday", 0),
            horizon_mois=updates.get("horizon_mois", 2),
            purge_previous_months=updates.get("purge_previous_months", True),
        )
        db.add(cfg)
    else:
        for field_name, value in updates.items():
            setattr(cfg, field_name, value)

    await db.commit()
    await db.refresh(cfg)
    return _build_transport_config_out(service, cfg)


@router.post(
    "/transport/auto-generate/run",
    response_model=TransportAutoGenerateRunOut,
)
async def run_transport_auto_generate_now(
    payload: TransportAutoGenerateRunRequest,
    db: AsyncSession = Depends(get_db),
) -> TransportAutoGenerateRunOut:
    """Exécute immédiatement (bypass planning auto) la génération des navettes M..M+horizon."""
    results: list[TransportAutoGenerateServiceResultOut] = []

    if payload.service_id is not None:
        service = await _get_service_or_404(db, payload.service_id)
        cfg = (
            await db.execute(
                select(TransportConfig).where(
                    TransportConfig.service_id == payload.service_id
                )
            )
        ).scalar_one_or_none()
        res = await run_auto_generate_for_service(
            db,
            service,
            cfg,
            conserver_modifications=payload.conserver_modifications,
        )
        results.append(TransportAutoGenerateServiceResultOut(**res))
        return TransportAutoGenerateRunOut(results=results)

    rows = (
        await db.execute(
            select(Service, TransportConfig)
            .outerjoin(TransportConfig, TransportConfig.service_id == Service.id)
            .order_by(Service.nom.asc(), Service.id.asc())
        )
    ).all()
    for service, cfg in rows:
        if cfg is not None and not cfg.actif:
            continue
        res = await run_auto_generate_for_service(
            db,
            service,
            cfg,
            conserver_modifications=payload.conserver_modifications,
        )
        results.append(TransportAutoGenerateServiceResultOut(**res))

    return TransportAutoGenerateRunOut(results=results)
