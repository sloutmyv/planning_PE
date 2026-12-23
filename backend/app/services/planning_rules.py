"""Règles métier de planification et détection de conflits sur les créneaux."""
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.shift_type import ShiftType

NON_WORKED_SHIFT_CODES = frozenset(
    {
        "REPOS",
        "FERIE",
        "CP",
        "CP_PREV",
        "RC",
        "JF",
        "CS",
        "MALADIE",
        "ABS_INJ",
        "GREVE",
        "VACANT",
    }
)
NON_WORKED_STATUTS = frozenset({AssignmentStatut.annule, AssignmentStatut.absent})

MAX_DAILY_MINUTES = 720
MIN_DAILY_REST_MINUTES = 600
MAX_WEEKLY_MINUTES = 2880
MAX_CONSECUTIVE_WORK_DAYS = 6
MIN_WEEKLY_REST_MINUTES = 1440


def shift_interval(
    day: date,
    demi_journee: DemiJournee,
    heure_debut: time | None,
    heure_fin: time | None,
) -> tuple[datetime, datetime]:
    """Retourne l'intervalle (début, fin) d'un créneau en gérant le passage à minuit."""
    default_start = time(7, 0) if demi_journee == DemiJournee.jour else time(19, 0)
    default_end = time(19, 0) if demi_journee == DemiJournee.jour else time(7, 0)

    start_t = heure_debut if heure_debut is not None else default_start
    end_t = heure_fin if heure_fin is not None else default_end

    start_dt = datetime.combine(day, start_t)
    end_day = day + timedelta(days=1) if end_t <= start_t else day
    end_dt = datetime.combine(end_day, end_t)
    return start_dt, end_dt


def is_worked_shift(type_horaire_code: str, statut: AssignmentStatut) -> bool:
    """Indique si un créneau correspond à du temps travaillé."""
    return (
        type_horaire_code not in NON_WORKED_SHIFT_CODES
        and statut not in NON_WORKED_STATUTS
    )


async def check_assignment_conflicts(
    db: AsyncSession,
    *,
    user_id: int,
    target_date: date,
    demi_journee: DemiJournee,
    type_horaire_code: str,
    statut: AssignmentStatut,
    heure_debut: time | None,
    heure_fin: time | None,
    exclude_assignment_id: int | None = None,
) -> list[dict[str, Any]]:
    """Vérifie les conflits d'amplitude journalière et de repos quotidien pour un créneau."""
    if not is_worked_shift(type_horaire_code, statut):
        return []

    filters = [
        Assignment.user_id == user_id,
        Assignment.date >= target_date - timedelta(days=1),
        Assignment.date <= target_date + timedelta(days=1),
        or_(
            Assignment.date != target_date,
            Assignment.demi_journee != demi_journee,
        ),
    ]
    if exclude_assignment_id is not None:
        filters.append(Assignment.id != exclude_assignment_id)

    rows = (
        await db.execute(
            select(Assignment, ShiftType)
            .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
            .where(*filters)
            .order_by(
                Assignment.date.asc(),
                Assignment.demi_journee.asc(),
                Assignment.id.asc(),
            )
        )
    ).all()

    worked_others = [
        (other, st) for other, st in rows if is_worked_shift(st.code, other.statut)
    ]

    cand_start, cand_end = shift_interval(
        target_date, demi_journee, heure_debut, heure_fin
    )
    cand_minutes = int((cand_end - cand_start).total_seconds() // 60)

    conflicts: list[dict[str, Any]] = []

    same_day_minutes = cand_minutes
    other_intervals: list[tuple[Assignment, datetime, datetime]] = []
    for other, _st in worked_others:
        other_start, other_end = shift_interval(
            other.date, other.demi_journee, other.heure_debut, other.heure_fin
        )
        other_intervals.append((other, other_start, other_end))
        if other.date == target_date:
            same_day_minutes += int((other_end - other_start).total_seconds() // 60)

    if same_day_minutes > MAX_DAILY_MINUTES:
        conflicts.append(
            {
                "code": "CONFLICT_MAX_DAILY_HOURS",
                "detail": (
                    f"Amplitude journalière dépassée ({same_day_minutes // 60}h"
                    f"{same_day_minutes % 60:02d} > {MAX_DAILY_MINUTES // 60}h00 maximum)"
                ),
                "context": {
                    "total_minutes": same_day_minutes,
                    "max_minutes": MAX_DAILY_MINUTES,
                },
            }
        )

    for other, other_start, other_end in other_intervals:
        if other_start < cand_end and cand_start < other_end:
            rest_minutes = 0
        elif other_end <= cand_start:
            rest_minutes = int((cand_start - other_end).total_seconds() // 60)
        else:
            rest_minutes = int((other_start - cand_end).total_seconds() // 60)

        if rest_minutes < MIN_DAILY_REST_MINUTES:
            conflicts.append(
                {
                    "code": "CONFLICT_REST_MIN",
                    "detail": (
                        f"Repos quotidien insuffisant ({rest_minutes // 60}h"
                        f"{rest_minutes % 60:02d} < {MIN_DAILY_REST_MINUTES // 60}h00 requis) "
                        f"par rapport au créneau du {other.date.isoformat()} "
                        f"({other.demi_journee.value})"
                    ),
                    "context": {
                        "rest_minutes": rest_minutes,
                        "min_rest_minutes": MIN_DAILY_REST_MINUTES,
                        "conflict_date": other.date.isoformat(),
                        "conflict_demi_journee": other.demi_journee.value,
                    },
                }
            )

    return conflicts
