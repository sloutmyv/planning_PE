"""Service de génération automatique des mises à blanc Base Vie (Bloc 6.3)."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_chambre import AffectationAgentChambre
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.assignment import Assignment, AssignmentStatut
from app.models.chambre import Chambre
from app.models.departement import Departement
from app.models.mise_a_blanc import MiseABlanc, MiseABlancStatut
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User

_MAX_GENERATE_DAYS = 366

MiseABlancKey = tuple[int, date]


@dataclass(slots=True)
class _TargetMiseABlanc:
    chambre_id: int
    service_id: int
    user_id: int
    date: date


async def _resolve_scope(
    db: AsyncSession,
    service_id: int,
    equipe_ids: list[int] | None,
    date_debut: date,
    date_fin: date,
) -> tuple[list[int], set[int]]:
    """Valide le service et les équipes et retourne (team_ids_du_service, scope_user_ids)."""
    service = await db.get(Service, service_id)
    if service is None:
        raise AppError(404, "Service introuvable", "NOT_FOUND", field="service_id")

    if date_fin < date_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    if (date_fin - date_debut).days > _MAX_GENERATE_DAYS:
        raise AppError(
            422,
            f"La période de génération base vie ne peut pas dépasser {_MAX_GENERATE_DAYS} jours",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    if equipe_ids is not None:
        deduped = list(dict.fromkeys(equipe_ids))
        if not deduped:
            raise AppError(
                422,
                "Veuillez sélectionner au moins une équipe",
                "VALIDATION_ERROR",
                field="equipe_ids",
            )
        team_rows = (
            await db.execute(
                select(Team.id, Departement.service_id)
                .join(Departement, Team.departement_id == Departement.id)
                .where(Team.id.in_(deduped))
            )
        ).all()
        found_map = {tid: svc_id for tid, svc_id in team_rows}
        missing = [tid for tid in deduped if tid not in found_map]
        if missing:
            raise AppError(
                404,
                f"Équipe introuvable : {missing}",
                "NOT_FOUND",
                field="equipe_ids",
            )
        wrong_service = [tid for tid in deduped if found_map[tid] != service_id]
        if wrong_service:
            raise AppError(
                422,
                "Une ou plusieurs équipes n'appartiennent pas au service sélectionné",
                "TEAM_SERVICE_MISMATCH",
                field="equipe_ids",
            )
        scope_team_ids = deduped
    else:
        scope_team_ids = list(
            (
                await db.execute(
                    select(Team.id)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(Departement.service_id == service_id)
                )
            )
            .scalars()
            .all()
        )

    window_end = date_fin + timedelta(days=1)
    scope_user_ids: set[int] = set()
    if equipe_ids is None:
        svc_users = (
            await db.execute(
                select(User.id).where(
                    User.service_id == service_id,
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).scalars().all()
        scope_user_ids.update(svc_users)

    if scope_team_ids:
        team_users = (
            await db.execute(
                select(User.id).where(
                    User.equipe_id.in_(scope_team_ids),
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).scalars().all()
        scope_user_ids.update(team_users)

        aff_poste_users = (
            await db.execute(
                select(AffectationAgentPoste.user_id)
                .join(User, AffectationAgentPoste.user_id == User.id)
                .where(
                    AffectationAgentPoste.equipe_id.in_(scope_team_ids),
                    AffectationAgentPoste.date_debut <= window_end,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= date_debut,
                    ),
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).scalars().all()
        scope_user_ids.update(aff_poste_users)

        assign_users = (
            await db.execute(
                select(Assignment.user_id)
                .join(User, Assignment.user_id == User.id)
                .where(
                    Assignment.equipe_id.in_(scope_team_ids),
                    Assignment.date >= date_debut,
                    Assignment.date <= window_end,
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).scalars().all()
        scope_user_ids.update(assign_users)

    return scope_team_ids, scope_user_ids


async def generate_mises_a_blanc(
    db: AsyncSession,
    current_user: User,
    *,
    service_id: int,
    date_debut: date,
    date_fin: date,
    equipe_ids: list[int] | None = None,
    conserver_modifications: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Génère (ou simule avec dry_run=True) les mises à blanc de chambres sur [date_debut, date_fin].

    Règles métier :
    - Pour chaque M ∈ [date_debut, date_fin] et A = M + 1j :
      si A ∈ worked_days[user_id] et M ∉ worked_days[user_id],
      l'agent arrive sur site le jour A -> nettoyage de sa chambre la veille M.
    - La chambre est résolue via l'AffectationAgentChambre active au jour d'arrivée A
      (chambre active du service_id). Sinon `skipped_no_chambre += 1`.
    - `total_targeted` compte chaque veille d'arrivée attendue dans [date_debut, date_fin].
    """
    _ = current_user  # RBAC vérifié en amont par le routeur
    _scope_team_ids, scope_user_ids = await _resolve_scope(
        db,
        service_id=service_id,
        equipe_ids=equipe_ids,
        date_debut=date_debut,
        date_fin=date_fin,
    )

    arrival_start = date_debut + timedelta(days=1)
    arrival_end = date_fin + timedelta(days=1)

    worked_days: dict[int, set[date]] = {}
    if scope_user_ids:
        assign_rows = (
            await db.execute(
                select(Assignment.user_id, Assignment.date)
                .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
                .join(User, Assignment.user_id == User.id)
                .where(
                    Assignment.user_id.in_(scope_user_ids),
                    Assignment.date >= date_debut,
                    Assignment.date <= arrival_end,
                    Assignment.statut.notin_(
                        [AssignmentStatut.annule, AssignmentStatut.absent]
                    ),
                    ShiftType.categorie == "travail",
                    ShiftType.est_heure_repos.is_(False),
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).all()
        for uid, assign_date in assign_rows:
            worked_days.setdefault(uid, set()).add(assign_date)

    # Identifie les (user_id, M, A) où A ∈ [date_debut+1j, date_fin+1j] est travaillé et M = A-1j ne l'est pas
    arrivals_by_user: dict[int, list[tuple[date, date]]] = {}
    for uid in sorted(worked_days.keys()):
        u_days = worked_days[uid]
        for arrival_day in sorted(
            d for d in u_days if arrival_start <= d <= arrival_end
        ):
            eve_day = arrival_day - timedelta(days=1)
            if eve_day not in u_days:
                arrivals_by_user.setdefault(uid, []).append((eve_day, arrival_day))

    arriving_user_ids = list(arrivals_by_user.keys())
    affs_by_user: dict[int, list[AffectationAgentChambre]] = {}
    if arriving_user_ids:
        aff_rows = (
            await db.execute(
                select(AffectationAgentChambre)
                .join(Chambre, AffectationAgentChambre.chambre_id == Chambre.id)
                .where(
                    AffectationAgentChambre.user_id.in_(arriving_user_ids),
                    Chambre.service_id == service_id,
                    Chambre.actif.is_(True),
                    AffectationAgentChambre.date_debut <= arrival_end,
                    or_(
                        AffectationAgentChambre.date_fin.is_(None),
                        AffectationAgentChambre.date_fin >= arrival_start,
                    ),
                )
                .order_by(
                    AffectationAgentChambre.date_debut.asc(),
                    AffectationAgentChambre.id.asc(),
                )
            )
        ).scalars().all()
        for aff in aff_rows:
            affs_by_user.setdefault(aff.user_id, []).append(aff)

    total_targeted = 0
    skipped_no_chambre = 0
    targets: dict[MiseABlancKey, _TargetMiseABlanc] = {}

    for uid in arriving_user_ids:
        u_affs = affs_by_user.get(uid, [])
        for eve_day, arrival_day in arrivals_by_user[uid]:
            total_targeted += 1
            active_chambre_id: int | None = None
            for aff in u_affs:
                if aff.date_debut <= arrival_day and (
                    aff.date_fin is None or aff.date_fin >= arrival_day
                ):
                    active_chambre_id = aff.chambre_id
                    break
            if active_chambre_id is None:
                skipped_no_chambre += 1
                continue
            targets[(active_chambre_id, eve_day)] = _TargetMiseABlanc(
                chambre_id=active_chambre_id,
                service_id=service_id,
                user_id=uid,
                date=eve_day,
            )

    # Chargement des mises à blanc existantes sur [date_debut, date_fin] dans le périmètre
    existing_by_key: dict[MiseABlancKey, MiseABlanc] = {}
    if equipe_ids is None or scope_user_ids or targets:
        existing_stmt = select(MiseABlanc).where(
            MiseABlanc.service_id == service_id,
            MiseABlanc.date >= date_debut,
            MiseABlanc.date <= date_fin,
        )
        if equipe_ids is not None:
            scope_filters = []
            if scope_user_ids:
                scope_filters.append(MiseABlanc.user_id.in_(scope_user_ids))
            if targets:
                scope_filters.append(
                    tuple_(MiseABlanc.chambre_id, MiseABlanc.date).in_(
                        list(targets.keys())
                    )
                )
            if scope_filters:
                existing_stmt = existing_stmt.where(or_(*scope_filters))
        existing_rows = (await db.execute(existing_stmt)).scalars().all()
        for existing in existing_rows:
            existing_by_key[(existing.chambre_id, existing.date)] = existing

    to_create = 0
    to_update = 0
    to_delete = 0
    preserved = 0
    delete_objs: list[MiseABlanc] = []
    create_objs: list[MiseABlanc] = []
    has_updates = False

    for key, existing in existing_by_key.items():
        if existing.is_manual and conserver_modifications:
            preserved += 1
            continue

        target = targets.get(key)
        if target is not None:
            changed = (
                existing.user_id != target.user_id
                or existing.is_manual is not False
                or existing.statut != MiseABlancStatut.planifie
            )
            if changed:
                to_update += 1
                if not dry_run:
                    existing.user_id = target.user_id
                    existing.statut = MiseABlancStatut.planifie
                    existing.is_manual = False
                    existing.commentaire = None
                    has_updates = True
        else:
            to_delete += 1
            if not dry_run:
                delete_objs.append(existing)

    for key, target in targets.items():
        if key in existing_by_key:
            continue
        to_create += 1
        if not dry_run:
            create_objs.append(
                MiseABlanc(
                    chambre_id=target.chambre_id,
                    service_id=target.service_id,
                    user_id=target.user_id,
                    date=target.date,
                    statut=MiseABlancStatut.planifie,
                    is_manual=False,
                )
            )

    if not dry_run and (delete_objs or create_objs or has_updates):
        for obj in delete_objs:
            await db.delete(obj)
        if delete_objs:
            await db.flush()
        if create_objs:
            db.add_all(create_objs)
        await db.commit()

    return {
        "service_id": service_id,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "dry_run": dry_run,
        "to_create": to_create,
        "to_update": to_update,
        "to_delete": to_delete,
        "preserved": preserved,
        "skipped_no_chambre": skipped_no_chambre,
        "total_targeted": total_targeted,
    }
