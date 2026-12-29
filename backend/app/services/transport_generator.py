"""Service de génération automatique des trajets Transport (QUART / hors QUART)."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_arret import AffectationAgentArret
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.arret_navette import ArretNavette
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.plan_roulement import PlanRoulement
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
_MAX_UNMATCHED_SAMPLES = 15
_OFF_SITE_WORK_CODES = ("JTT", "FE", "MI")
_ON_SITE_ASTREINTE_CODES = ("AS", "NS")

TransportKey = tuple[int, date, TypeTransport]


@dataclass(slots=True)
class _SlotWindow:
    start_dt: datetime
    end_dt: datetime
    start_time: time
    end_time: time
    demi_journee: DemiJournee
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
    heure_sur_site: time | None
    display_date: date
    display_demi_journee: DemiJournee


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
        demi_journee=assign.demi_journee,
        assign_id=assign.id,
    )


def _find_active_arret(
    u_affs: list[AffectationAgentArret],
    target_day: date,
    fallback_day: date | None = None,
) -> int | None:
    for aff in u_affs:
        if aff.date_debut <= target_day and (
            aff.date_fin is None or aff.date_fin >= target_day
        ):
            return aff.arret_navette_id
    if fallback_day is not None and fallback_day != target_day:
        for aff in u_affs:
            if aff.date_debut <= fallback_day and (
                aff.date_fin is None or aff.date_fin >= fallback_day
            ):
                return aff.arret_navette_id
    return None


def _is_user_quart_on_day(
    plan_ranges: list[tuple[date, date | None, bool]],
    day: date,
) -> bool:
    matches = [
        est_quart
        for debut, fin, est_quart in plan_ranges
        if debut <= day and (fin is None or fin >= day)
    ]
    if not matches:
        return True
    return any(matches)


async def generate_transports(
    db: AsyncSession,
    current_user: User | None = None,
    *,
    service_id: int,
    date_debut: date,
    date_fin: date,
    equipe_ids: list[int] | None = None,
    conserver_modifications: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Génère (ou simule avec dry_run=True) les trajets aller/retour sur [date_debut, date_fin].

    Règles métier :
    - Un créneau compte comme présence sur site ssi :
      - `statut` hors `annule`/`absent`, hors `POSTE_VACANT`, et
      - (`categorie == 'travail'`, `est_heure_repos = false`, code hors `JTT`/`FE`/`MI`)
        OU code dans `AS`/`NS`.
      (`AD` est à domicile et compte donc hors site.)
    - Plans `QUART` (`est_quart=True`, ou repli si aucun plan rattaché) :
      - Aller le 1er jour de la série (`J-1` hors site) à l'heure de début du 1er créneau.
      - Retour à la fin de la série (`J+1` hors site) à la date/heure réelle de fin
        du dernier créneau (ex. `J+1 07:00` après une nuit), ancré visuellement sur `J`.
    - Plans hors `QUART` (`est_quart=False`) :
      - Aller si `J-1` hors site, OU si la nuit de `J-1` est hors site et début = `07:45`.
      - Retour si `J+1` hors site, OU si la nuit de `J` est hors site et la fin en journée
        (`07:01`–`18:59`) correspond à une `heure_sur_site` de trajet `vers_domicile`.
    - Relais partagés :
      - `vers_centrale` : priorité aux trajets fille (ex. `KOUTIO-PE` à `MACDO Koutio`).
      - `vers_domicile` : priorité aux trajets parent (ex. `PE-KOUTIO` à `MACDO Koutio`).
    - Mode strict quand le service dispose de trajets avec `TrajetHoraire` :
      si aucune `heure_sur_site` ne correspond, ne pas créer de `Transport`, incrémenter
      `skipped_no_trajet` et consigner dans `unmatched_samples`.
    """
    _ = current_user  # RBAC vérifié en amont par le routeur
    _scope_team_ids, scope_user_ids = await _resolve_scope(
        db,
        service_id=service_id,
        equipe_ids=equipe_ids,
        date_debut=date_debut,
        date_fin=date_fin,
    )

    window_start = date_debut - timedelta(days=2)
    window_end = date_fin + timedelta(days=2)

    worked_days: dict[int, set[date]] = {}
    slots_by_user_day: dict[tuple[int, date], list[_SlotWindow]] = {}
    user_labels: dict[int, str] = {}

    if scope_user_ids:
        assign_rows = (
            await db.execute(
                select(Assignment, PlanRoulementJournalier, User)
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
                    User.is_vacant_placeholder.is_(False),
                    or_(
                        and_(
                            ShiftType.categorie == "travail",
                            ShiftType.est_heure_repos.is_(False),
                            func.upper(ShiftType.code).notin_(_OFF_SITE_WORK_CODES),
                        ),
                        func.upper(ShiftType.code).in_(_ON_SITE_ASTREINTE_CODES),
                    ),
                )
            )
        ).all()

        for assign, plan_j, user_obj in assign_rows:
            worked_days.setdefault(assign.user_id, set()).add(assign.date)
            slots_by_user_day.setdefault(
                (assign.user_id, assign.date), []
            ).append(_resolve_slot_times(assign, plan_j))
            user_labels.setdefault(
                user_obj.id,
                f"{user_obj.prenom} {user_obj.nom}".strip() or user_obj.matricule,
            )

    trigger_window_start = date_debut - timedelta(days=1)
    worked_user_ids = [
        uid
        for uid, days in worked_days.items()
        if any(trigger_window_start <= d <= date_fin for d in days)
    ]

    affs_by_user: dict[int, list[AffectationAgentArret]] = {}
    arret_nom_by_id: dict[int, str] = {}
    plan_ranges_by_user: dict[int, list[tuple[date, date | None, bool]]] = {}
    exact_match: dict[tuple[DirectionTrajet, int, tuple[int, int]], tuple[int, time]] = {}
    legacy_by_dir_arret: dict[tuple[DirectionTrajet, int], Trajet] = {}
    has_scheduled_trajets = False

    if worked_user_ids:
        aff_rows = (
            await db.execute(
                select(AffectationAgentArret, ArretNavette.nom)
                .join(
                    ArretNavette,
                    AffectationAgentArret.arret_navette_id == ArretNavette.id,
                )
                .where(
                    AffectationAgentArret.user_id.in_(worked_user_ids),
                    ArretNavette.service_id == service_id,
                    ArretNavette.actif.is_(True),
                    AffectationAgentArret.date_debut <= window_end,
                    or_(
                        AffectationAgentArret.date_fin.is_(None),
                        AffectationAgentArret.date_fin >= window_start,
                    ),
                )
                .order_by(
                    AffectationAgentArret.date_debut.asc(),
                    AffectationAgentArret.id.asc(),
                )
            )
        ).all()
        for aff, arret_nom in aff_rows:
            affs_by_user.setdefault(aff.user_id, []).append(aff)
            arret_nom_by_id[aff.arret_navette_id] = arret_nom

        # Résolution des périodes de plans de roulement (est_quart) par agent
        plan_rows = (
            await db.execute(
                select(
                    AffectationAgentPoste.user_id,
                    AffectationAgentPoste.date_debut,
                    AffectationAgentPoste.date_fin,
                    AffectationPlanPoste.date_debut,
                    AffectationPlanPoste.date_fin,
                    PlanRoulement.est_quart,
                )
                .join(
                    AffectationPlanPoste,
                    AffectationAgentPoste.equipe_poste_id
                    == AffectationPlanPoste.equipe_poste_id,
                )
                .join(
                    PlanRoulement,
                    AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
                )
                .where(
                    AffectationAgentPoste.user_id.in_(worked_user_ids),
                    PlanRoulement.service_id == service_id,
                    AffectationAgentPoste.date_debut <= window_end,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= window_start,
                    ),
                    AffectationPlanPoste.date_debut <= window_end,
                    or_(
                        AffectationPlanPoste.date_fin.is_(None),
                        AffectationPlanPoste.date_fin >= window_start,
                    ),
                )
            )
        ).all()
        for uid, ap_deb, ap_fin, pp_deb, pp_fin, est_quart in plan_rows:
            eff_deb = max(ap_deb, pp_deb)
            if ap_fin is None:
                eff_fin = pp_fin
            elif pp_fin is None:
                eff_fin = ap_fin
            else:
                eff_fin = min(ap_fin, pp_fin)
            if eff_fin is not None and eff_fin < eff_deb:
                continue
            plan_ranges_by_user.setdefault(uid, []).append(
                (eff_deb, eff_fin, bool(est_quart))
            )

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

            # Priorité relais partagés :
            # - vers_centrale : trajets fille d'abord (ex. KOUTIO-PE à MACDO Koutio)
            # - vers_domicile : trajets parent d'abord (ex. PE-KOUTIO à MACDO Koutio)
            computed_trajets: list[tuple[Trajet, list[int], list[Any]]] = []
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
                    has_scheduled_trajets = True
                computed_trajets.append((trajet, p_ids, eff_horaires))

            ordered_for_match = sorted(
                computed_trajets,
                key=lambda item: (
                    (0 if item[1] else 1)
                    if item[0].direction == DirectionTrajet.vers_centrale
                    else (0 if not item[1] else 1),
                    item[0].id,
                ),
            )
            for trajet, _p_ids, eff_horaires in ordered_for_match:
                if eff_horaires:
                    for h in eff_horaires:
                        mkey = time_minute_key(h.heure_sur_site)
                        for p in h.passages_arrets:
                            exact_match.setdefault(
                                (trajet.direction, p.arret_navette_id, mkey),
                                (trajet.id, p.heure_passage),
                            )
                else:
                    spec = specs_by_id[trajet.id]
                    for stop in spec.stops:
                        legacy_by_dir_arret.setdefault(
                            (trajet.direction, stop.arret_navette_id), trajet
                        )

    total_targeted = 0
    skipped_no_arret = 0
    skipped_no_trajet = 0
    unmatched_samples: list[str] = []
    targets: dict[TransportKey, _TargetTransport] = {}

    for uid in sorted(worked_user_ids):
        u_days = worked_days[uid]
        u_affs = affs_by_user.get(uid, [])
        u_plan_ranges = plan_ranges_by_user.get(uid, [])
        candidate_days = sorted(
            d for d in u_days if trigger_window_start <= d <= date_fin
        )

        for day in candidate_days:
            day_slots = slots_by_user_day.get((uid, day), [])
            if not day_slots:
                continue
            first_slot = min(day_slots, key=lambda s: (s.start_dt, s.end_dt, s.assign_id))
            last_slot = max(day_slots, key=lambda s: (s.end_dt, s.start_dt, s.assign_id))

            prev_day = day - timedelta(days=1)
            next_day = day + timedelta(days=1)
            prev_day_on_site = prev_day in u_days
            next_day_on_site = next_day in u_days
            prev_night_on_site = any(
                s.demi_journee == DemiJournee.nuit
                for s in slots_by_user_day.get((uid, prev_day), [])
            )
            this_night_on_site = any(
                s.demi_journee == DemiJournee.nuit for s in day_slots
            )
            is_quart = _is_user_quart_on_day(u_plan_ranges, day)

            # Aller (vers_centrale)
            aller_date = day
            aller_time = first_slot.start_time
            if date_debut <= aller_date <= date_fin:
                if is_quart:
                    need_aller = not prev_day_on_site
                else:
                    need_aller = (not prev_day_on_site) or (
                        not prev_night_on_site
                        and time_minute_key(aller_time) == (7, 45)
                    )
                if need_aller:
                    total_targeted += 1
                    active_arret_id = _find_active_arret(u_affs, aller_date)
                    if active_arret_id is None:
                        skipped_no_arret += 1
                    else:
                        matched = exact_match.get(
                            (
                                DirectionTrajet.vers_centrale,
                                active_arret_id,
                                time_minute_key(aller_time),
                            )
                        )
                        if matched is not None:
                            trajet_id, heure = matched
                            targets[(uid, aller_date, TypeTransport.aller)] = (
                                _TargetTransport(
                                    user_id=uid,
                                    service_id=service_id,
                                    date=aller_date,
                                    type=TypeTransport.aller,
                                    arret_navette_id=active_arret_id,
                                    trajet_id=trajet_id,
                                    heure_estimee=heure,
                                    heure_sur_site=aller_time,
                                    display_date=day,
                                    display_demi_journee=first_slot.demi_journee,
                                )
                            )
                        elif has_scheduled_trajets:
                            skipped_no_trajet += 1
                            if len(unmatched_samples) < _MAX_UNMATCHED_SAMPLES:
                                unmatched_samples.append(
                                    f"{aller_date.strftime('%d/%m/%Y')} Aller "
                                    f"{aller_time.strftime('%H:%M')} — "
                                    f"{user_labels.get(uid, f'#{uid}')} "
                                    f"({arret_nom_by_id.get(active_arret_id, '?')})"
                                )
                        else:
                            legacy = legacy_by_dir_arret.get(
                                (DirectionTrajet.vers_centrale, active_arret_id)
                            )
                            trajet_id = legacy.id if legacy is not None else None
                            heure = (
                                legacy.heure_depart
                                if legacy is not None and legacy.heure_depart is not None
                                else aller_time
                            )
                            targets[(uid, aller_date, TypeTransport.aller)] = (
                                _TargetTransport(
                                    user_id=uid,
                                    service_id=service_id,
                                    date=aller_date,
                                    type=TypeTransport.aller,
                                    arret_navette_id=active_arret_id,
                                    trajet_id=trajet_id,
                                    heure_estimee=heure,
                                    heure_sur_site=aller_time,
                                    display_date=day,
                                    display_demi_journee=first_slot.demi_journee,
                                )
                            )

            # Retour (vers_domicile)
            retour_date = last_slot.end_dt.date()
            retour_time = last_slot.end_time
            if date_debut <= retour_date <= date_fin:
                active_arret_id = _find_active_arret(
                    u_affs, retour_date, fallback_day=day
                )
                if is_quart:
                    need_retour = not next_day_on_site
                else:
                    is_daytime_departure = time(7, 1) <= retour_time <= time(18, 59)
                    need_retour = (not next_day_on_site) or (
                        not this_night_on_site
                        and is_daytime_departure
                        and active_arret_id is not None
                        and (
                            DirectionTrajet.vers_domicile,
                            active_arret_id,
                            time_minute_key(retour_time),
                        )
                        in exact_match
                    )
                if need_retour:
                    total_targeted += 1
                    if active_arret_id is None:
                        skipped_no_arret += 1
                    else:
                        matched = exact_match.get(
                            (
                                DirectionTrajet.vers_domicile,
                                active_arret_id,
                                time_minute_key(retour_time),
                            )
                        )
                        if matched is not None:
                            trajet_id, heure = matched
                            targets[(uid, retour_date, TypeTransport.retour)] = (
                                _TargetTransport(
                                    user_id=uid,
                                    service_id=service_id,
                                    date=retour_date,
                                    type=TypeTransport.retour,
                                    arret_navette_id=active_arret_id,
                                    trajet_id=trajet_id,
                                    heure_estimee=heure,
                                    heure_sur_site=retour_time,
                                    display_date=day,
                                    display_demi_journee=last_slot.demi_journee,
                                )
                            )
                        elif has_scheduled_trajets:
                            skipped_no_trajet += 1
                            if len(unmatched_samples) < _MAX_UNMATCHED_SAMPLES:
                                unmatched_samples.append(
                                    f"{retour_date.strftime('%d/%m/%Y')} Retour "
                                    f"{retour_time.strftime('%H:%M')} — "
                                    f"{user_labels.get(uid, f'#{uid}')} "
                                    f"({arret_nom_by_id.get(active_arret_id, '?')})"
                                )
                        else:
                            legacy = legacy_by_dir_arret.get(
                                (DirectionTrajet.vers_domicile, active_arret_id)
                            )
                            trajet_id = legacy.id if legacy is not None else None
                            heure = (
                                legacy.heure_depart
                                if legacy is not None and legacy.heure_depart is not None
                                else retour_time
                            )
                            targets[(uid, retour_date, TypeTransport.retour)] = (
                                _TargetTransport(
                                    user_id=uid,
                                    service_id=service_id,
                                    date=retour_date,
                                    type=TypeTransport.retour,
                                    arret_navette_id=active_arret_id,
                                    trajet_id=trajet_id,
                                    heure_estimee=heure,
                                    heure_sur_site=retour_time,
                                    display_date=day,
                                    display_demi_journee=last_slot.demi_journee,
                                )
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
                or existing.heure_sur_site != target.heure_sur_site
                or existing.display_date != target.display_date
                or existing.display_demi_journee != target.display_demi_journee
                or existing.is_manual is not False
                or existing.statut != TransportStatut.planifie
            )
            if changed:
                to_update += 1
                if not dry_run:
                    existing.arret_navette_id = target.arret_navette_id
                    existing.trajet_id = target.trajet_id
                    existing.heure_estimee = target.heure_estimee
                    existing.heure_sur_site = target.heure_sur_site
                    existing.display_date = target.display_date
                    existing.display_demi_journee = target.display_demi_journee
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
                    heure_sur_site=target.heure_sur_site,
                    display_date=target.display_date,
                    display_demi_journee=target.display_demi_journee,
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
        "skipped_no_trajet": skipped_no_trajet,
        "unmatched_samples": unmatched_samples,
        "total_targeted": total_targeted,
    }
