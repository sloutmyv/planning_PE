import type { DemiJournee, PlanningCellAssignment } from "../../lib/planningApi";

const HALF_DAY_MINUTES = 720;

export interface HalfDayGeometry {
  leftPercent: number;
  widthPercent: number;
  durationMinutes: number;
  startOffsetMin: number;
  endOffsetMin: number;
}

export interface CellEffectiveWorkSummary {
  totalEffectiveMinutes: number;
  overtimeMinutes: number;
}

export interface AssignmentEffectiveDetails {
  effectiveMinutes: number;
  pauseMinutes: number;
  isRest: boolean;
  isCustom: boolean;
  timeRange: string;
}

export interface AssignmentDateTimeRange {
  dateDebut: string;
  heureDebut: string;
  dateFin: string;
  heureFin: string;
}

function parseTimeToMinutes(value: string): number | null {
  const hhmm = value.slice(0, 5);
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm);
  if (!match) return null;
  const h = Number(match[1]);
  const m = Number(match[2]);
  if (!Number.isInteger(h) || !Number.isInteger(m) || h < 0 || h > 23 || m < 0 || m > 59) {
    return null;
  }
  return h * 60 + m;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function toHalfDayOffset(demiJournee: DemiJournee, minutes: number, isEnd: boolean): number {
  if (demiJournee === "07-19") {
    return minutes - 420;
  }
  // 19-07 : 19:00..23:59 -> 0..299, 00:00..07:00 -> 300..720
  if (minutes >= 1140) {
    return minutes - 1140;
  }
  if (isEnd && minutes === 0) {
    return 300;
  }
  return minutes + 300;
}

export function computeHalfDayGeometry(
  demiJournee: DemiJournee,
  heureDebut: string | null,
  heureFin: string | null,
): HalfDayGeometry {
  if (!heureDebut || !heureFin) {
    return {
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: HALF_DAY_MINUTES,
      startOffsetMin: 0,
      endOffsetMin: HALF_DAY_MINUTES,
    };
  }

  const startMin = parseTimeToMinutes(heureDebut);
  const endMin = parseTimeToMinutes(heureFin);
  if (startMin === null || endMin === null) {
    return {
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: HALF_DAY_MINUTES,
      startOffsetMin: 0,
      endOffsetMin: HALF_DAY_MINUTES,
    };
  }

  let startOffset = toHalfDayOffset(demiJournee, startMin, false);
  let endOffset = toHalfDayOffset(demiJournee, endMin, true);

  const isExactEndBound =
    (demiJournee === "07-19" && endMin === 1140) ||
    (demiJournee === "19-07" && endMin === 420);
  if (isExactEndBound && endOffset === 0 && startOffset >= 0) {
    endOffset = HALF_DAY_MINUTES;
  }

  const clampedStart = clamp(startOffset, 0, HALF_DAY_MINUTES);
  const clampedEnd = clamp(endOffset, clampedStart, HALF_DAY_MINUTES);
  const durationMinutes = clampedEnd - clampedStart;

  return {
    leftPercent: (clampedStart / HALF_DAY_MINUTES) * 100,
    widthPercent: (durationMinutes / HALF_DAY_MINUTES) * 100,
    durationMinutes,
    startOffsetMin: clampedStart,
    endOffsetMin: clampedEnd,
  };
}

export function computeAssignmentEffectiveDetails(
  assignment: PlanningCellAssignment,
): AssignmentEffectiveDetails {
  const isRest = Boolean(assignment.est_heure_repos);
  const isCustom = Boolean(assignment.is_manual && !assignment.plan_journalier_id);
  const timeRange =
    assignment.heure_debut && assignment.heure_fin
      ? ` (${assignment.heure_debut.slice(0, 5)}–${assignment.heure_fin.slice(0, 5)})`
      : "";

  if (isRest) {
    return {
      effectiveMinutes: 0,
      pauseMinutes: 0,
      isRest: true,
      isCustom,
      timeRange,
    };
  }

  const effectiveMinutes =
    assignment.duree_travail_minutes ??
    computeHalfDayGeometry(
      assignment.demi_journee,
      assignment.heure_debut,
      assignment.heure_fin,
    ).durationMinutes;
  const pauseMinutes = assignment.duree_pause_minutes ?? 0;

  return {
    effectiveMinutes,
    pauseMinutes,
    isRest: false,
    isCustom,
    timeRange,
  };
}

export function formatEffectiveMinutesSummary(
  totalEffectiveMinutes: number,
  overtimeMinutes: number,
): string {
  const base = formatDurationHours(totalEffectiveMinutes);
  if (overtimeMinutes > 0) {
    return `${base} (dont ${formatDurationHours(overtimeMinutes)} HS)`;
  }
  return base;
}

export function computeCellEffectiveWorkSummary(
  assignments: PlanningCellAssignment[],
): CellEffectiveWorkSummary {
  let totalEffectiveMinutes = 0;
  let overtimeMinutes = 0;

  for (const assignment of assignments) {
    const { effectiveMinutes } = computeAssignmentEffectiveDetails(assignment);
    totalEffectiveMinutes += effectiveMinutes;
    if (assignment.type_horaire_code.toUpperCase() === "HS") {
      overtimeMinutes += effectiveMinutes;
    }
  }

  return { totalEffectiveMinutes, overtimeMinutes };
}

export function computeGroupDateTimeRange(
  assignments: PlanningCellAssignment[],
): AssignmentDateTimeRange {
  if (assignments.length === 0) {
    return { dateDebut: "", heureDebut: "07:00", dateFin: "", heureFin: "19:00" };
  }

  let minStartKey = "";
  let minStartDate = "";
  let minStartTime = "";
  let maxEndKey = "";
  let maxEndDate = "";
  let maxEndTime = "";

  for (const item of assignments) {
    const range = assignmentToDateTimeRange(
      item.date,
      item.demi_journee,
      item.heure_debut,
      item.heure_fin,
    );
    const startKey = `${range.dateDebut}T${range.heureDebut}`;
    const endKey = `${range.dateFin}T${range.heureFin}`;

    if (minStartKey === "" || startKey < minStartKey) {
      minStartKey = startKey;
      minStartDate = range.dateDebut;
      minStartTime = range.heureDebut;
    }
    if (maxEndKey === "" || endKey > maxEndKey) {
      maxEndKey = endKey;
      maxEndDate = range.dateFin;
      maxEndTime = range.heureFin;
    }
  }

  return {
    dateDebut: minStartDate,
    heureDebut: minStartTime,
    dateFin: maxEndDate,
    heureFin: maxEndTime,
  };
}

export function formatDurationHours(minutes: number): string {
  const safe = Math.max(0, Math.round(minutes));
  const hours = Math.floor(safe / 60);
  const mins = safe % 60;
  if (mins === 0) {
    return `${hours}h`;
  }
  return `${hours}h${String(mins).padStart(2, "0")}`;
}

export function canCodeFitInWidth(code: string, availableWidthPx: number): boolean {
  return availableWidthPx >= code.length * 6 + 4;
}

export function addDaysIso(iso: string, days: number): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return iso;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day + days));
  const y = date.getUTCFullYear();
  const m = String(date.getUTCMonth() + 1).padStart(2, "0");
  const d = String(date.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function assignmentToDateTimeRange(
  date: string,
  demiJournee: DemiJournee,
  heureDebut: string | null,
  heureFin: string | null,
): AssignmentDateTimeRange {
  const defaultStart = demiJournee === "19-07" ? "19:00" : "07:00";
  const defaultEnd = demiJournee === "19-07" ? "07:00" : "19:00";

  if (!heureDebut || !heureFin) {
    return {
      dateDebut: date,
      heureDebut: defaultStart,
      dateFin: demiJournee === "19-07" ? addDaysIso(date, 1) : date,
      heureFin: defaultEnd,
    };
  }

  const start = heureDebut.slice(0, 5);
  const end = heureFin.slice(0, 5);

  if (demiJournee === "19-07") {
    const dateDebut = start < "07:00" ? addDaysIso(date, 1) : date;
    const dateFin = end <= start ? addDaysIso(dateDebut, 1) : dateDebut;
    return { dateDebut, heureDebut: start, dateFin, heureFin: end };
  }

  const dateDebut = date;
  const dateFin = end <= start ? addDaysIso(dateDebut, 1) : dateDebut;
  return { dateDebut, heureDebut: start, dateFin, heureFin: end };
}
