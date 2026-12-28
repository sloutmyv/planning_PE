import type { DemiJournee, PlanningCellAssignment } from "../../lib/planningApi";

const HALF_DAY_MINUTES = 720;

export interface HalfDayGeometry {
  leftPercent: number;
  widthPercent: number;
  durationMinutes: number;
  startOffsetMin: number;
  endOffsetMin: number;
}

export interface HalfDaySegment {
  date: string;
  demiJournee: DemiJournee;
  heureDebut: string;
  heureFin: string;
  leftPercent: number;
  widthPercent: number;
  durationMinutes: number;
  startOffsetMin: number;
  endOffsetMin: number;
  isSpillover: boolean;
}

function formatAbsMinutesToHhMm(absMin: number): string {
  const mod = ((absMin % 1440) + 1440) % 1440;
  const hh = String(Math.floor(mod / 60)).padStart(2, "0");
  const mm = String(mod % 60).padStart(2, "0");
  return `${hh}:${mm}`;
}

export function sliceAssignmentToHalfDaySegments(
  assignment: Pick<PlanningCellAssignment, "date" | "demi_journee" | "heure_debut" | "heure_fin">,
): HalfDaySegment[] {
  const fullSegment: HalfDaySegment = {
    date: assignment.date,
    demiJournee: assignment.demi_journee,
    heureDebut: assignment.heure_debut
      ? assignment.heure_debut.slice(0, 5)
      : assignment.demi_journee === "19-07"
        ? "19:00"
        : "07:00",
    heureFin: assignment.heure_fin
      ? assignment.heure_fin.slice(0, 5)
      : assignment.demi_journee === "19-07"
        ? "07:00"
        : "19:00",
    leftPercent: 0,
    widthPercent: 100,
    durationMinutes: HALF_DAY_MINUTES,
    startOffsetMin: 0,
    endOffsetMin: HALF_DAY_MINUTES,
    isSpillover: false,
  };

  if (!assignment.heure_debut || !assignment.heure_fin) {
    return [fullSegment];
  }

  const startMin = parseTimeToMinutes(assignment.heure_debut);
  const endMin = parseTimeToMinutes(assignment.heure_fin);
  if (startMin === null || endMin === null) {
    return [fullSegment];
  }

  const startAbs =
    assignment.demi_journee === "19-07" && startMin < 420
      ? startMin + 1440
      : startMin;
  const shiftDuration =
    endMin <= startMin ? endMin + 1440 - startMin : endMin - startMin;
  const endAbs = startAbs + shiftDuration;

  const segments: HalfDaySegment[] = [];
  let cur = startAbs;
  while (cur < endAbs) {
    const h = Math.floor((cur - 420) / 720);
    const winStart = 420 + h * 720;
    const winEnd = winStart + HALF_DAY_MINUTES;
    const segEnd = Math.min(endAbs, winEnd);
    const dayOffset = Math.floor(h / 2);
    const isNight = ((h % 2) + 2) % 2 === 1;
    const segDate =
      dayOffset === 0 ? assignment.date : addDaysIso(assignment.date, dayOffset);
    const segDj: DemiJournee = isNight ? "19-07" : "07-19";
    const startOffsetMin = cur - winStart;
    const endOffsetMin = segEnd - winStart;
    const durationMinutes = endOffsetMin - startOffsetMin;

    segments.push({
      date: segDate,
      demiJournee: segDj,
      heureDebut: formatAbsMinutesToHhMm(cur),
      heureFin: formatAbsMinutesToHhMm(segEnd),
      leftPercent: (startOffsetMin / HALF_DAY_MINUTES) * 100,
      widthPercent: (durationMinutes / HALF_DAY_MINUTES) * 100,
      durationMinutes,
      startOffsetMin,
      endOffsetMin,
      isSpillover:
        segDate !== assignment.date || segDj !== assignment.demi_journee,
    });

    cur = segEnd;
  }

  return segments.length > 0 ? segments : [fullSegment];
}

export interface CellEffectiveWorkSummary {
  totalEffectiveMinutes: number;
  overtimeMinutes: number;
}

export interface AssignmentEffectiveDetails {
  effectiveMinutes: number;
  pauseMinutes: number;
  isRest: boolean;
  isAstreinte: boolean;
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

export function computeHalfDayGeometry(
  demiJournee: DemiJournee,
  heureDebut: string | null,
  heureFin: string | null,
): HalfDayGeometry {
  const fullCell: HalfDayGeometry = {
    leftPercent: 0,
    widthPercent: 100,
    durationMinutes: HALF_DAY_MINUTES,
    startOffsetMin: 0,
    endOffsetMin: HALF_DAY_MINUTES,
  };

  if (!heureDebut || !heureFin) {
    return fullCell;
  }

  const startMin = parseTimeToMinutes(heureDebut);
  const endMin = parseTimeToMinutes(heureFin);
  if (startMin === null || endMin === null) {
    return fullCell;
  }

  // Fenêtre absolue en minutes cohérente avec shift_interval (backend)
  // 07-19 : [07:00, 19:00] = [420, 1140]
  // 19-07 : [19:00, J+1 07:00] = [1140, 1860] (débuts avant 07:00 basculés sur J+1 ; débuts 16:00–18:59 restent sur J)
  const winStart = demiJournee === "07-19" ? 420 : 1140;
  const startAbs =
    demiJournee === "19-07" && startMin < 420 ? startMin + 1440 : startMin;
  const shiftDuration =
    endMin <= startMin ? endMin + 1440 - startMin : endMin - startMin;
  const endAbs = startAbs + shiftDuration;

  const clampedStart = clamp(startAbs - winStart, 0, HALF_DAY_MINUTES);
  const clampedEnd = clamp(endAbs - winStart, clampedStart, HALF_DAY_MINUTES);
  const durationMinutes = clampedEnd - clampedStart;

  if (durationMinutes === 0) {
    return fullCell;
  }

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
  const isAstreinte = assignment.categorie === "astreinte";
  const isRest =
    assignment.categorie === "repos" ||
    (!assignment.categorie && Boolean(assignment.est_heure_repos));
  const isCustom = Boolean(assignment.is_manual && !assignment.plan_journalier_id);
  const timeRange =
    assignment.heure_debut && assignment.heure_fin
      ? ` (${assignment.heure_debut.slice(0, 5)}–${assignment.heure_fin.slice(0, 5)})`
      : "";

  if (isRest || isAstreinte) {
    return {
      effectiveMinutes: 0,
      pauseMinutes: 0,
      isRest,
      isAstreinte,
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
    isAstreinte: false,
    isCustom,
    timeRange,
  };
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
