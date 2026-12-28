"""Règles métier de planification, détection de conflits et indicateurs de déviation."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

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

    start_day = (
        day + timedelta(days=1)
        if demi_journee == DemiJournee.nuit and start_t < time(7, 0)
        else day
    )
    start_dt = datetime.combine(start_day, start_t)
    end_day = start_day + timedelta(days=1) if end_t <= start_t else start_day
    end_dt = datetime.combine(end_day, end_t)
    return start_dt, end_dt


def is_worked_shift(
    type_horaire_code: str,
    statut: AssignmentStatut,
    est_heure_repos: bool = False,
    categorie: str | None = None,
) -> bool:
    """Indique si un créneau correspond à du temps travaillé."""
    is_worked_cat = categorie == "travail" if categorie is not None else not est_heure_repos
    return (
        is_worked_cat
        and type_horaire_code not in NON_WORKED_SHIFT_CODES
        and statut not in NON_WORKED_STATUTS
    )


def _trim_interval(
    ex_start: datetime,
    ex_end: datetime,
    cand_start: datetime,
    cand_end: datetime,
) -> list[tuple[datetime, datetime]]:
    """Retourne les sous-intervalles restants de [ex_start, ex_end) après retrait de [cand_start, cand_end)."""
    if ex_end <= cand_start or cand_end <= ex_start:
        return [(ex_start, ex_end)]
    if cand_start <= ex_start and ex_end <= cand_end:
        return []
    remaining: list[tuple[datetime, datetime]] = []
    if ex_start < cand_start:
        remaining.append((ex_start, cand_start))
    if cand_end < ex_end:
        remaining.append((cand_end, ex_end))
    return remaining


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
    replace_mode: Literal["auto", "add", "replace"] = "auto",
    est_heure_repos: bool = False,
    categorie: str | None = None,
    is_vacant: bool = False,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    equipe_poste_id: int | None = None,
) -> list[dict[str, Any]]:
    """Vérifie les conflits d'amplitude journalière et de repos quotidien pour un créneau."""
    if not is_worked_shift(
        type_horaire_code,
        statut,
        est_heure_repos=est_heure_repos,
        categorie=categorie,
    ):
        return []

    filters = [
        Assignment.user_id == user_id,
        Assignment.date >= target_date - timedelta(days=1),
        Assignment.date <= target_date + timedelta(days=1),
    ]
    if is_vacant:
        filters.append(Assignment.equipe_id == equipe_id)
        if equipe_poste_id is not None:
            filters.append(Assignment.equipe_poste_id == equipe_poste_id)
        else:
            filters.append(Assignment.poste_id == poste_id)
    if replace_mode == "replace":
        filters.append(
            or_(
                Assignment.date != target_date,
                Assignment.demi_journee != demi_journee,
            )
        )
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
                Assignment.heure_debut.asc().nulls_first(),
                Assignment.id.asc(),
            )
        )
    ).all()

    worked_others = [
        (other, st)
        for other, st in rows
        if is_worked_shift(
            st.code,
            other.statut,
            est_heure_repos=st.est_heure_repos,
            categorie=st.categorie,
        )
    ]

    cand_start, cand_end = shift_interval(
        target_date, demi_journee, heure_debut, heure_fin
    )
    cand_minutes = int((cand_end - cand_start).total_seconds() // 60)

    conflicts: list[dict[str, Any]] = []

    simulated_segments: list[tuple[Assignment, datetime, datetime]] = []
    for other, _st in worked_others:
        other_start, other_end = shift_interval(
            other.date, other.demi_journee, other.heure_debut, other.heure_fin
        )
        if (
            replace_mode in ("auto", "add")
            and other.date == target_date
            and other.demi_journee == demi_journee
        ):
            for seg_start, seg_end in _trim_interval(
                other_start, other_end, cand_start, cand_end
            ):
                simulated_segments.append((other, seg_start, seg_end))
        else:
            simulated_segments.append((other, other_start, other_end))

    same_day_minutes = cand_minutes + sum(
        int((seg_end - seg_start).total_seconds() // 60)
        for seg_other, seg_start, seg_end in simulated_segments
        if seg_other.date == target_date
    )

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

    # Regroupe et fusionne les intervalles adjacents/chevauchants par (date, demi_journee)
    grouped: dict[
        tuple[date, DemiJournee], list[tuple[Assignment | None, datetime, datetime]]
    ] = defaultdict(list)
    for seg_other, seg_start, seg_end in simulated_segments:
        grouped[(seg_other.date, seg_other.demi_journee)].append(
            (seg_other, seg_start, seg_end)
        )
    grouped[(target_date, demi_journee)].append((None, cand_start, cand_end))

    cand_block_start = cand_start
    cand_block_end = cand_end
    other_blocks: list[tuple[Assignment | None, date, DemiJournee, datetime, datetime]] = []

    for (blk_date, blk_dj), items in grouped.items():
        items.sort(key=lambda item: (item[1], item[2]))
        merged: list[tuple[Assignment | None, datetime, datetime, bool]] = []
        for item_other, item_start, item_end in items:
            is_cand = item_other is None
            if not merged or item_start > merged[-1][2]:
                merged.append((item_other, item_start, item_end, is_cand))
            else:
                prev_other, prev_start, prev_end, prev_is_cand = merged[-1]
                merged[-1] = (
                    prev_other if prev_other is not None else item_other,
                    prev_start,
                    max(prev_end, item_end),
                    prev_is_cand or is_cand,
                )
        for blk_other, blk_start, blk_end, contains_cand in merged:
            if contains_cand:
                cand_block_start = blk_start
                cand_block_end = blk_end
            else:
                other_blocks.append((blk_other, blk_date, blk_dj, blk_start, blk_end))

    for blk_other, blk_date, blk_dj, blk_start, blk_end in other_blocks:
        if blk_start < cand_block_end and cand_block_start < blk_end:
            rest_minutes = 0
        elif blk_end <= cand_block_start:
            rest_minutes = int((cand_block_start - blk_end).total_seconds() // 60)
        else:
            rest_minutes = int((blk_start - cand_block_end).total_seconds() // 60)

        if rest_minutes < MIN_DAILY_REST_MINUTES:
            conflict_date = blk_other.date if blk_other is not None else blk_date
            conflict_dj = (
                blk_other.demi_journee.value
                if blk_other is not None
                else blk_dj.value
            )
            conflicts.append(
                {
                    "code": "CONFLICT_REST_MIN",
                    "detail": (
                        f"Repos quotidien insuffisant ({rest_minutes // 60}h"
                        f"{rest_minutes % 60:02d} < {MIN_DAILY_REST_MINUTES // 60}h00 requis) "
                        f"par rapport au créneau du {conflict_date.isoformat()} "
                        f"({conflict_dj})"
                    ),
                    "context": {
                        "rest_minutes": rest_minutes,
                        "min_rest_minutes": MIN_DAILY_REST_MINUTES,
                        "conflict_date": conflict_date.isoformat(),
                        "conflict_demi_journee": conflict_dj,
                    },
                }
            )

    return conflicts


@dataclass(frozen=True, slots=True)
class _WorkedShift:
    shift_date: date
    demi_journee: DemiJournee
    start_dt: datetime
    end_dt: datetime
    duration_min: int


def _format_minutes(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


def _build_deviation(
    *,
    user_id: int,
    dev_date: date,
    regle: str,
    libelle: str,
    detail: str,
    scope: str,
    week_start: date | None = None,
    week_end: date | None = None,
) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "date": dev_date,
        "regle": regle,
        "libelle": libelle,
        "detail": detail,
        "scope": scope,
        "week_start": week_start,
        "week_end": week_end,
    }


def _iter_iso_weeks(period_start: date, period_end: date) -> list[tuple[date, date]]:
    weeks: list[tuple[date, date]] = []
    week_cursor = period_start - timedelta(days=period_start.weekday())
    last_week_start = period_end - timedelta(days=period_end.weekday())
    while week_cursor <= last_week_start:
        weeks.append((week_cursor, week_cursor + timedelta(days=6)))
        week_cursor += timedelta(days=7)
    return weeks


def _evaluate_user_deviations(
    user_id: int,
    shifts: list[_WorkedShift],
    period_start: date,
    period_end: date,
    iso_weeks: list[tuple[date, date]],
) -> list[dict[str, Any]]:
    deviations: list[dict[str, Any]] = []

    # 1. DUREE_JOUR_MAX (> 12h / 720 min sur une même date)
    daily_minutes: dict[date, int] = defaultdict(int)
    for s in shifts:
        daily_minutes[s.shift_date] += s.duration_min
    for d, total_min in daily_minutes.items():
        if total_min > MAX_DAILY_MINUTES and period_start <= d <= period_end:
            deviations.append(
                _build_deviation(
                    user_id=user_id,
                    dev_date=d,
                    regle="DUREE_JOUR_MAX",
                    libelle="Durée max/jour (12h)",
                    detail=f"Durée journalière de {_format_minutes(total_min)} (> 12h00)",
                    scope="jour",
                )
            )

    # 2. REPOS_MIN (< 10h / 600 min entre deux blocs travaillés consécutifs, après fusion intra-demi-journée)
    grouped_shifts: dict[tuple[date, DemiJournee], list[_WorkedShift]] = defaultdict(list)
    for s in shifts:
        grouped_shifts[(s.shift_date, s.demi_journee)].append(s)

    merged_blocks: list[tuple[date, datetime, datetime]] = []
    for (s_date, _s_dj), group in grouped_shifts.items():
        group.sort(key=lambda s: (s.start_dt, s.end_dt))
        cur_start = group[0].start_dt
        cur_end = group[0].end_dt
        for s in group[1:]:
            if s.start_dt <= cur_end:
                cur_end = max(cur_end, s.end_dt)
            else:
                merged_blocks.append((s_date, cur_start, cur_end))
                cur_start = s.start_dt
                cur_end = s.end_dt
        merged_blocks.append((s_date, cur_start, cur_end))

    merged_blocks.sort(key=lambda b: (b[1], b[2]))
    for prev_b, curr_b in zip(merged_blocks, merged_blocks[1:]):
        rest_min = max(0, int((curr_b[1] - prev_b[2]).total_seconds() // 60))
        if (
            rest_min < MIN_DAILY_REST_MINUTES
            and period_start <= curr_b[0] <= period_end
        ):
            deviations.append(
                _build_deviation(
                    user_id=user_id,
                    dev_date=curr_b[0],
                    regle="REPOS_MIN",
                    libelle="Repos journalier min (10h)",
                    detail=f"Repos journalier de {_format_minutes(rest_min)} (< 10h00)",
                    scope="jour",
                )
            )

    # 3. DUREE_SEMAINE_MAX (> 48h / 2880 min par semaine ISO recouvrant la période)
    for week_start, week_end in iso_weeks:
        week_minutes = sum(
            s.duration_min for s in shifts if week_start <= s.shift_date <= week_end
        )
        if week_minutes > MAX_WEEKLY_MINUTES:
            deviations.append(
                _build_deviation(
                    user_id=user_id,
                    dev_date=week_start,
                    regle="DUREE_SEMAINE_MAX",
                    libelle="Durée max/semaine (48h)",
                    detail=f"Durée hebdomadaire de {_format_minutes(week_minutes)} (> 48h00)",
                    scope="semaine",
                    week_start=week_start,
                    week_end=week_end,
                )
            )

    # 4. JOURS_CONSECUTIFS_MAX (>= 7 jours travaillés consécutifs)
    worked_dates = sorted({s.shift_date for s in shifts})
    prev_date: date | None = None
    streak = 0
    for d in worked_dates:
        if prev_date is not None and (d - prev_date).days == 1:
            streak += 1
        else:
            streak = 1
        prev_date = d
        if streak > MAX_CONSECUTIVE_WORK_DAYS and period_start <= d <= period_end:
            deviations.append(
                _build_deviation(
                    user_id=user_id,
                    dev_date=d,
                    regle="JOURS_CONSECUTIFS_MAX",
                    libelle="Jours consécutifs max (6j)",
                    detail=f"{streak} jours travaillés consécutifs (> {MAX_CONSECUTIVE_WORK_DAYS}j)",
                    scope="jour",
                )
            )

    # 5. REPOS_HEBDO_MIN (< 24h / 1440 min de repos continu dans la semaine ISO)
    for week_start, week_end in iso_weeks:
        win_start = datetime.combine(week_start, time.min)
        win_end = datetime.combine(week_end + timedelta(days=1), time.min)

        has_week_shift = any(
            (week_start <= s.shift_date <= week_end)
            or (s.start_dt < win_end and s.end_dt > win_start)
            for s in shifts
        )
        if not has_week_shift:
            continue

        clipped: list[tuple[datetime, datetime]] = []
        for s in shifts:
            cs = max(s.start_dt, win_start)
            ce = min(s.end_dt, win_end)
            if cs < ce:
                clipped.append((cs, ce))

        if not clipped:
            continue

        clipped.sort()
        merged: list[tuple[datetime, datetime]] = []
        for cs, ce in clipped:
            if not merged or cs > merged[-1][1]:
                merged.append((cs, ce))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], ce))

        gaps = [int((merged[0][0] - win_start).total_seconds() // 60)]
        for idx in range(len(merged) - 1):
            gaps.append(
                int((merged[idx + 1][0] - merged[idx][1]).total_seconds() // 60)
            )
        gaps.append(int((win_end - merged[-1][1]).total_seconds() // 60))
        max_gap_minutes = max(gaps)

        if max_gap_minutes < MIN_WEEKLY_REST_MINUTES:
            deviations.append(
                _build_deviation(
                    user_id=user_id,
                    dev_date=week_start,
                    regle="REPOS_HEBDO_MIN",
                    libelle="Repos hebdomadaire min (24h)",
                    detail=f"Repos hebdomadaire maximal de {_format_minutes(max_gap_minutes)} (< 24h00)",
                    scope="semaine",
                    week_start=week_start,
                    week_end=week_end,
                )
            )

    return deviations


async def compute_deviations_for_users(
    db: AsyncSession,
    user_ids: list[int],
    period_start: date,
    period_end: date,
) -> list[dict[str, Any]]:
    """Calcule les indicateurs visuels de déviation aux 5 seuils globaux pour les agents donnés."""
    if not user_ids or period_end < period_start:
        return []

    unique_user_ids = list(dict.fromkeys(user_ids))
    ext_start = min(
        period_start - timedelta(days=7),
        period_start - timedelta(days=period_start.weekday()),
    )
    ext_end = max(
        period_end + timedelta(days=7),
        period_end + timedelta(days=6 - period_end.weekday()),
    )

    rows = (
        await db.execute(
            select(Assignment, ShiftType)
            .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
            .where(
                Assignment.user_id.in_(unique_user_ids),
                Assignment.date >= ext_start,
                Assignment.date <= ext_end,
            )
            .order_by(
                Assignment.user_id.asc(),
                Assignment.date.asc(),
                Assignment.demi_journee.asc(),
                Assignment.id.asc(),
            )
        )
    ).all()

    shifts_by_user: dict[int, list[_WorkedShift]] = defaultdict(list)
    for assign, st in rows:
        if not is_worked_shift(
            st.code,
            assign.statut,
            est_heure_repos=st.est_heure_repos,
            categorie=st.categorie,
        ):
            continue
        start_dt, end_dt = shift_interval(
            assign.date, assign.demi_journee, assign.heure_debut, assign.heure_fin
        )
        duration_min = int((end_dt - start_dt).total_seconds() // 60)
        shifts_by_user[assign.user_id].append(
            _WorkedShift(
                shift_date=assign.date,
                demi_journee=assign.demi_journee,
                start_dt=start_dt,
                end_dt=end_dt,
                duration_min=duration_min,
            )
        )

    iso_weeks = _iter_iso_weeks(period_start, period_end)
    deduped: dict[tuple[int, date, str, str], dict[str, Any]] = {}
    for uid in unique_user_ids:
        user_shifts = shifts_by_user.get(uid)
        if not user_shifts:
            continue
        for dev in _evaluate_user_deviations(
            uid, user_shifts, period_start, period_end, iso_weeks
        ):
            key = (dev["user_id"], dev["date"], dev["regle"], dev["scope"])
            if key not in deduped:
                deduped[key] = dev

    result = list(deduped.values())
    result.sort(key=lambda item: (item["user_id"], item["date"], item["regle"]))
    return result
