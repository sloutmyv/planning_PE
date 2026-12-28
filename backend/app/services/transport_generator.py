"""Service de génération automatique des trajets Transport (Bloc 6.2)."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.trajet import (
    DirectionTrajet,
    Trajet,
    TrajetArret,
    TrajetHoraire,
    TrajetParent,
)
from app.models.transport import Transport, TransportStatut, TypeTransport
from app.models.user import User
from app.services.planning_rules import shift_interval
from app.services.trajet_schedule import (
    TrajetScheduleInput,
    build_horaire_specs,
    build_stop_specs,
    compute_trajet_schedule,
    time_minute_key,
)

_MAX_GENERATE_DAYS = 366

TransportKey = tuple[int, date, TypeTransport]


@dataclass(slots=True)
class _SlotWindow:
    start_dt: datetime
    end_dt: datetime
    start_time: time
    end_time: time
    assign_id: int


@dataclass(slots=True)
class _TargetTransport:
    user_id: int
    service_id: int
    date: date
    type: TypeTransport
    arret_navette_id: int
    trajet_id: int | None
    heure_estimee: time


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
            f"La période de génération transport ne peut pas dépasser {_MAX_GENERATE_DAYS} jours",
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
                    AffectationAgentPoste.date_debut <= date_fin,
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
                    Assignment.date <= date_fin,
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).scalars().all()
        scope_user_ids.update(assign_users)

    return scope_team_ids, scope_user_ids


def _resolve_slot_times(
    assign: Assignment,
    plan_j: PlanRoulementJournalier | None,
) -> _SlotWindow:
    default_start = (
        time(7, 0) if assign.demi_journee == DemiJournee.jour else time(19, 0)
    )
    default_end = (
        time(19, 0) if assign.demi_journee == DemiJournee.jour else time(7, 0)
    )
    start_t = (
        assign.heure_debut
        if assign.heure_debut is not None
        else (plan_j.heure_debut if plan_j is not None else default_start)
    )
    end_t = (
        assign.heure_fin
        if assign.heure_fin is not None
        else (plan_j.heure_fin if plan_j is not None else default_end)
    )
    start_dt, end_dt = shift_interval(
        assign.date, assign.demi_journee, start_t, end_t
    )
    return _SlotWindow(
        start_dt=start_dt,
        end_dt=end_dt,
        start_time=start_t,
        end_time=end_t,
        assign_id=assign.id,
    )


async def generate_transports(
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
    """Génère (ou simule avec dry_run=True) les trajets aller/retour des agents sur [date_debut, date_fin].

    Règles métier :
    - Un jour J travaillé génère un trajet `aller` ssi J-1 n'est pas travaillé.
    - Un jour J travaillé génère un trajet `retour` ssi J+1 n'est pas travaillé.
    - `total_targeted` compte chaque trajet (`aller` ou `retour`) attendu par les règles
      sur [date_debut, date_fin].
    - `skipped_no_arret` compte chaque trajet attendu (`aller` ou `retour`) ignoré faute
      d'affectation active à un `ArretNavette` actif du service à la date J.
    """
    _ = current_user  # RBAC vérifié en amont par le routeur
    _scope_team_ids, scope_user_ids = await _resolve_scope(
        db,
        service_id=service_id,
        equipe_ids=equipe_ids,
        date_debut=date_debut,
        date_fin=date_fin,
    )

    window_start = date_debut - timedelta(days=1)
    window_end = date_fin + timedelta(days=1)

    worked_days: dict[int, set[date]] = {}
    slots_by_user_day: dict[tuple[int, date], list[_SlotWindow]] = {}

    if scope_user_ids:
        assign_rows = (
            await db.execute(
                select(Assignment, PlanRoulementJournalier)
                .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
                .join(User, Assignment.user_id == User.id)
                .outerjoin(
                    PlanRoulementJournalier,
                    Assignment.plan_journalier_id == PlanRoulementJournalier.id,
                )
                .where(
                    Assignment.user_id.in_(scope_user_ids),
                    Assignment.date >= window_start,
                    Assignment.date <= window_end,
                    Assignment.statut.notin_(
                        [AssignmentStatut.annule, AssignmentStatut.absent]
                    ),
                    ShiftType.categorie == "travail",
                    ShiftType.est_heure_repos.is_(False),
                    User.is_vacant_placeholder.is_(False),
                )
            )
        ).all()

        for assign, plan_j in assign_rows:
            worked_days.setdefault(assign.user_id, set()).add(assign.date)
            if date_debut <= assign.date <= date_fin:
                slots_by_user_day.setdefault(
                    (assign.user_id, assign.date), []
                ).append(_resolve_slot_times(assign, plan_j))

    worked_user_ids = [
        uid
        for uid, days in worked_days.items()
        if any(date_debut <= d <= date_fin for d in days)
    ]

    affs_by_user: dict[int, list[AffectationAgentArret]] = {}
    exact_match: dict[tuple[DirectionTrajet, int, tuple[int, int]], tuple[int, time]] = {}
    legacy_by_dir_arret: dict[tuple[DirectionTrajet, int], Trajet] = {}

    if worked_user_ids:
        aff_rows = (
            await db.execute(
                select(AffectationAgentArret)
                .join(
                    ArretNavette,
                    AffectationAgentArret.arret_navette_id == ArretNavette.id,
                )
                .where(
                    AffectationAgentArret.user_id.in_(worked_user_ids),
                    ArretNavette.service_id == service_id,
                    ArretNavette.actif.is_(True),
                    AffectationAgentArret.date_debut <= date_fin,
                    or_(
                        AffectationAgentArret.date_fin.is_(None),
                        AffectationAgentArret.date_fin >= date_debut,
                    ),
                )
                .order_by(
                    AffectationAgentArret.date_debut.asc(),
                    AffectationAgentArret.id.asc(),
                )
            )
        ).scalars().all()
        for aff in aff_rows:
            affs_by_user.setdefault(aff.user_id, []).append(aff)

        trajets = (
            await db.execute(
                select(Trajet)
                .where(
                    Trajet.service_id == service_id,
                    Trajet.actif.is_(True),
                )
                .order_by(Trajet.id.asc())
            )
        ).scalars().all()

        if trajets:
            active_ids = {t.id for t in trajets}
            tp_rows = (
                await db.execute(
                    select(TrajetParent.enfant_trajet_id, TrajetParent.parent_trajet_id)
                    .where(TrajetParent.enfant_trajet_id.in_(active_ids))
                    .order_by(TrajetParent.id.asc())
                )
            ).all()
            parent_ids_by_enfant: dict[int, list[int]] = {}
            for eid, pid in tp_rows:
                bucket = parent_ids_by_enfant.setdefault(eid, [])
                if pid not in bucket:
                    bucket.append(pid)
            for t in trajets:
                if t.id not in parent_ids_by_enfant and t.parent_trajet_id is not None:
                    parent_ids_by_enfant[t.id] = [t.parent_trajet_id]

            parent_ids: set[int] = set()
            for pid_list in parent_ids_by_enfant.values():
                parent_ids.update(pid_list)

            all_ids = active_ids | parent_ids
            parents_by_id: dict[int, Trajet] = {
                t.id: t for t in trajets if t.id in parent_ids
            }
            missing_parent_ids = parent_ids - active_ids
            if missing_parent_ids:
                extra_parents = (
                    await db.execute(
                        select(Trajet).where(Trajet.id.in_(missing_parent_ids))
                    )
                ).scalars().all()
                for p in extra_parents:
                    parents_by_id[p.id] = p

            ta_rows = (
                await db.execute(
                    select(TrajetArret)
                    .where(TrajetArret.trajet_id.in_(all_ids))
                    .order_by(
                        TrajetArret.trajet_id.asc(),
                        TrajetArret.ordre.asc(),
                        TrajetArret.id.asc(),
                    )
                )
            ).scalars().all()
            ta_by_trajet: dict[int, list[TrajetArret]] = {}
            for ta in ta_rows:
                ta_by_trajet.setdefault(ta.trajet_id, []).append(ta)

            th_rows = (
                await db.execute(
                    select(TrajetHoraire)
                    .where(TrajetHoraire.trajet_id.in_(all_ids))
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

            arret_ids: set[int] = {ta.arret_navette_id for ta in ta_rows}
            for t in trajets:
                arret_ids.update(t.arrets_ordonnes or [])
            for p in parents_by_id.values():
                arret_ids.update(p.arrets_ordonnes or [])

            arrets_by_id: dict[int, ArretNavette] = {}
            if arret_ids:
                arrets = (
                    await db.execute(
                        select(ArretNavette).where(ArretNavette.id.in_(arret_ids))
                    )
                ).scalars().all()
                arrets_by_id = {a.id: a for a in arrets}

            def _build_spec(trajet_obj: Trajet) -> TrajetScheduleInput:
                return TrajetScheduleInput(
                    direction=trajet_obj.direction,
                    temps_vers_service_minutes=int(
                        trajet_obj.temps_vers_service_minutes or 0
                    ),
                    stops=build_stop_specs(
                        trajet_obj, arrets_by_id, ta_by_trajet.get(trajet_obj.id)
                    ),
                    horaires=build_horaire_specs(th_by_trajet.get(trajet_obj.id)),
                )

            specs_by_id: dict[int, TrajetScheduleInput] = {}
            for t in trajets:
                specs_by_id[t.id] = _build_spec(t)
            for pid, p_obj in parents_by_id.items():
                specs_by_id.setdefault(pid, _build_spec(p_obj))

            for trajet in trajets:
                spec = specs_by_id[trajet.id]
                p_ids = parent_ids_by_enfant.get(trajet.id, [])
                parent_specs = [
                    specs_by_id[pid] for pid in p_ids if pid in specs_by_id
                ]
                _duree, _own, eff_horaires = compute_trajet_schedule(
                    spec, parent_specs=parent_specs
                )
                if eff_horaires:
                    # Correspondance exacte uniquement (A4) : ne pas inscrire dans le fallback legacy.
                    for h in eff_horaires:
                        mkey = time_minute_key(h.heure_sur_site)
                        for p in h.passages_arrets:
                            exact_match.setdefault(
                                (trajet.direction, p.arret_navette_id, mkey),
                                (trajet.id, p.heure_passage),
                            )
                else:
                    for stop in spec.stops:
                        legacy_by_dir_arret.setdefault(
                            (trajet.direction, stop.arret_navette_id), trajet
                        )

    total_targeted = 0
    skipped_no_arret = 0
    targets: dict[TransportKey, _TargetTransport] = {}

    for uid in sorted(worked_user_ids):
        u_days = worked_days[uid]
        u_affs = affs_by_user.get(uid, [])
        in_range_days = sorted(d for d in u_days if date_debut <= d <= date_fin)
        for day in in_range_days:
            need_aller = (day - timedelta(days=1)) not in u_days
            need_retour = (day + timedelta(days=1)) not in u_days
            if not need_aller and not need_retour:
                continue

            active_arret_id: int | None = None
            for aff in u_affs:
                if aff.date_debut <= day and (
                    aff.date_fin is None or aff.date_fin >= day
                ):
                    active_arret_id = aff.arret_navette_id
                    break

            day_slots = slots_by_user_day.get((uid, day), [])
            day_slots.sort(key=lambda s: (s.start_dt, s.end_dt, s.assign_id))

            if need_aller:
                total_targeted += 1
                if active_arret_id is None:
                    skipped_no_arret += 1
                else:
                    slot_time = day_slots[0].start_time
                    matched = exact_match.get(
                        (
                            DirectionTrajet.vers_centrale,
                            active_arret_id,
                            time_minute_key(slot_time),
                        )
                    )
                    if matched is not None:
                        trajet_id, heure = matched
                    else:
                        legacy = legacy_by_dir_arret.get(
                            (DirectionTrajet.vers_centrale, active_arret_id)
                        )
                        trajet_id = legacy.id if legacy is not None else None
                        heure = (
                            legacy.heure_depart
                            if legacy is not None and legacy.heure_depart is not None
                            else slot_time
                        )
                    targets[(uid, day, TypeTransport.aller)] = _TargetTransport(
                        user_id=uid,
                        service_id=service_id,
                        date=day,
                        type=TypeTransport.aller,
                        arret_navette_id=active_arret_id,
                        trajet_id=trajet_id,
                        heure_estimee=heure,
                    )

            if need_retour:
                total_targeted += 1
                if active_arret_id is None:
                    skipped_no_arret += 1
                else:
                    slot_time = day_slots[-1].end_time
                    matched = exact_match.get(
                        (
                            DirectionTrajet.vers_domicile,
                            active_arret_id,
                            time_minute_key(slot_time),
                        )
                    )
                    if matched is not None:
                        trajet_id, heure = matched
                    else:
                        legacy = legacy_by_dir_arret.get(
                            (DirectionTrajet.vers_domicile, active_arret_id)
                        )
                        trajet_id = legacy.id if legacy is not None else None
                        heure = (
                            legacy.heure_depart
                            if legacy is not None and legacy.heure_depart is not None
                            else slot_time
                        )
                    targets[(uid, day, TypeTransport.retour)] = _TargetTransport(
                        user_id=uid,
                        service_id=service_id,
                        date=day,
                        type=TypeTransport.retour,
                        arret_navette_id=active_arret_id,
                        trajet_id=trajet_id,
                        heure_estimee=heure,
                    )

    # Chargement des transports existants sur [date_debut, date_fin] dans le périmètre
    existing_by_key: dict[TransportKey, Transport] = {}
    if equipe_ids is None or scope_user_ids:
        existing_stmt = select(Transport).where(
            Transport.service_id == service_id,
            Transport.date >= date_debut,
            Transport.date <= date_fin,
        )
        if equipe_ids is not None:
            existing_stmt = existing_stmt.where(Transport.user_id.in_(scope_user_ids))
        existing_rows = (await db.execute(existing_stmt)).scalars().all()
        for existing in existing_rows:
            existing_by_key[(existing.user_id, existing.date, existing.type)] = existing

    other_service_keys: set[TransportKey] = set()
    if targets:
        target_user_ids = {t.user_id for t in targets.values()}
        other_rows = (
            await db.execute(
                select(Transport.user_id, Transport.date, Transport.type).where(
                    Transport.user_id.in_(target_user_ids),
                    Transport.service_id != service_id,
                    Transport.date >= date_debut,
                    Transport.date <= date_fin,
                )
            )
        ).all()
        other_service_keys = {(uid, d, t) for uid, d, t in other_rows}

    to_create = 0
    to_update = 0
    to_delete = 0
    preserved = 0
    delete_objs: list[Transport] = []
    create_objs: list[Transport] = []
    has_updates = False

    for key, existing in existing_by_key.items():
        if existing.is_manual and conserver_modifications:
            preserved += 1
            continue

        target = targets.get(key)
        if target is not None:
            changed = (
                existing.arret_navette_id != target.arret_navette_id
                or existing.trajet_id != target.trajet_id
                or existing.heure_estimee != target.heure_estimee
                or existing.is_manual is not False
                or existing.statut != TransportStatut.planifie
            )
            if changed:
                to_update += 1
                if not dry_run:
                    existing.arret_navette_id = target.arret_navette_id
                    existing.trajet_id = target.trajet_id
                    existing.heure_estimee = target.heure_estimee
                    existing.statut = TransportStatut.planifie
                    existing.is_manual = False
                    existing.commentaire = None
                    has_updates = True
        else:
            to_delete += 1
            if not dry_run:
                delete_objs.append(existing)

    for key, target in targets.items():
        if key in existing_by_key or key in other_service_keys:
            continue
        to_create += 1
        if not dry_run:
            create_objs.append(
                Transport(
                    user_id=target.user_id,
                    service_id=target.service_id,
                    date=target.date,
                    type=target.type,
                    arret_navette_id=target.arret_navette_id,
                    trajet_id=target.trajet_id,
                    statut=TransportStatut.planifie,
                    heure_estimee=target.heure_estimee,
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
        "skipped_no_arret": skipped_no_arret,
        "total_targeted": total_targeted,
    }
