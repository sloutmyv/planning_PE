"""Endpoints API d'édition unitaire et en masse des affectations (/api/v1/assignments)."""
import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.poste import Poste
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User, UserRole
from app.schemas.assignment import (
    AssignmentBulkCreateOut,
    AssignmentBulkCreateRequest,
    AssignmentCheckOut,
    AssignmentCheckRequest,
    AssignmentConflictOut,
    AssignmentCreateRequest,
    AssignmentUpdateRequest,
)
from app.schemas.planning import AssignmentOut
from app.services.planning_rules import check_assignment_conflicts, shift_interval

router = APIRouter(tags=["assignments"])


async def require_assignment_write_access(
    db: AsyncSession,
    current_user: User,
    target_user_id: int,
    equipe_id: int | None,
    target_date: datetime.date,
) -> tuple[User, int | None, int | None]:
    """Résout le périmètre équipe/service de l'agent et vérifie le droit d'écriture."""
    target_user = await db.get(User, target_user_id)
    if target_user is None:
        raise AppError(404, "Agent introuvable", "NOT_FOUND", field="user_id")

    team: Team | None = None
    resolved_equipe_id: int | None = None
    resolved_service_id: int | None = None

    if equipe_id is not None:
        row = (
            await db.execute(
                select(Team, Departement)
                .join(Departement, Team.departement_id == Departement.id)
                .where(Team.id == equipe_id)
            )
        ).one_or_none()
        if row is None:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
        team, dept = row
        resolved_equipe_id = team.id
        resolved_service_id = dept.service_id
    else:
        aff_row = (
            await db.execute(
                select(AffectationAgentPoste, Team, Departement)
                .join(Team, AffectationAgentPoste.equipe_id == Team.id)
                .join(Departement, Team.departement_id == Departement.id)
                .where(
                    AffectationAgentPoste.user_id == target_user_id,
                    AffectationAgentPoste.date_debut <= target_date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= target_date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        ).first()
        if aff_row is not None:
            _aff, team, dept = aff_row
            resolved_equipe_id = team.id
            resolved_service_id = dept.service_id
        elif target_user.equipe_id is not None:
            row = (
                await db.execute(
                    select(Team, Departement)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(Team.id == target_user.equipe_id)
                )
            ).one_or_none()
            if row is not None:
                team, dept = row
                resolved_equipe_id = team.id
                resolved_service_id = dept.service_id
            else:
                resolved_service_id = target_user.service_id
        else:
            resolved_service_id = target_user.service_id

    if current_user.role == UserRole.admin:
        return target_user, resolved_equipe_id, resolved_service_id
    if current_user.role == UserRole.cadre:
        if (
            current_user.service_id is not None
            and current_user.service_id == resolved_service_id
        ):
            return target_user, resolved_equipe_id, resolved_service_id
        raise AppError(
            403,
            "Accès limité à votre service de rattachement",
            "SERVICE_ACCESS_DENIED",
        )
    if current_user.role == UserRole.manager:
        if (
            resolved_equipe_id is not None
            and team is not None
            and (
                current_user.equipe_id == resolved_equipe_id
                or team.manager_id == current_user.id
            )
        ):
            return target_user, resolved_equipe_id, resolved_service_id
        raise AppError(
            403,
            "Accès limité à votre équipe",
            "TEAM_ACCESS_DENIED",
        )
    raise AppError(
        403,
        "Vous n'avez pas les droits d'écriture sur le planning",
        "PLANNING_WRITE_DENIED",
    )


def _assignment_select():
    return (
        select(
            Assignment,
            User.matricule,
            User.nom,
            User.prenom,
            Team.nom,
            Poste.nom,
            ShiftType.code,
            ShiftType.nom,
            ShiftType.couleur,
        )
        .join(User, Assignment.user_id == User.id)
        .outerjoin(Team, Assignment.equipe_id == Team.id)
        .outerjoin(Poste, Assignment.poste_id == Poste.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
    )


def _build_assignment_out(
    row: Any,
    *,
    cell_assignments: list[AssignmentOut] | None = None,
) -> AssignmentOut:
    (
        assign,
        user_matricule,
        user_nom,
        user_prenom,
        equipe_nom,
        poste_nom,
        st_code,
        st_nom,
        st_couleur,
    ) = row
    return AssignmentOut(
        id=assign.id,
        user_id=assign.user_id,
        user_matricule=user_matricule,
        user_nom=user_nom,
        user_prenom=user_prenom,
        equipe_id=assign.equipe_id,
        equipe_nom=equipe_nom,
        poste_id=assign.poste_id,
        poste_nom=poste_nom,
        date=assign.date,
        demi_journee=assign.demi_journee,
        type_horaire_id=assign.type_horaire_id,
        type_horaire_code=st_code,
        type_horaire_nom=st_nom,
        type_horaire_couleur=st_couleur,
        plan_journalier_id=assign.plan_journalier_id,
        heure_debut=assign.heure_debut,
        heure_fin=assign.heure_fin,
        statut=assign.statut,
        is_manual=assign.is_manual,
        override_reason=assign.override_reason,
        created_at=assign.created_at,
        updated_at=assign.updated_at,
        cell_assignments=cell_assignments,
    )


async def _load_cell_assignments(
    db: AsyncSession,
    user_id: int,
    target_date: datetime.date,
    demi_journee: DemiJournee,
) -> list[AssignmentOut]:
    rows = (
        await db.execute(
            _assignment_select()
            .where(
                Assignment.user_id == user_id,
                Assignment.date == target_date,
                Assignment.demi_journee == demi_journee,
            )
            .order_by(Assignment.heure_debut.asc().nulls_first(), Assignment.id.asc())
        )
    ).all()
    items = [_build_assignment_out(row, cell_assignments=None) for row in rows]
    items.sort(
        key=lambda a: (
            a.heure_debut is not None,
            a.heure_debut or datetime.time.min,
            a.id,
        )
    )
    return items


async def _serialize_assignment(
    db: AsyncSession,
    assignment_id: int,
    *,
    include_cell: bool = True,
) -> AssignmentOut:
    row = (
        await db.execute(_assignment_select().where(Assignment.id == assignment_id))
    ).one()
    assign = row[0]
    cell_items: list[AssignmentOut] | None = None
    if include_cell:
        cell_items = await _load_cell_assignments(
            db, assign.user_id, assign.date, assign.demi_journee
        )
    return _build_assignment_out(row, cell_assignments=cell_items)


async def _apply_slot_split(
    db: AsyncSession,
    existing_rows: list[Assignment],
    *,
    cand_start: datetime.datetime,
    cand_end: datetime.datetime,
    new_data: dict[str, Any],
    current_user: User,
    override_by: int | None,
    override_reason: str | None,
) -> tuple[Assignment, bool]:
    """Insère un créneau en rognant/découpant les créneaux existants chevauchants.

    Retourne (affectation_cible, updated_in_place).
    """
    covered_rows: list[Assignment] = []
    modified_or_created_other = False

    for existing in existing_rows:
        ex_start, ex_end = shift_interval(
            existing.date,
            existing.demi_journee,
            existing.heure_debut,
            existing.heure_fin,
        )
        if not (ex_start < cand_end and cand_start < ex_end):
            continue

        if cand_start <= ex_start and ex_end <= cand_end:
            covered_rows.append(existing)
        elif ex_start < cand_start and cand_end < ex_end:
            # Découpage interne : segment avant + segment arrière
            existing.heure_debut = ex_start.time()
            existing.heure_fin = cand_start.time()
            existing.is_manual = True
            existing.updated_by = current_user.id

            back_segment = Assignment(
                user_id=existing.user_id,
                equipe_id=existing.equipe_id,
                poste_id=existing.poste_id,
                date=existing.date,
                demi_journee=existing.demi_journee,
                type_horaire_id=existing.type_horaire_id,
                heure_debut=cand_end.time(),
                heure_fin=ex_end.time(),
                statut=existing.statut,
                is_manual=True,
                created_by=current_user.id,
            )
            db.add(back_segment)
            modified_or_created_other = True
        elif ex_start < cand_start < ex_end <= cand_end:
            # Rognage fin
            existing.heure_debut = ex_start.time()
            existing.heure_fin = cand_start.time()
            existing.is_manual = True
            existing.updated_by = current_user.id
            modified_or_created_other = True
        elif cand_start <= ex_start < cand_end < ex_end:
            # Rognage début
            existing.heure_debut = cand_end.time()
            existing.heure_fin = ex_end.time()
            existing.is_manual = True
            existing.updated_by = current_user.id
            modified_or_created_other = True

    if len(covered_rows) == 1 and not modified_or_created_other:
        existing = covered_rows[0]
        if new_data.get("equipe_id") is not None and (
            new_data.get("overwrite_equipe") or existing.equipe_id is None
        ):
            existing.equipe_id = new_data["equipe_id"]
        if new_data.get("poste_id") is not None and (
            new_data.get("overwrite_poste") or existing.poste_id is None
        ):
            existing.poste_id = new_data["poste_id"]
        existing.type_horaire_id = new_data["type_horaire_id"]
        existing.heure_debut = new_data["heure_debut"]
        existing.heure_fin = new_data["heure_fin"]
        existing.statut = new_data["statut"]
        existing.is_manual = True
        existing.override_reason = override_reason
        existing.override_by = override_by
        existing.updated_by = current_user.id
        await db.flush()
        return existing, True

    for covered in covered_rows:
        await db.delete(covered)
    if covered_rows:
        await db.flush()

    created = Assignment(
        user_id=new_data["user_id"],
        equipe_id=new_data["equipe_id"],
        poste_id=new_data["poste_id"],
        date=new_data["date"],
        demi_journee=new_data["demi_journee"],
        type_horaire_id=new_data["type_horaire_id"],
        heure_debut=new_data["heure_debut"],
        heure_fin=new_data["heure_fin"],
        statut=new_data["statut"],
        is_manual=True,
        override_reason=override_reason,
        override_by=override_by,
        created_by=current_user.id,
    )
    db.add(created)
    await db.flush()
    return created, False


def _resolve_override(
    conflicts: list[dict[str, Any]],
    override: bool,
    override_reason: str | None,
    current_user_id: int,
) -> tuple[str | None, int | None]:
    """Valide le forçage en cas de conflit et retourne (override_reason, override_by)."""
    if not conflicts:
        return None, None
    if not override:
        raise AppError(
            409,
            conflicts[0]["detail"],
            conflicts[0]["code"],
            context={"override_possible": True, "conflicts": conflicts},
        )
    cleaned_reason = (override_reason or "").strip()
    if not cleaned_reason:
        raise AppError(
            422,
            "Une justification est obligatoire pour forcer cette affectation",
            "OVERRIDE_REASON_REQUIRED",
            field="override_reason",
        )
    return cleaned_reason, current_user_id


@router.post("/check", response_model=AssignmentCheckOut)
async def check_assignment(
    payload: AssignmentCheckRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentCheckOut:
    """Pré-vérifie les conflits d'un créneau avant enregistrement."""
    equipe_id: int | None = None
    if payload.assignment_id is not None:
        existing_ref = await db.get(Assignment, payload.assignment_id)
        if existing_ref is not None and existing_ref.user_id == payload.user_id:
            equipe_id = existing_ref.equipe_id

    await require_assignment_write_access(
        db, current_user, payload.user_id, equipe_id, payload.date
    )

    shift_type = await db.get(ShiftType, payload.type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )

    conflicts = await check_assignment_conflicts(
        db,
        user_id=payload.user_id,
        target_date=payload.date,
        demi_journee=payload.demi_journee,
        type_horaire_code=shift_type.code,
        statut=payload.statut,
        heure_debut=payload.heure_debut,
        heure_fin=payload.heure_fin,
        exclude_assignment_id=payload.assignment_id,
        replace_mode=payload.replace_mode,
    )
    return AssignmentCheckOut(
        has_conflicts=bool(conflicts),
        conflicts=[AssignmentConflictOut(**c) for c in conflicts],
    )


@router.post("/bulk", response_model=AssignmentBulkCreateOut)
async def bulk_create_assignments(
    payload: AssignmentBulkCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentBulkCreateOut:
    """Crée en masse des affectations sur une période [date_debut, date_fin] en une transaction."""
    target_user, _resolved_eq, _resolved_svc = await require_assignment_write_access(
        db, current_user, payload.user_id, None, payload.date_debut
    )

    shift_type = await db.get(ShiftType, payload.type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )

    aff_rows = list(
        (
            await db.execute(
                select(AffectationAgentPoste)
                .where(
                    AffectationAgentPoste.user_id == payload.user_id,
                    AffectationAgentPoste.date_debut <= payload.date_fin,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= payload.date_debut,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        )
        .scalars()
        .all()
    )

    if current_user.role == UserRole.manager:
        checked_equipes: set[int] = set()
        for aff in aff_rows:
            if aff.equipe_id not in checked_equipes:
                await require_assignment_write_access(
                    db,
                    current_user,
                    payload.user_id,
                    aff.equipe_id,
                    max(aff.date_debut, payload.date_debut),
                )
                checked_equipes.add(aff.equipe_id)

    existing_all = list(
        (
            await db.execute(
                select(Assignment)
                .where(
                    Assignment.user_id == payload.user_id,
                    Assignment.date >= payload.date_debut,
                    Assignment.date <= payload.date_fin,
                    Assignment.demi_journee.in_(payload.demi_journees),
                )
                .order_by(
                    Assignment.date.asc(),
                    Assignment.demi_journee.asc(),
                    Assignment.heure_debut.asc().nulls_first(),
                    Assignment.id.asc(),
                )
            )
        )
        .scalars()
        .all()
    )
    existing_by_cell: dict[tuple[datetime.date, DemiJournee], list[Assignment]] = {}
    for row in existing_all:
        existing_by_cell.setdefault((row.date, row.demi_journee), []).append(row)

    created_count = 0
    updated_count = 0
    skipped_count = 0
    affected_objs: list[Assignment] = []

    current_day = payload.date_debut
    while current_day <= payload.date_fin:
        day_equipe_id = target_user.equipe_id
        day_poste_id: int | None = None
        for aff in aff_rows:
            if aff.date_debut <= current_day and (
                aff.date_fin is None or aff.date_fin >= current_day
            ):
                day_equipe_id = aff.equipe_id
                day_poste_id = aff.poste_id
                break

        for dj in payload.demi_journees:
            cell_rows = existing_by_cell.get((current_day, dj), [])
            cand_start, cand_end = shift_interval(
                current_day, dj, payload.heure_debut, payload.heure_fin
            )
            has_overlap = any(
                ex_start < cand_end and cand_start < ex_end
                for ex_start, ex_end in (
                    shift_interval(
                        r.date, r.demi_journee, r.heure_debut, r.heure_fin
                    )
                    for r in cell_rows
                )
            )
            if has_overlap and not payload.ecraser_existants:
                skipped_count += 1
                continue

            target_obj, updated_in_place = await _apply_slot_split(
                db,
                cell_rows,
                cand_start=cand_start,
                cand_end=cand_end,
                new_data={
                    "user_id": payload.user_id,
                    "equipe_id": day_equipe_id,
                    "poste_id": day_poste_id,
                    "date": current_day,
                    "demi_journee": dj,
                    "type_horaire_id": payload.type_horaire_id,
                    "heure_debut": payload.heure_debut,
                    "heure_fin": payload.heure_fin,
                    "statut": AssignmentStatut.planifie,
                    "overwrite_equipe": False,
                    "overwrite_poste": False,
                },
                current_user=current_user,
                override_by=None,
                override_reason=None,
            )
            if updated_in_place:
                updated_count += 1
            else:
                created_count += 1
            affected_objs.append(target_obj)

        current_day += datetime.timedelta(days=1)

    await db.commit()

    serialized_assignments: list[AssignmentOut] = []
    if affected_objs:
        affected_ids = [obj.id for obj in affected_objs]
        rows = (
            await db.execute(
                _assignment_select()
                .where(Assignment.id.in_(affected_ids))
                .order_by(
                    Assignment.date.asc(),
                    Assignment.demi_journee.asc(),
                    Assignment.heure_debut.asc().nulls_first(),
                    Assignment.id.asc(),
                )
            )
        ).all()
        serialized_assignments = [
            _build_assignment_out(row, cell_assignments=None) for row in rows
        ]
        serialized_assignments.sort(
            key=lambda a: (
                a.date,
                a.demi_journee.value,
                a.heure_debut is not None,
                a.heure_debut or datetime.time.min,
                a.id,
            )
        )

    return AssignmentBulkCreateOut(
        created=created_count,
        updated=updated_count,
        skipped=skipped_count,
        assignments=serialized_assignments,
    )


@router.post("", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
async def upsert_assignment(
    payload: AssignmentCreateRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentOut:
    """Crée ou met à jour manuellement un créneau (avec remplacement ou fractionnement multi-créneaux)."""
    _target_user, resolved_equipe_id, _resolved_service_id = (
        await require_assignment_write_access(
            db, current_user, payload.user_id, payload.equipe_id, payload.date
        )
    )

    shift_type = await db.get(ShiftType, payload.type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )

    if payload.poste_id is not None:
        poste = await db.get(Poste, payload.poste_id)
        if poste is None:
            raise AppError(404, "Poste introuvable", "NOT_FOUND", field="poste_id")

    existing_rows = list(
        (
            await db.execute(
                select(Assignment)
                .where(
                    Assignment.user_id == payload.user_id,
                    Assignment.date == payload.date,
                    Assignment.demi_journee == payload.demi_journee,
                )
                .order_by(Assignment.heure_debut.asc().nulls_first(), Assignment.id.asc())
            )
        )
        .scalars()
        .all()
    )

    replace_mode: Literal["auto", "add", "replace"] = (
        "replace" if payload.replace_existing else "auto"
    )
    conflicts = await check_assignment_conflicts(
        db,
        user_id=payload.user_id,
        target_date=payload.date,
        demi_journee=payload.demi_journee,
        type_horaire_code=shift_type.code,
        statut=payload.statut,
        heure_debut=payload.heure_debut,
        heure_fin=payload.heure_fin,
        replace_mode=replace_mode,
    )
    override_reason, override_by = _resolve_override(
        conflicts, payload.override, payload.override_reason, current_user.id
    )

    if payload.replace_existing:
        if existing_rows:
            response.status_code = status.HTTP_200_OK
            existing = existing_rows[0]
            for extra in existing_rows[1:]:
                await db.delete(extra)
            if payload.equipe_id is not None:
                existing.equipe_id = resolved_equipe_id
            if payload.poste_id is not None:
                existing.poste_id = payload.poste_id
            existing.type_horaire_id = payload.type_horaire_id
            existing.heure_debut = payload.heure_debut
            existing.heure_fin = payload.heure_fin
            existing.statut = payload.statut
            existing.is_manual = True
            existing.override_reason = override_reason
            existing.override_by = override_by
            existing.updated_by = current_user.id
            target_id = existing.id
        else:
            response.status_code = status.HTTP_201_CREATED
            created = Assignment(
                user_id=payload.user_id,
                equipe_id=resolved_equipe_id,
                poste_id=payload.poste_id,
                date=payload.date,
                demi_journee=payload.demi_journee,
                type_horaire_id=payload.type_horaire_id,
                heure_debut=payload.heure_debut,
                heure_fin=payload.heure_fin,
                statut=payload.statut,
                is_manual=True,
                override_reason=override_reason,
                override_by=override_by,
                created_by=current_user.id,
            )
            db.add(created)
            await db.flush()
            target_id = created.id
    else:
        cand_start, cand_end = shift_interval(
            payload.date, payload.demi_journee, payload.heure_debut, payload.heure_fin
        )
        target_obj, updated_in_place = await _apply_slot_split(
            db,
            existing_rows,
            cand_start=cand_start,
            cand_end=cand_end,
            new_data={
                "user_id": payload.user_id,
                "equipe_id": resolved_equipe_id,
                "poste_id": payload.poste_id,
                "date": payload.date,
                "demi_journee": payload.demi_journee,
                "type_horaire_id": payload.type_horaire_id,
                "heure_debut": payload.heure_debut,
                "heure_fin": payload.heure_fin,
                "statut": payload.statut,
                "overwrite_equipe": payload.equipe_id is not None,
                "overwrite_poste": payload.poste_id is not None,
            },
            current_user=current_user,
            override_by=override_by,
            override_reason=override_reason,
        )
        response.status_code = (
            status.HTTP_200_OK if updated_in_place else status.HTTP_201_CREATED
        )
        target_id = target_obj.id

    await db.commit()
    return await _serialize_assignment(db, target_id, include_cell=True)


@router.put("/{assignment_id}", response_model=AssignmentOut)
async def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentOut:
    """Modifie partiellement un créneau existant."""
    assignment = await db.get(Assignment, assignment_id)
    if assignment is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="assignment_id"
        )

    await require_assignment_write_access(
        db, current_user, assignment.user_id, assignment.equipe_id, assignment.date
    )

    fields_set = payload.model_fields_set
    if "type_horaire_id" in fields_set:
        if payload.type_horaire_id is None:
            raise AppError(
                422,
                "Le type d'horaire est obligatoire",
                "VALIDATION_ERROR",
                field="type_horaire_id",
            )
        target_type_horaire_id = payload.type_horaire_id
    else:
        target_type_horaire_id = assignment.type_horaire_id

    if "statut" in fields_set:
        if payload.statut is None:
            raise AppError(
                422,
                "Le statut est obligatoire",
                "VALIDATION_ERROR",
                field="statut",
            )
        target_statut = payload.statut
    else:
        target_statut = assignment.statut

    target_heure_debut = (
        payload.heure_debut if "heure_debut" in fields_set else assignment.heure_debut
    )
    target_heure_fin = (
        payload.heure_fin if "heure_fin" in fields_set else assignment.heure_fin
    )

    shift_type = await db.get(ShiftType, target_type_horaire_id)
    if shift_type is None:
        raise AppError(
            404, "Type d'horaire introuvable", "NOT_FOUND", field="type_horaire_id"
        )

    conflicts = await check_assignment_conflicts(
        db,
        user_id=assignment.user_id,
        target_date=assignment.date,
        demi_journee=assignment.demi_journee,
        type_horaire_code=shift_type.code,
        statut=target_statut,
        heure_debut=target_heure_debut,
        heure_fin=target_heure_fin,
        exclude_assignment_id=assignment.id,
    )
    override_reason, override_by = _resolve_override(
        conflicts, payload.override, payload.override_reason, current_user.id
    )

    assignment.type_horaire_id = target_type_horaire_id
    assignment.statut = target_statut
    assignment.heure_debut = target_heure_debut
    assignment.heure_fin = target_heure_fin
    assignment.is_manual = True
    assignment.override_reason = override_reason
    assignment.override_by = override_by
    assignment.updated_by = current_user.id

    await db.commit()
    return await _serialize_assignment(db, assignment.id, include_cell=True)


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Supprime un créneau de planning existant."""
    assignment = await db.get(Assignment, assignment_id)
    if assignment is None:
        raise AppError(
            404, "Affectation introuvable", "NOT_FOUND", field="assignment_id"
        )

    await require_assignment_write_access(
        db, current_user, assignment.user_id, assignment.equipe_id, assignment.date
    )

    await db.delete(assignment)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
