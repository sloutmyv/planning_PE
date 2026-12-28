"""Service de calcul des compteurs d'heures (Blocs 5.1 et 5.4)."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.assignment import Assignment, AssignmentStatut
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User, UserRole
from app.services.holiday_sync import is_holiday_for_date
from app.services.planning_generator import (
    _index_plan_sequence,
    compute_cycle_week_and_day,
)
from app.services.planning_rules import shift_interval
from app.services.time_utils import (
    _plan_pause_interval_for_anchor,
    compute_assignment_work_and_pause_minutes,
)

_MAX_PERIODE_DAYS = 366


def _minutes_to_hours(minutes: int) -> float:
    return round(minutes / 60, 2)


def _empty_suivi_response(start_date: date, end_date: date) -> dict[str, Any]:
    return {
        "periode": {"start": start_date, "end": end_date},
        "agents": [],
        "par_equipe": [],
        "par_type_horaire": [],
        "totaux": {
            "nb_agents": 0,
            "heures_travaillees": 0.0,
            "heures_repos": 0.0,
            "heures_astreinte": 0.0,
            "total_heures": 0.0,
        },
    }


def _build_expected_work_segments(
    day: date,
    pj: PlanRoulementJournalier,
) -> list[tuple[datetime, datetime]]:
    """Construit les sous-intervalles travaillés (hors pause) d'un roulement journalier ancré sur `day`."""
    plan_start = datetime.combine(day, pj.heure_debut)
    plan_end_day = day + timedelta(days=1) if pj.heure_fin <= pj.heure_debut else day
    plan_end = datetime.combine(plan_end_day, pj.heure_fin)
    if plan_end <= plan_start:
        return []

    if pj.pause_debut is not None and pj.pause_fin is not None:
        _ps, _pe, p_start, p_end = _plan_pause_interval_for_anchor(day, pj)
        if p_end <= plan_start or p_start >= plan_end:
            return [(plan_start, plan_end)]
        segments: list[tuple[datetime, datetime]] = []
        if plan_start < p_start:
            segments.append((plan_start, min(plan_end, p_start)))
        if p_end < plan_end:
            segments.append((max(plan_start, p_end), plan_end))
        return [(seg_start, seg_end) for seg_start, seg_end in segments if seg_start < seg_end]

    return [(plan_start, plan_end)]


async def _load_expected_working_schedule(
    db: AsyncSession,
    user_ids: set[int] | list[int],
    start_date: date,
    end_date: date,
) -> tuple[
    dict[int, set[date]],
    dict[tuple[int, date], list[tuple[date, int, list[tuple[datetime, datetime]]]]],
]:
    """Charge en batch les créneaux travaillés attendus selon les plans de roulement des agents."""
    target_user_ids = list(dict.fromkeys(user_ids))
    if not target_user_ids:
        return {}, {}

    win_start = start_date - timedelta(days=1)
    win_end = end_date + timedelta(days=1)

    date_depart_by_user = dict(
        (
            await db.execute(
                select(User.id, User.date_depart).where(User.id.in_(target_user_ids))
            )
        ).all()
    )

    aff_agent_rows = (
        await db.execute(
            select(AffectationAgentPoste)
            .where(
                AffectationAgentPoste.user_id.in_(target_user_ids),
                AffectationAgentPoste.date_debut <= win_end,
                or_(
                    AffectationAgentPoste.date_fin.is_(None),
                    AffectationAgentPoste.date_fin >= win_start,
                ),
            )
            .order_by(
                AffectationAgentPoste.date_debut.asc(),
                AffectationAgentPoste.id.asc(),
            )
        )
    ).scalars().all()
    if not aff_agent_rows:
        return {}, {}

    affs_by_user: dict[int, list[AffectationAgentPoste]] = defaultdict(list)
    ep_ids: set[int] = set()
    for aff in aff_agent_rows:
        affs_by_user[aff.user_id].append(aff)
        ep_ids.add(aff.equipe_poste_id)

    plan_rows = (
        await db.execute(
            select(AffectationPlanPoste, PlanRoulement)
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .where(
                AffectationPlanPoste.equipe_poste_id.in_(ep_ids),
                AffectationPlanPoste.date_debut <= win_end,
                or_(
                    AffectationPlanPoste.date_fin.is_(None),
                    AffectationPlanPoste.date_fin >= win_start,
                ),
            )
            .order_by(
                AffectationPlanPoste.date_debut.asc(),
                AffectationPlanPoste.id.asc(),
            )
        )
    ).all()

    plans_by_ep: dict[int, list[tuple[AffectationPlanPoste, PlanRoulement]]] = defaultdict(list)
    plan_sequences: dict[int, dict[tuple[int, int], list[int]]] = {}
    referenced_pj_ids: set[int] = set()
    for aff_plan, plan in plan_rows:
        plans_by_ep[aff_plan.equipe_poste_id].append((aff_plan, plan))
        if plan.id not in plan_sequences:
            seq_index = _index_plan_sequence(plan.sequence)
            plan_sequences[plan.id] = seq_index
            for pj_list in seq_index.values():
                referenced_pj_ids.update(pj_list)

    pjs_by_id: dict[int, tuple[PlanRoulementJournalier, ShiftType]] = {}
    if referenced_pj_ids:
        pj_rows = (
            await db.execute(
                select(PlanRoulementJournalier, ShiftType)
                .join(
                    ShiftType,
                    PlanRoulementJournalier.type_horaire_id == ShiftType.id,
                )
                .where(PlanRoulementJournalier.id.in_(referenced_pj_ids))
            )
        ).all()
        for pj, st in pj_rows:
            pjs_by_id[pj.id] = (pj, st)

    ep_meta_rows = (
        await db.execute(
            select(EquipePoste.id, EquipePoste.appliquer_jours_feries, Departement.service_id)
            .join(Team, EquipePoste.equipe_id == Team.id)
            .join(Departement, Team.departement_id == Departement.id)
            .where(EquipePoste.id.in_(ep_ids))
        )
    ).all()
    ep_jf_service: dict[int, tuple[bool, int]] = {
        int(ep_id): (bool(flag), int(svc_id)) for ep_id, flag, svc_id in ep_meta_rows
    }
    jf_service_ids = {svc_id for flag, svc_id in ep_jf_service.values() if flag}
    holidays_by_service: dict[int, list[JourFerie]] = defaultdict(list)
    if jf_service_ids:
        jf_rows = (
            await db.execute(
                select(JourFerie).where(
                    or_(
                        JourFerie.service_id.is_(None),
                        JourFerie.service_id.in_(jf_service_ids),
                    )
                )
            )
        ).scalars().all()
        global_jfs = [jf for jf in jf_rows if jf.service_id is None]
        for svc_id in jf_service_ids:
            holidays_by_service[svc_id] = [
                *global_jfs,
                *(jf for jf in jf_rows if jf.service_id == svc_id),
            ]

    active_plan_days: dict[int, set[date]] = defaultdict(set)
    expected_shifts_by_user_day: dict[
        tuple[int, date], list[tuple[date, int, list[tuple[datetime, datetime]]]]
    ] = defaultdict(list)

    for uid in target_user_ids:
        user_affs = affs_by_user.get(uid)
        if not user_affs:
            continue
        date_depart = date_depart_by_user.get(uid)
        cur_day = win_start
        while cur_day <= win_end:
            if date_depart is not None and cur_day > date_depart:
                cur_day += timedelta(days=1)
                continue

            active_aff: AffectationAgentPoste | None = None
            for aff_agent in user_affs:
                if aff_agent.date_debut <= cur_day and (
                    aff_agent.date_fin is None or aff_agent.date_fin >= cur_day
                ):
                    active_aff = aff_agent
                    break
            if active_aff is None:
                cur_day += timedelta(days=1)
                continue

            ep_id = active_aff.equipe_poste_id
            active_plan_pair: tuple[AffectationPlanPoste, PlanRoulement] | None = None
            for aff_plan, plan in plans_by_ep.get(ep_id, []):
                if aff_plan.date_debut <= cur_day and (
                    aff_plan.date_fin is None or aff_plan.date_fin >= cur_day
                ):
                    active_plan_pair = (aff_plan, plan)
                    break
            if active_plan_pair is None:
                cur_day += timedelta(days=1)
                continue

            active_plan_days[uid].add(cur_day)
            aff_plan, plan = active_plan_pair

            ep_flag, ep_svc_id = ep_jf_service.get(ep_id, (False, -1))
            if ep_flag and is_holiday_for_date(
                cur_day, holidays_by_service.get(ep_svc_id, [])
            ):
                cur_day += timedelta(days=1)
                continue

            semaine, jour_num = compute_cycle_week_and_day(
                aff_plan.date_debut, cur_day, plan.duree_semaines
            )
            pj_ids = plan_sequences.get(plan.id, {}).get((semaine, jour_num), [])
            for pj_id in pj_ids:
                pj_pair = pjs_by_id.get(pj_id)
                if pj_pair is None:
                    continue
                pj, st = pj_pair
                if st.categorie != "travail" or st.est_heure_repos:
                    continue
                work_segments = _build_expected_work_segments(cur_day, pj)
                if work_segments:
                    expected_shifts_by_user_day[(uid, cur_day)].append(
                        (cur_day, pj.id, work_segments)
                    )

            cur_day += timedelta(days=1)

    return active_plan_days, expected_shifts_by_user_day


def _ensure_agent_and_compteur(
    agents_acc: dict[int, dict[str, Any]],
    user: User,
    st: ShiftType,
    team: Team | None,
    dept: Departement | None,
    svc: Service | None,
    global_type_meta: dict[int, ShiftType],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Initialise à la demande les accumulateurs d'un agent et d'un type horaire."""
    acc = agents_acc.get(user.id)
    if acc is None:
        acc = {
            "user": user,
            "service_id": svc.id if svc is not None else user.service_id,
            "service_nom": svc.nom if svc is not None else None,
            "departement_id": dept.id if dept is not None else user.departement_id,
            "departement_nom": dept.nom if dept is not None else None,
            "equipe_id": team.id if team is not None else user.equipe_id,
            "equipe_nom": team.nom if team is not None else None,
            "worked_min": 0,
            "rest_min": 0,
            "astreinte_min": 0,
            "worked_dates": set(),
            "compteurs": {},
        }
        agents_acc[user.id] = acc

    global_type_meta[st.id] = st
    c_acc = acc["compteurs"].get(st.id)
    if c_acc is None:
        c_acc = {
            "st": st,
            "minutes": 0,
            "dates": set(),
            "slot_keys": set(),
        }
        acc["compteurs"][st.id] = c_acc
    return acc, c_acc


def _normalize_user_ids(
    user_id: int | None,
    user_ids: list[int] | None,
) -> list[int] | None:
    """Fusionne et déduplique user_id et user_ids en conservant l'ordre."""
    merged: list[int] = []
    seen: set[int] = set()
    if user_id is not None and user_id not in seen:
        seen.add(user_id)
        merged.append(user_id)
    if user_ids:
        for uid in user_ids:
            if uid not in seen:
                seen.add(uid)
                merged.append(uid)
    return merged or None


async def _resolve_rbac_scope(
    db: AsyncSession,
    current_user: User,
    *,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    user_ids: list[int] | None,
) -> tuple[bool, set[int] | None, int | None]:
    """Vérifie le RBAC sur les filtres et retourne (is_empty, allowed_team_ids, scoped_service_id)."""
    if current_user.role == UserRole.agent:
        raise AppError(
            403,
            "Accès réservé aux managers, cadres et administrateurs",
            "SUIVI_ACCESS_DENIED",
        )

    if current_user.role == UserRole.admin:
        return False, None, None

    if current_user.role == UserRole.cadre:
        if current_user.service_id is None:
            if (
                service_id is not None
                or departement_id is not None
                or equipe_id is not None
                or bool(user_ids)
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                )
            return True, None, None

        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if departement_id is not None:
            dept = await db.get(Departement, departement_id)
            if dept is not None and dept.service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="departement_id",
                )
        if equipe_id is not None:
            team_row = (
                await db.execute(
                    select(Team, Departement)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(Team.id == equipe_id)
                )
            ).one_or_none()
            if team_row is not None and team_row[1].service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="equipe_id",
                )
        if user_ids:
            target_users = (
                await db.execute(select(User).where(User.id.in_(user_ids)))
            ).scalars().all()
            if any(u.service_id != current_user.service_id for u in target_users):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="user_id",
                )
        return False, None, current_user.service_id

    # UserRole.manager
    team_conds = [Team.manager_id == current_user.id]
    if current_user.equipe_id is not None:
        team_conds.append(Team.id == current_user.equipe_id)
    manager_team_rows = (
        await db.execute(
            select(Team, Departement)
            .join(Departement, Team.departement_id == Departement.id)
            .where(or_(*team_conds))
        )
    ).all()
    allowed_team_ids = {t.id for t, _d in manager_team_rows}
    allowed_dept_ids = {d.id for _t, d in manager_team_rows}
    allowed_service_ids = {d.service_id for _t, d in manager_team_rows}

    if service_id is not None and service_id not in allowed_service_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "SERVICE_ACCESS_DENIED",
            field="service_id",
        )
    if departement_id is not None and departement_id not in allowed_dept_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "ACCESS_DENIED",
            field="departement_id",
        )
    if equipe_id is not None and equipe_id not in allowed_team_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "TEAM_ACCESS_DENIED",
            field="equipe_id",
        )
    if user_ids:
        target_users = (
            await db.execute(select(User).where(User.id.in_(user_ids)))
        ).scalars().all()
        if not allowed_team_ids or any(
            u.equipe_id not in allowed_team_ids for u in target_users
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "ACCESS_DENIED",
                field="user_id",
            )

    if not allowed_team_ids:
        return True, set(), None
    return False, allowed_team_ids, None


async def compute_suivi_heures(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: date,
    end_date: date,
    service_id: int | None = None,
    departement_id: int | None = None,
    equipe_id: int | None = None,
    user_id: int | None = None,
    user_ids: list[int] | None = None,
    type_horaire_id: int | None = None,
    categorie: Literal["travail", "repos", "astreinte"] | None = None,
) -> dict[str, Any]:
    """Calcule les compteurs d'heures par agent, par équipe et par type horaire sur une période."""
    if end_date < start_date:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="end_date",
        )
    if (end_date - start_date).days > _MAX_PERIODE_DAYS:
        raise AppError(
            422,
            f"La période ne peut pas dépasser {_MAX_PERIODE_DAYS} jours",
            "VALIDATION_ERROR",
            field="end_date",
        )

    target_user_ids = _normalize_user_ids(user_id, user_ids)
    is_empty, allowed_team_ids, scoped_service_id = await _resolve_rbac_scope(
        db,
        current_user,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        user_ids=target_user_ids,
    )
    if is_empty:
        return _empty_suivi_response(start_date, end_date)

    stmt = (
        select(
            Assignment,
            User,
            ShiftType,
            PlanRoulementJournalier,
            Team,
            Departement,
            Service,
        )
        .join(User, Assignment.user_id == User.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .outerjoin(
            PlanRoulementJournalier,
            Assignment.plan_journalier_id == PlanRoulementJournalier.id,
        )
        .outerjoin(Team, Team.id == User.equipe_id)
        .outerjoin(
            Departement,
            Departement.id == func.coalesce(User.departement_id, Team.departement_id),
        )
        .outerjoin(
            Service,
            Service.id == func.coalesce(User.service_id, Departement.service_id),
        )
        .where(
            Assignment.date >= start_date,
            Assignment.date <= end_date,
            Assignment.statut.notin_(
                [AssignmentStatut.annule, AssignmentStatut.absent]
            ),
            User.is_vacant_placeholder.is_(False),
        )
    )

    if current_user.role == UserRole.cadre:
        stmt = stmt.where(Service.id == scoped_service_id)
    elif current_user.role == UserRole.manager:
        assert allowed_team_ids is not None
        stmt = stmt.where(User.equipe_id.in_(allowed_team_ids))

    if service_id is not None:
        stmt = stmt.where(Service.id == service_id)
    if departement_id is not None:
        stmt = stmt.where(Departement.id == departement_id)
    if equipe_id is not None:
        stmt = stmt.where(User.equipe_id == equipe_id)
    if target_user_ids:
        stmt = stmt.where(User.id.in_(target_user_ids))
    if type_horaire_id is not None:
        stmt = stmt.where(Assignment.type_horaire_id == type_horaire_id)
    if categorie is not None:
        stmt = stmt.where(ShiftType.categorie == categorie)

    rows = (await db.execute(stmt)).all()
    if not rows:
        return _empty_suivi_response(start_date, end_date)

    custom_rest_user_ids = {
        user.id
        for assign, user, st, _plan_j, _team, _dept, _svc in rows
        if (st.categorie == "repos" or (st.categorie != "astreinte" and st.est_heure_repos))
        and assign.plan_journalier_id is None
    }
    if custom_rest_user_ids:
        active_plan_days, expected_shifts_by_user_day = (
            await _load_expected_working_schedule(
                db, custom_rest_user_ids, start_date, end_date
            )
        )
    else:
        active_plan_days, expected_shifts_by_user_day = {}, {}

    agents_acc: dict[int, dict[str, Any]] = {}
    global_type_meta: dict[int, ShiftType] = {}
    global_type_minutes: dict[int, int] = defaultdict(int)
    global_type_slot_keys: dict[int, set[tuple[Any, ...]]] = defaultdict(set)
    global_type_agent_dates: dict[int, set[tuple[int, date]]] = defaultdict(set)

    for assign, user, st, plan_j, team, dept, svc in rows:
        if (
            st.categorie == "repos"
            or (st.categorie != "astreinte" and st.est_heure_repos)
        ) and assign.plan_journalier_id is None:
            if assign.date in active_plan_days.get(user.id, set()):
                a_start, a_end = shift_interval(
                    assign.date,
                    assign.demi_journee,
                    assign.heure_debut,
                    assign.heure_fin,
                )
                total_ov_min = 0
                touched_shifts: list[tuple[date, int]] = []
                for day_offset in (-1, 0, 1):
                    check_day = assign.date + timedelta(days=day_offset)
                    for shift_date, pj_id, work_segments in expected_shifts_by_user_day.get(
                        (user.id, check_day), []
                    ):
                        shift_ov_min = 0
                        for seg_start, seg_end in work_segments:
                            ov_start = max(a_start, seg_start)
                            ov_end = min(a_end, seg_end)
                            if ov_start < ov_end:
                                shift_ov_min += int(
                                    (ov_end - ov_start).total_seconds() // 60
                                )
                        if shift_ov_min > 0:
                            total_ov_min += shift_ov_min
                            touched_shifts.append((shift_date, pj_id))

                if total_ov_min <= 0:
                    continue

                acc, c_acc = _ensure_agent_and_compteur(
                    agents_acc, user, st, team, dept, svc, global_type_meta
                )
                acc["rest_min"] += total_ov_min
                c_acc["minutes"] += total_ov_min
                global_type_minutes[st.id] += total_ov_min
                group_tag = (
                    ("group", assign.custom_group_id)
                    if assign.custom_group_id
                    else ("single", assign.id)
                )
                for shift_date, pj_id in touched_shifts:
                    c_acc["dates"].add(shift_date)
                    c_acc["slot_keys"].add((group_tag, shift_date, pj_id))
                    global_type_agent_dates[st.id].add((user.id, shift_date))
                    global_type_slot_keys[st.id].add(
                        (user.id, group_tag, shift_date, pj_id)
                    )
            else:
                eff_min, _pause_min = compute_assignment_work_and_pause_minutes(
                    assign.date,
                    assign.demi_journee,
                    assign.heure_debut,
                    assign.heure_fin,
                    None,
                    est_heure_repos=False,
                )
                acc, c_acc = _ensure_agent_and_compteur(
                    agents_acc, user, st, team, dept, svc, global_type_meta
                )
                acc["rest_min"] += eff_min
                c_acc["minutes"] += eff_min
                c_acc["dates"].add(assign.date)
                c_acc["slot_keys"].add(("raw", assign.id))
                global_type_minutes[st.id] += eff_min
                global_type_agent_dates[st.id].add((user.id, assign.date))
                global_type_slot_keys[st.id].add((user.id, "raw", assign.id))
            continue

        eff_min, _pause_min = compute_assignment_work_and_pause_minutes(
            assign.date,
            assign.demi_journee,
            assign.heure_debut,
            assign.heure_fin,
            plan_j,
            est_heure_repos=False,
        )
        acc, c_acc = _ensure_agent_and_compteur(
            agents_acc, user, st, team, dept, svc, global_type_meta
        )
        c_acc["minutes"] += eff_min
        c_acc["dates"].add(assign.date)
        c_acc["slot_keys"].add(("raw", assign.id))
        global_type_minutes[st.id] += eff_min
        global_type_agent_dates[st.id].add((user.id, assign.date))
        global_type_slot_keys[st.id].add((user.id, "raw", assign.id))

        if st.categorie == "astreinte":
            acc["astreinte_min"] += eff_min
        elif st.categorie == "repos" or st.est_heure_repos:
            acc["rest_min"] += eff_min
        else:
            acc["worked_min"] += eff_min
            if eff_min > 0:
                acc["worked_dates"].add(assign.date)

    if not agents_acc:
        return _empty_suivi_response(start_date, end_date)

    agents_out: list[dict[str, Any]] = []
    equipes_acc: dict[tuple[int | None, str], dict[str, Any]] = {}
    tot_worked_min = 0
    tot_rest_min = 0
    tot_astreinte_min = 0

    for acc in agents_acc.values():
        user_obj: User = acc["user"]
        worked_min: int = acc["worked_min"]
        rest_min: int = acc["rest_min"]
        astreinte_min: int = acc["astreinte_min"]

        compteurs_out = [
            {
                "type_horaire_id": c["st"].id,
                "type_horaire_code": c["st"].code,
                "type_horaire_nom": c["st"].nom,
                "type_horaire_couleur": c["st"].couleur,
                "categorie": c["st"].categorie,
                "est_heure_repos": c["st"].est_heure_repos,
                "heures": _minutes_to_hours(c["minutes"]),
                "minutes": c["minutes"],
                "jours": len(c["dates"]),
                "creneaux": len(c["slot_keys"]),
            }
            for c in sorted(
                acc["compteurs"].values(),
                key=lambda item: (
                    item["st"].code.lower(),
                    item["st"].code,
                    item["st"].id,
                ),
            )
        ]

        agent_dict = {
            "user_id": user_obj.id,
            "matricule": user_obj.matricule,
            "nom": user_obj.nom,
            "prenom": user_obj.prenom,
            "service_id": acc["service_id"],
            "service_nom": acc["service_nom"],
            "departement_id": acc["departement_id"],
            "departement_nom": acc["departement_nom"],
            "equipe_id": acc["equipe_id"],
            "equipe_nom": acc["equipe_nom"],
            "heures_travaillees": _minutes_to_hours(worked_min),
            "heures_repos": _minutes_to_hours(rest_min),
            "heures_astreinte": _minutes_to_hours(astreinte_min),
            "total_heures": _minutes_to_hours(worked_min + rest_min + astreinte_min),
            "jours_travailles": len(acc["worked_dates"]),
            "compteurs": compteurs_out,
        }
        agents_out.append(agent_dict)

        eq_key = (acc["equipe_id"], acc["equipe_nom"] or "Sans équipe")
        eq_acc = equipes_acc.get(eq_key)
        if eq_acc is None:
            eq_acc = {
                "equipe_id": eq_key[0],
                "equipe_nom": eq_key[1],
                "nb_agents": 0,
                "worked_min": 0,
                "rest_min": 0,
                "astreinte_min": 0,
            }
            equipes_acc[eq_key] = eq_acc
        eq_acc["nb_agents"] += 1
        eq_acc["worked_min"] += worked_min
        eq_acc["rest_min"] += rest_min
        eq_acc["astreinte_min"] += astreinte_min

        tot_worked_min += worked_min
        tot_rest_min += rest_min
        tot_astreinte_min += astreinte_min

    agents_out.sort(key=lambda a: (a["nom"].lower(), a["prenom"].lower(), a["user_id"]))

    par_equipe_out = [
        {
            "equipe_id": eq["equipe_id"],
            "equipe_nom": eq["equipe_nom"],
            "nb_agents": eq["nb_agents"],
            "heures_travaillees": _minutes_to_hours(eq["worked_min"]),
            "heures_repos": _minutes_to_hours(eq["rest_min"]),
            "heures_astreinte": _minutes_to_hours(eq["astreinte_min"]),
            "total_heures": _minutes_to_hours(
                eq["worked_min"] + eq["rest_min"] + eq["astreinte_min"]
            ),
        }
        for eq in sorted(
            equipes_acc.values(),
            key=lambda item: (item["equipe_nom"].lower(), item["equipe_id"] or -1),
        )
    ]

    par_type_horaire_out = [
        {
            "type_horaire_id": st.id,
            "type_horaire_code": st.code,
            "type_horaire_nom": st.nom,
            "type_horaire_couleur": st.couleur,
            "categorie": st.categorie,
            "est_heure_repos": st.est_heure_repos,
            "heures": _minutes_to_hours(global_type_minutes[st.id]),
            "minutes": global_type_minutes[st.id],
            "jours": len(global_type_agent_dates[st.id]),
            "creneaux": len(global_type_slot_keys[st.id]),
        }
        for st in sorted(
            global_type_meta.values(),
            key=lambda item: (item.code.lower(), item.code, item.id),
        )
    ]

    return {
        "periode": {"start": start_date, "end": end_date},
        "agents": agents_out,
        "par_equipe": par_equipe_out,
        "par_type_horaire": par_type_horaire_out,
        "totaux": {
            "nb_agents": len(agents_out),
            "heures_travaillees": _minutes_to_hours(tot_worked_min),
            "heures_repos": _minutes_to_hours(tot_rest_min),
            "heures_astreinte": _minutes_to_hours(tot_astreinte_min),
            "total_heures": _minutes_to_hours(
                tot_worked_min + tot_rest_min + tot_astreinte_min
            ),
        },
    }
