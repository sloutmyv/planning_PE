"""Utilitaires purs de calcul de durées, pauses et découpage en demi-journées 07:00–19:00."""
from datetime import date, datetime, time, timedelta

from app.models.assignment import DemiJournee
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.services.planning_rules import shift_interval


def _to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def compute_plan_journalier_durations(
    heure_debut: time,
    heure_fin: time,
    pause_debut: time | None,
    pause_fin: time | None,
) -> tuple[int, int]:
    """Calcule (duree_travail_minutes, duree_pause_minutes) avec validation des bornes."""
    if heure_debut == heure_fin:
        raise ValueError("L'heure de fin doit être différente de l'heure de début")

    if (pause_debut is None) != (pause_fin is None):
        raise ValueError(
            "Les heures de début et de fin de pause doivent être toutes deux renseignées ou vides"
        )

    s0 = _to_minutes(heure_debut)
    s1 = _to_minutes(heure_fin)
    shift_min = (s1 - s0) if s1 > s0 else (1440 - s0 + s1)

    if pause_debut is None or pause_fin is None:
        return shift_min, 0

    if pause_debut == pause_fin:
        raise ValueError(
            "L'heure de fin de pause doit être différente de l'heure de début de pause"
        )

    p0_rel = (_to_minutes(pause_debut) - s0) % 1440
    p1_rel = (_to_minutes(pause_fin) - s0) % 1440

    if not (0 <= p0_rel < p1_rel <= shift_min):
        raise ValueError(
            "La pause doit être comprise dans les horaires du roulement journalier"
        )

    pause_min = p1_rel - p0_rel
    work_min = shift_min - pause_min
    if work_min <= 0:
        raise ValueError("La durée totale de travail doit être supérieure à 0")

    return work_min, pause_min


def slice_interval_to_half_days(
    start_dt: datetime,
    end_dt: datetime,
) -> list[tuple[date, DemiJournee, time, time]]:
    """Découpe [start_dt, end_dt) aux frontières strictes 07:00 et 19:00."""
    if start_dt >= end_dt:
        raise ValueError("La date et l'heure de fin doivent être postérieures au début")

    slices: list[tuple[date, DemiJournee, time, time]] = []
    cur = start_dt
    t_07 = time(7, 0)
    t_19 = time(19, 0)

    while cur < end_dt:
        cur_t = cur.time()
        if t_07 <= cur_t < t_19:
            boundary = datetime.combine(cur.date(), t_19)
            seg_end = min(end_dt, boundary)
            slices.append((cur.date(), DemiJournee.jour, cur_t, seg_end.time()))
        elif cur_t >= t_19:
            boundary = datetime.combine(cur.date() + timedelta(days=1), t_07)
            seg_end = min(end_dt, boundary)
            slices.append((cur.date(), DemiJournee.nuit, cur_t, seg_end.time()))
        else:
            boundary = datetime.combine(cur.date(), t_07)
            seg_end = min(end_dt, boundary)
            slices.append(
                (cur.date() - timedelta(days=1), DemiJournee.nuit, cur_t, seg_end.time())
            )
        cur = seg_end

    return slices


def _plan_pause_interval_for_anchor(
    anchor_date: date,
    plan_journalier: PlanRoulementJournalier,
) -> tuple[datetime, datetime, datetime, datetime]:
    """Reconstruit les intervalles (plan_start, plan_end, pause_start, pause_end) pour un jour d'ancrage."""
    assert plan_journalier.pause_debut is not None
    assert plan_journalier.pause_fin is not None

    plan_start = datetime.combine(anchor_date, plan_journalier.heure_debut)
    plan_end_day = (
        anchor_date + timedelta(days=1)
        if plan_journalier.heure_fin <= plan_journalier.heure_debut
        else anchor_date
    )
    plan_end = datetime.combine(plan_end_day, plan_journalier.heure_fin)

    p_start_day = (
        anchor_date + timedelta(days=1)
        if plan_journalier.pause_debut < plan_journalier.heure_debut
        else anchor_date
    )
    p_start = datetime.combine(p_start_day, plan_journalier.pause_debut)
    p_end_day = (
        p_start_day + timedelta(days=1)
        if plan_journalier.pause_fin <= plan_journalier.pause_debut
        else p_start_day
    )
    p_end = datetime.combine(p_end_day, plan_journalier.pause_fin)
    return plan_start, plan_end, p_start, p_end


def compute_assignment_work_and_pause_minutes(
    assign_date: date,
    demi_journee: DemiJournee,
    heure_debut: time | None,
    heure_fin: time | None,
    plan_journalier: PlanRoulementJournalier | None,
    est_heure_repos: bool = False,
) -> tuple[int, int]:
    """Calcule (duree_travail_minutes, duree_pause_minutes) d'un créneau affecté."""
    if est_heure_repos:
        return 0, 0
    a_start, a_end = shift_interval(assign_date, demi_journee, heure_debut, heure_fin)
    raw_min = max(0, int((a_end - a_start).total_seconds() // 60))

    pause_min = 0
    if (
        plan_journalier is not None
        and plan_journalier.pause_debut is not None
        and plan_journalier.pause_fin is not None
    ):
        primary_anchor = (
            assign_date
            if plan_journalier.heure_debut >= time(7, 0)
            else assign_date + timedelta(days=1)
        )
        candidate_anchors = list(
            dict.fromkeys(
                [
                    primary_anchor,
                    assign_date,
                    assign_date + timedelta(days=1),
                    assign_date - timedelta(days=1),
                ]
            )
        )
        for anchor in candidate_anchors:
            plan_start, plan_end, p_start, p_end = _plan_pause_interval_for_anchor(
                anchor, plan_journalier
            )
            if not (plan_start < a_end and a_start < plan_end):
                continue
            ov_start = max(a_start, p_start)
            ov_end = min(a_end, p_end)
            if ov_start < ov_end:
                pause_min = max(
                    pause_min, int((ov_end - ov_start).total_seconds() // 60)
                )
            break

    return max(0, raw_min - pause_min), pause_min
