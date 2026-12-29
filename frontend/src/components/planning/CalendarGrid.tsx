import { memo, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import { ArrowDown, ArrowUp } from "lucide-react";
import type {
  DemiJournee,
  PlanningCellAssignment,
  PlanningGrid,
  PlanningGridRow,
  PlanningTransportIndicator,
} from "../../lib/planningApi";
import ShiftBadge from "./ShiftBadge";
import {
  computeAssignmentEffectiveDetails,
  computeCellEffectiveWorkSummary,
  computeGroupDateTimeRange,
  computeHalfDayGeometry,
  formatDurationHours,
  sliceAssignmentToHalfDaySegments,
  type HalfDaySegment,
} from "./slotGeometry";

const STICKY_WIDTH = 362; // 26 (Département) + 96 (Équipe) + 105 (Poste) + 135 (Agent)

const DEMI_JOURNEES: { value: DemiJournee; label: string }[] = [
  { value: "07-19", label: "J" },
  { value: "19-07", label: "N" },
];

const SHORT_WEEKDAYS_FR = ["Dim", "Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"];

interface DayDescriptor {
  iso: string;
  weekdayShort: string;
  dayNum: string;
  shortHeaderDate: string;
  displayDate: string;
  isWeekend: boolean;
  isToday: boolean;
}

function parseIsoDateUtc(iso: string): Date | null {
  const parts = iso.split("-");
  if (parts.length !== 3) return null;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    return null;
  }
  return new Date(Date.UTC(year, month - 1, day));
}

function formatUtcIso(date: Date): string {
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getTodayIsoLocal(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function buildDayList(periodStart: string, periodEnd: string): DayDescriptor[] {
  const start = parseIsoDateUtc(periodStart);
  const end = parseIsoDateUtc(periodEnd);
  if (!start || !end || start.getTime() > end.getTime()) {
    return [];
  }

  const todayIso = getTodayIsoLocal();
  const days: DayDescriptor[] = [];
  const cursor = new Date(start.getTime());

  while (cursor.getTime() <= end.getTime()) {
    const iso = formatUtcIso(cursor);
    const weekday = cursor.getUTCDay();
    const dayNum = String(cursor.getUTCDate()).padStart(2, "0");
    const monthNum = String(cursor.getUTCMonth() + 1).padStart(2, "0");
    const yearNum = cursor.getUTCFullYear();
    const shortYear = String(yearNum).slice(-2);
    const weekdayShort = SHORT_WEEKDAYS_FR[weekday] ?? "";

    days.push({
      iso,
      weekdayShort,
      dayNum,
      shortHeaderDate: `${weekdayShort} ${dayNum}/${monthNum}/${shortYear}`,
      displayDate: `${dayNum}/${monthNum}/${yearNum}`,
      isWeekend: weekday === 0 || weekday === 6,
      isToday: iso === todayIso,
    });

    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }

  return days;
}

export interface CalendarGridProps {
  grid: PlanningGrid;
  onCellClick?: (
    row: PlanningGridRow,
    date: string,
    demiJournee: DemiJournee,
    assignment: PlanningCellAssignment | null,
    existingCellAssignments: PlanningCellAssignment[],
    groupAssignments?: PlanningCellAssignment[],
  ) => void;
  highlightTypeHoraireId?: number | null;
  showTransports?: boolean;
  onTransportClick?: (
    row: PlanningGridRow,
    transport: PlanningTransportIndicator,
  ) => void;
}

interface VisibleSlot {
  day: DayDescriptor;
  slot: { value: DemiJournee; label: string };
  slotIdx: number;
  key: string;
}

interface MergedSpanInfo {
  groupId: string;
  startIdx: number;
  endIdx: number;
  assignments: PlanningCellAssignment[];
}

interface PositionedCellSegment {
  assignment: PlanningCellAssignment;
  segment: HalfDaySegment;
}

interface HoveredTooltipState {
  key: string;
  activeDayIso: string;
  left: number;
  top: number;
  placement: "above" | "below";
  kind: "cell" | "merged";
  rowKey: string;
  day?: DayDescriptor;
  slot?: { value: DemiJournee; label: string };
  cellAssignments?: PlanningCellAssignment[];
  merged?: MergedSpanInfo;
  distinctDays?: DayDescriptor[];
  otherAssignments?: { assignment: PlanningCellAssignment; localIdx: number }[];
}

function getRowKey(row: PlanningGridRow): string {
  return `${row.equipe_id ?? "none"}|${row.is_vacant_placeholder ? (row.equipe_poste_id ?? row.poste_id ?? "none") : "agent"}|${row.user_id}`;
}

function getTeamGroupKey(row: PlanningGridRow): string {
  return `${row.departement_id ?? row.departement_nom ?? ""}|${row.equipe_id ?? row.equipe_nom ?? ""}`;
}

function getDayHeaderTone(day: DayDescriptor, isHoliday: boolean): string {
  if (day.isToday) {
    return isHoliday
      ? "bg-teal-600 text-white ring-2 ring-inset ring-amber-300"
      : "bg-teal-600 text-white";
  }
  if (isHoliday) return "bg-amber-200 text-amber-950";
  if (day.isWeekend) return "bg-slate-200 text-slate-700";
  return "bg-slate-50 text-slate-700";
}

function getSubHeaderTone(day: DayDescriptor, isHoliday: boolean): string {
  if (day.isToday) return "bg-teal-100 text-teal-900";
  if (isHoliday) return "bg-amber-100 text-amber-900";
  if (day.isWeekend) return "bg-slate-200 text-slate-600";
  return "bg-slate-50 text-slate-500";
}

function getCellTone(day: DayDescriptor, isHoliday: boolean): string {
  if (day.isToday) return "bg-teal-100/55";
  if (isHoliday) return "bg-amber-100/75";
  if (day.isWeekend) return "bg-slate-200/50";
  return "bg-white";
}

function formatShortDateDdMm(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}`;
}

function formatSingleTransportTooltip(
  item: PlanningTransportIndicator,
  cellDateIso: string,
): string {
  const direction = item.type === "aller" ? "Vers service" : "Vers domicile";
  const siteHour = item.heure_sur_site ? ` (site ${item.heure_sur_site.slice(0, 5)})` : "";
  const dateNote = item.date !== cellDateIso ? ` le ${formatShortDateDdMm(item.date)}` : "";
  const trajet = item.trajet_nom ? ` — ${item.trajet_nom}` : "";
  const hour = item.heure_estimee ? ` à ${item.heure_estimee.slice(0, 5)}` : "";
  return `${direction}${siteHour}${dateNote} · ${item.arret_navette_nom}${trajet}${hour}`;
}

function computeTooltipPosition(rect: DOMRect): {
  left: number;
  top: number;
  placement: "above" | "below";
} {
  const vw = typeof window !== "undefined" ? window.innerWidth : 1280;
  const rawLeft = rect.left + rect.width / 2;
  const left = Math.max(12, Math.min(vw - 12, rawLeft));
  if (rect.top < 150) {
    return { left, top: rect.bottom + 6, placement: "below" };
  }
  return { left, top: rect.top - 6, placement: "above" };
}

function detectMergedSpans(
  rowAssignments: PlanningCellAssignment[],
  slotIndexByKey: Map<string, number>,
): Map<number, MergedSpanInfo> {
  const groups = new Map<string, { indices: number[]; assignments: PlanningCellAssignment[] }>();

  for (const a of rowAssignments) {
    if (!a.custom_group_id) continue;
    const idx = slotIndexByKey.get(`${a.date}|${a.demi_journee}`);
    if (idx === undefined) continue;
    const entry = groups.get(a.custom_group_id);
    if (entry) {
      entry.indices.push(idx);
      entry.assignments.push(a);
    } else {
      groups.set(a.custom_group_id, { indices: [idx], assignments: [a] });
    }
  }

  const candidates: MergedSpanInfo[] = [];
  for (const [groupId, entry] of groups.entries()) {
    const uniqueSorted = [...new Set(entry.indices)].sort((x, y) => x - y);
    if (uniqueSorted.length < 2) continue;
    let isConsecutive = true;
    for (let i = 1; i < uniqueSorted.length; i += 1) {
      if (uniqueSorted[i] !== uniqueSorted[i - 1] + 1) {
        isConsecutive = false;
        break;
      }
    }
    if (!isConsecutive) continue;

    const sortedAssignments = [...entry.assignments].sort((a, b) => {
      const idxA = slotIndexByKey.get(`${a.date}|${a.demi_journee}`) ?? 0;
      const idxB = slotIndexByKey.get(`${b.date}|${b.demi_journee}`) ?? 0;
      if (idxA !== idxB) return idxA - idxB;
      return (a.heure_debut ?? "").localeCompare(b.heure_debut ?? "");
    });

    candidates.push({
      groupId,
      startIdx: uniqueSorted[0],
      endIdx: uniqueSorted[uniqueSorted.length - 1],
      assignments: sortedAssignments,
    });
  }

  // Repli sécurisé : si deux groupes multi-cellules se chevauchent, ne pas fusionner ceux en conflit
  const nonOverlapping = candidates.filter((cand) =>
    candidates.every(
      (other) =>
        other.groupId === cand.groupId ||
        other.endIdx < cand.startIdx ||
        other.startIdx > cand.endIdx,
    ),
  );

  const byStartIdx = new Map<number, MergedSpanInfo>();
  for (const span of nonOverlapping) {
    byStartIdx.set(span.startIdx, span);
  }
  return byStartIdx;
}

function renderTransportBadgeItem(
  tr: PlanningTransportIndicator,
  row: PlanningGridRow,
  cellDateIso: string,
  onTransportClick?: (row: PlanningGridRow, transport: PlanningTransportIndicator) => void,
) {
  const isAller = tr.type === "aller";
  const tooltipText = formatSingleTransportTooltip(tr, cellDateIso);
  const badgeClass = isAller
    ? "bg-emerald-600 text-white hover:bg-emerald-700"
    : "bg-amber-600 text-white hover:bg-amber-700";
  const icon = isAller ? (
    <ArrowUp className="h-2.5 w-2.5" aria-hidden="true" />
  ) : (
    <ArrowDown className="h-2.5 w-2.5" aria-hidden="true" />
  );
  if (row.can_edit && onTransportClick) {
    return (
      <button
        key={tr.id}
        type="button"
        data-testid="transport-indicator"
        data-transport-type={tr.type}
        title={tooltipText}
        aria-label={tooltipText}
        onClick={(event) => {
          event.stopPropagation();
          onTransportClick(row, tr);
        }}
        className={`inline-flex h-3.5 w-3.5 items-center justify-center rounded-full shadow-sm focus:outline-none focus:ring-1 focus:ring-blue-500 ${badgeClass}`}
      >
        {icon}
      </button>
    );
  }
  return (
    <span
      key={tr.id}
      data-testid="transport-indicator"
      data-transport-type={tr.type}
      title={tooltipText}
      aria-label={tooltipText}
      className={`inline-flex h-3.5 w-3.5 items-center justify-center rounded-full shadow-sm ${badgeClass}`}
    >
      {icon}
    </span>
  );
}

function CalendarGrid({
  grid,
  onCellClick,
  highlightTypeHoraireId = null,
  showTransports = false,
  onTransportClick,
}: CalendarGridProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const targetDayThRef = useRef<HTMLTableCellElement | null>(null);
  const [hovered, setHovered] = useState<HoveredTooltipState | null>(null);

  const clearTooltip = useCallback(() => {
    setHovered(null);
  }, []);

  const handleCellClick = useCallback(
    (
      row: PlanningGridRow,
      date: string,
      demiJournee: DemiJournee,
      assignment: PlanningCellAssignment | null,
      existingCellAssignments: PlanningCellAssignment[],
      groupAssignments?: PlanningCellAssignment[],
    ) => {
      setHovered(null);
      onCellClick?.(row, date, demiJournee, assignment, existingCellAssignments, groupAssignments);
    },
    [onCellClick],
  );

  useEffect(() => {
    setHovered(null);
  }, [grid]);

  useEffect(() => {
    const container = containerRef.current;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setHovered(null);
      }
    };
    window.addEventListener("scroll", clearTooltip, { passive: true });
    window.addEventListener("keydown", onKeyDown);
    if (container) {
      container.addEventListener("scroll", clearTooltip, { passive: true });
    }
    return () => {
      window.removeEventListener("scroll", clearTooltip);
      window.removeEventListener("keydown", onKeyDown);
      if (container) {
        container.removeEventListener("scroll", clearTooltip);
      }
    };
  }, [clearTooltip]);

  const todayIso = useMemo(() => getTodayIsoLocal(), []);

  const days = useMemo(
    () => buildDayList(grid.period_start, grid.period_end),
    [grid.period_start, grid.period_end],
  );

  const visibleSlots = useMemo<VisibleSlot[]>(() => {
    const result: VisibleSlot[] = [];
    let idx = 0;
    for (const day of days) {
      for (const slot of DEMI_JOURNEES) {
        result.push({
          day,
          slot,
          slotIdx: idx,
          key: `${day.iso}|${slot.value}`,
        });
        idx += 1;
      }
    }
    return result;
  }, [days]);

  const slotIndexByKey = useMemo(() => {
    const map = new Map<string, number>();
    for (const vs of visibleSlots) {
      map.set(vs.key, vs.slotIdx);
    }
    return map;
  }, [visibleSlots]);

  const targetDayIso = useMemo(() => {
    const todayDay = days.find((d) => d.isToday);
    return todayDay ? todayDay.iso : null;
  }, [days]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    if (!targetDayIso) {
      container.scrollLeft = 0;
      return;
    }

    const th = targetDayThRef.current;
    if (!th) return;

    const scrollLeft = Math.max(
      0,
      th.offsetLeft - STICKY_WIDTH - (container.clientWidth - STICKY_WIDTH - th.offsetWidth) / 2,
    );
    container.scrollLeft = scrollLeft;
  }, [grid.period, grid.period_start, grid.period_end, grid.reference_date, grid.rows.length, targetDayIso]);

  const holidaysByIso = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const holiday of grid.holidays ?? []) {
      const existing = map.get(holiday.date);
      if (existing) {
        existing.push(holiday.nom);
      } else {
        map.set(holiday.date, [holiday.nom]);
      }
    }
    return map;
  }, [grid.holidays]);

  const rowAssignmentMaps = useMemo(() => {
    const maps = new Map<string, Map<string, PlanningCellAssignment[]>>();
    for (const row of grid.rows) {
      const rowKey = getRowKey(row);
      const cellMap = new Map<string, PlanningCellAssignment[]>();
      for (const assignment of row.assignments) {
        const key = `${assignment.date}|${assignment.demi_journee}`;
        const existing = cellMap.get(key);
        if (existing) {
          existing.push(assignment);
        } else {
          cellMap.set(key, [assignment]);
        }
      }
      maps.set(rowKey, cellMap);
    }
    return maps;
  }, [grid.rows]);

  const rowSegmentMaps = useMemo(() => {
    const maps = new Map<string, Map<string, PositionedCellSegment[]>>();
    for (const row of grid.rows) {
      const rowKey = getRowKey(row);
      const segMap = new Map<string, PositionedCellSegment[]>();
      for (const assignment of row.assignments) {
        for (const segment of sliceAssignmentToHalfDaySegments(assignment)) {
          const key = `${segment.date}|${segment.demiJournee}`;
          const existing = segMap.get(key);
          if (existing) {
            existing.push({ assignment, segment });
          } else {
            segMap.set(key, [{ assignment, segment }]);
          }
        }
      }
      maps.set(rowKey, segMap);
    }
    return maps;
  }, [grid.rows]);

  const rowDayMaps = useMemo(() => {
    const maps = new Map<string, Map<string, PlanningCellAssignment[]>>();
    for (const row of grid.rows) {
      const rowKey = getRowKey(row);
      const dayMap = new Map<string, PlanningCellAssignment[]>();
      for (const assignment of row.assignments) {
        const existing = dayMap.get(assignment.date);
        if (existing) {
          existing.push(assignment);
        } else {
          dayMap.set(assignment.date, [assignment]);
        }
      }
      maps.set(rowKey, dayMap);
    }
    return maps;
  }, [grid.rows]);

  const rowMergedSpans = useMemo(() => {
    const map = new Map<string, Map<number, MergedSpanInfo>>();
    for (const row of grid.rows) {
      map.set(getRowKey(row), detectMergedSpans(row.assignments, slotIndexByKey));
    }
    return map;
  }, [grid.rows, slotIndexByKey]);

  const rowTransportSlotMaps = useMemo(() => {
    const maps = new Map<string, Map<string, PlanningTransportIndicator[]>>();
    for (const row of grid.rows) {
      const list = row.transports;
      if (!list || list.length === 0) continue;
      const bySlot = new Map<string, PlanningTransportIndicator[]>();
      for (const item of list) {
        const anchorDate = item.display_date ?? item.date;
        const anchorSlot = item.display_demi_journee ?? "07-19";
        const key = `${anchorDate}|${anchorSlot}`;
        const existing = bySlot.get(key);
        if (existing) {
          existing.push(item);
        } else {
          bySlot.set(key, [item]);
        }
      }
      maps.set(getRowKey(row), bySlot);
    }
    return maps;
  }, [grid.rows]);

  const deptRowSpans = useMemo(() => {
    const spans = new Map<number, { show: boolean; rowSpan: number; label: string }>();
    let i = 0;
    while (i < grid.rows.length) {
      const current = grid.rows[i];
      const groupKey = current.departement_id ?? current.departement_nom ?? "";
      let j = i + 1;
      while (j < grid.rows.length) {
        const next = grid.rows[j];
        const nextKey = next.departement_id ?? next.departement_nom ?? "";
        if (nextKey !== groupKey) break;
        j += 1;
      }
      const label = current.departement_nom ?? "—";
      spans.set(i, { show: true, rowSpan: j - i, label });
      for (let k = i + 1; k < j; k += 1) {
        spans.set(k, { show: false, rowSpan: 0, label });
      }
      i = j;
    }
    return spans;
  }, [grid.rows]);

  const tableElement = useMemo(() => {
    if (grid.rows.length === 0) return null;
    return (
      <table className="w-max min-w-full border-separate border-spacing-0 text-left text-xs">
        <thead className="sticky top-0 z-30 bg-white">
          <tr>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-0 z-40 w-[26px] min-w-[26px] max-w-[26px] border-b border-b-slate-300 border-r border-r-slate-200 bg-slate-50 px-0 py-1 font-semibold text-slate-700 align-bottom"
            >
              <span className="sr-only">Département</span>
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[26px] z-40 w-[96px] min-w-[96px] max-w-[96px] border-b border-b-slate-300 border-r border-r-slate-200 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Équipe
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[122px] z-40 w-[105px] min-w-[105px] max-w-[105px] border-b border-b-slate-300 border-r border-r-slate-200 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Poste
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[227px] z-40 w-[135px] min-w-[135px] max-w-[135px] border-b border-b-slate-300 border-r-2 border-r-slate-300 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Agent
            </th>

            {days.map((day) => {
              const holidayNames = holidaysByIso.get(day.iso);
              const isHoliday = Boolean(holidayNames && holidayNames.length > 0);
              const headerTone = getDayHeaderTone(day, isHoliday);
              const title = isHoliday ? `Jour férié : ${holidayNames?.join(", ")}` : undefined;

              return (
                <th
                  key={day.iso}
                  ref={targetDayIso !== null && day.iso === targetDayIso ? targetDayThRef : undefined}
                  scope="colgroup"
                  colSpan={2}
                  title={title}
                  className={`border-b border-b-slate-200 border-r border-r-slate-300 px-1 py-1 text-center text-[10px] font-semibold whitespace-nowrap ${headerTone}`}
                >
                  {day.shortHeaderDate}
                </th>
              );
            })}
          </tr>

          <tr>
            {days.map((day) => {
              const holidayNames = holidaysByIso.get(day.iso);
              const isHoliday = Boolean(holidayNames && holidayNames.length > 0);
              const holidayTitle = isHoliday
                ? `Jour férié : ${holidayNames?.join(", ")}`
                : undefined;

              return DEMI_JOURNEES.map((slot, slotIdx) => {
                const subTone = getSubHeaderTone(day, isHoliday);
                const borderClass =
                  slotIdx === 1
                    ? "border-r border-r-slate-300"
                    : "border-r border-r-slate-200";

                return (
                  <th
                    key={`${day.iso}|${slot.value}`}
                    scope="col"
                    title={holidayTitle ? `${slot.value} — ${holidayTitle}` : slot.value}
                    className={`w-[44px] min-w-[44px] border-b border-b-slate-300 ${borderClass} px-0.5 py-0.5 text-center text-[10px] font-medium ${subTone}`}
                  >
                    {slot.label}
                  </th>
                );
              });
            })}
          </tr>
        </thead>

        <tbody onMouseLeave={clearTooltip}>
          {grid.rows.map((row, rowIndex) => {
            const rowKey = getRowKey(row);
            const cellMap = rowAssignmentMaps.get(rowKey);
            const segmentMap = rowSegmentMaps.get(rowKey);
            const mergedSpans = rowMergedSpans.get(rowKey);
            const transportSlotMap = rowTransportSlotMaps.get(rowKey);
            const fullName = `${row.prenom} ${row.nom}`;
            const deptSpan = deptRowSpans.get(rowIndex);
            const isLastOfTeam =
              rowIndex < grid.rows.length - 1 &&
              getTeamGroupKey(grid.rows[rowIndex + 1]) !== getTeamGroupKey(row);
            const rowBottomBorder = isLastOfTeam
              ? "border-b-2 border-b-slate-300"
              : "border-b border-b-slate-200";

            const renderedCells = [];
            let vsIdx = 0;
            while (vsIdx < visibleSlots.length) {
              const merged = mergedSpans?.get(vsIdx);
              if (merged) {
                const K = merged.endIdx - merged.startIdx + 1;
                const totalSpanMin = K * 720;
                const groupAssignments = merged.assignments;
                const first = groupAssignments[0];
                const last = groupAssignments[groupAssignments.length - 1];
                const firstIdx = slotIndexByKey.get(`${first.date}|${first.demi_journee}`) ?? merged.startIdx;
                const lastIdx = slotIndexByKey.get(`${last.date}|${last.demi_journee}`) ?? merged.endIdx;
                const firstGeom = computeHalfDayGeometry(
                  first.demi_journee,
                  first.heure_debut,
                  first.heure_fin,
                );
                const lastGeom = computeHalfDayGeometry(
                  last.demi_journee,
                  last.heure_debut,
                  last.heure_fin,
                );
                const startMin = (firstIdx - merged.startIdx) * 720 + firstGeom.startOffsetMin;
                const endMin = (lastIdx - merged.startIdx) * 720 + lastGeom.endOffsetMin;
                const leftPercent = (startMin / totalSpanMin) * 100;
                const widthPercent = Math.max(0, ((endMin - startMin) / totalSpanMin) * 100);
                const effectivePx = (widthPercent / 100) * (K * 42);

                const groupShowYellowDot = groupAssignments.some(
                  (a) => a.is_manual && !a.plan_journalier_id,
                );
                const isGroupDimmed =
                  highlightTypeHoraireId !== null &&
                  first.type_horaire_id !== highlightTypeHoraireId;

                // Collecter les autres segments ne faisant pas partie de ce groupe sur [startIdx..endIdx]
                const otherSegments: {
                  assignment: PlanningCellAssignment;
                  segment: HalfDaySegment;
                  localIdx: number;
                }[] = [];
                const otherAssignments: { assignment: PlanningCellAssignment; localIdx: number }[] = [];
                const seenOtherIds = new Set<number>();
                const distinctDays: DayDescriptor[] = [];
                const seenDayIso = new Set<string>();
                for (let s = merged.startIdx; s <= merged.endIdx; s += 1) {
                  const slotItem = visibleSlots[s];
                  if (!seenDayIso.has(slotItem.day.iso)) {
                    seenDayIso.add(slotItem.day.iso);
                    distinctDays.push(slotItem.day);
                  }
                  const segList = segmentMap?.get(slotItem.key) ?? [];
                  for (const { assignment: item, segment } of segList) {
                    if (item.custom_group_id !== merged.groupId) {
                      otherSegments.push({
                        assignment: item,
                        segment,
                        localIdx: s - merged.startIdx,
                      });
                      if (!seenOtherIds.has(item.id)) {
                        seenOtherIds.add(item.id);
                        otherAssignments.push({
                          assignment: item,
                          localIdx: s - merged.startIdx,
                        });
                      }
                    }
                  }
                }

                const endSlot = visibleSlots[merged.endIdx];
                const borderClass =
                  endSlot.slot.value === "19-07"
                    ? "border-r border-r-slate-300"
                    : "border-r border-r-slate-200";
                const firstDay = visibleSlots[merged.startIdx].day;
                const cellTone = getCellTone(firstDay, holidaysByIso.has(firstDay.iso));
                const groupAriaLabel = `${fullName} - ${firstDay.displayDate} - ${first.demi_journee} - ${first.type_horaire_code} (${K} demi-journées)`;
                const groupZClass =
                  first.type_horaire_code.toUpperCase() === "HS" ? "z-[15]" : "z-10";
                const mergedCellKey = `${rowKey}|merged|${merged.groupId}|${merged.startIdx}`;

                const resolveMergedActiveDayIso = (
                  clientX: number,
                  rect: DOMRect,
                ): string => {
                  if (rect.width > 0) {
                    const offset = Math.max(
                      0,
                      Math.min(K - 1, Math.floor(((clientX - rect.left) / rect.width) * K)),
                    );
                    return visibleSlots[merged.startIdx + offset].day.iso;
                  }
                  return distinctDays[0]?.iso ?? firstDay.iso;
                };

                renderedCells.push(
                  <td
                    key={mergedCellKey}
                    colSpan={K}
                    data-merged-span={K}
                    onMouseEnter={(event) => {
                      const rect = event.currentTarget.getBoundingClientRect();
                      const pos = computeTooltipPosition(rect);
                      const activeDayIso = resolveMergedActiveDayIso(event.clientX, rect);
                      setHovered({
                        key: mergedCellKey,
                        activeDayIso,
                        left: pos.left,
                        top: pos.top,
                        placement: pos.placement,
                        kind: "merged",
                        rowKey,
                        merged,
                        distinctDays,
                        otherAssignments,
                      });
                    }}
                    onMouseMove={(event) => {
                      const rect = event.currentTarget.getBoundingClientRect();
                      const nextDayIso = resolveMergedActiveDayIso(event.clientX, rect);
                      setHovered((prev) => {
                        if (prev && prev.key === mergedCellKey && prev.activeDayIso === nextDayIso) {
                          return prev;
                        }
                        const pos = computeTooltipPosition(rect);
                        return {
                          key: mergedCellKey,
                          activeDayIso: nextDayIso,
                          left: pos.left,
                          top: pos.top,
                          placement: pos.placement,
                          kind: "merged",
                          rowKey,
                          merged,
                          distinctDays,
                          otherAssignments,
                        };
                      });
                    }}
                    onMouseLeave={clearTooltip}
                    className={`group/cell relative ${rowBottomBorder} ${borderClass} ${cellTone} p-0.5 align-middle`}
                  >
                    <div className="relative h-[22px] w-full">
                      {showTransports &&
                        Array.from({ length: K }, (_, localIdx) => {
                          const slotItem = visibleSlots[merged.startIdx + localIdx];
                          const slotTransports = transportSlotMap?.get(slotItem.key) ?? [];
                          if (slotTransports.length === 0) return null;
                          const slotAller = slotTransports.filter((t) => t.type === "aller");
                          const slotRetour = slotTransports.filter((t) => t.type === "retour");
                          return (
                            <span key={`tr-${slotItem.key}`}>
                              {slotAller.length > 0 && (
                                <div
                                  data-testid="transport-slot-aller"
                                  style={{ left: `${(localIdx / K) * 100}%` }}
                                  className="pointer-events-auto absolute top-0 z-[19] flex items-center gap-0.5"
                                >
                                  {slotAller.map((tr) =>
                                    renderTransportBadgeItem(
                                      tr,
                                      row,
                                      slotItem.day.iso,
                                      onTransportClick,
                                    ),
                                  )}
                                </div>
                              )}
                              {slotRetour.length > 0 && (
                                <div
                                  data-testid="transport-slot-retour"
                                  style={{ right: `${((K - 1 - localIdx) / K) * 100}%` }}
                                  className="pointer-events-auto absolute top-0 z-[19] flex items-center gap-0.5"
                                >
                                  {slotRetour.map((tr) =>
                                    renderTransportBadgeItem(
                                      tr,
                                      row,
                                      slotItem.day.iso,
                                      onTransportClick,
                                    ),
                                  )}
                                </div>
                              )}
                            </span>
                          );
                        })}
                      {onCellClick && row.can_edit && (
                        <button
                          type="button"
                          aria-label={`${fullName} - ${firstDay.displayDate} - ${first.demi_journee} - Ajouter sur zone libre`}
                          onClick={() =>
                            handleCellClick(
                              row,
                              first.date,
                              first.demi_journee,
                              null,
                              cellMap?.get(`${first.date}|${first.demi_journee}`) ?? [],
                            )
                          }
                          className="absolute inset-0 z-0 rounded hover:bg-slate-200/50 focus:outline-none focus:ring-1 focus:ring-blue-500"
                        />
                      )}

                      {onCellClick ? (
                        <button
                          type="button"
                          aria-label={groupAriaLabel}
                          style={{
                            left: `${leftPercent}%`,
                            width: `${widthPercent}%`,
                            minWidth: "4px",
                          }}
                          onClick={() =>
                            handleCellClick(
                              row,
                              first.date,
                              first.demi_journee,
                              first,
                              groupAssignments,
                              groupAssignments,
                            )
                          }
                          className={`absolute inset-y-0 ${groupZClass} px-[0.5px] rounded-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset`}
                        >
                          <ShiftBadge
                            assignment={first}
                            dimmed={isGroupDimmed}
                            widthPercent={widthPercent}
                            effectivePx={effectivePx}
                            showYellowDot={groupShowYellowDot}
                            disableNativeTitle
                          />
                        </button>
                      ) : (
                        <div
                          aria-label={groupAriaLabel}
                          style={{
                            left: `${leftPercent}%`,
                            width: `${widthPercent}%`,
                            minWidth: "4px",
                          }}
                          className={`absolute inset-y-0 ${groupZClass} px-[0.5px]`}
                        >
                          <ShiftBadge
                            assignment={first}
                            dimmed={isGroupDimmed}
                            widthPercent={widthPercent}
                            effectivePx={effectivePx}
                            showYellowDot={groupShowYellowDot}
                            disableNativeTitle
                          />
                        </div>
                      )}

                      {otherSegments.map(({ assignment: other, segment, localIdx }) => {
                        const oLeft = ((localIdx * 720 + segment.startOffsetMin) / totalSpanMin) * 100;
                        const oWidth = (segment.durationMinutes / totalSpanMin) * 100;
                        const oPx = (oWidth / 100) * (K * 42);
                        const oDimmed =
                          highlightTypeHoraireId !== null &&
                          other.type_horaire_id !== highlightTypeHoraireId;
                        const oZClass =
                          other.type_horaire_code.toUpperCase() === "HS" ? "z-[15]" : "z-10";
                        const oSlotDay = visibleSlots[merged.startIdx + localIdx].day;
                        const oSlotDj = visibleSlots[merged.startIdx + localIdx].slot.value;
                        const oCellList = cellMap?.get(`${other.date}|${other.demi_journee}`) ?? [other];
                        const oAria = segment.isSpillover
                          ? `${fullName} - ${oSlotDay.displayDate} - ${oSlotDj} - ${other.type_horaire_code} (${segment.heureDebut}–${segment.heureFin})`
                          : `${fullName} - ${oSlotDay.displayDate} - ${other.demi_journee} - ${other.type_horaire_code}`;
                        const oKey = `${other.id}-${segment.date}-${segment.demiJournee}-${segment.startOffsetMin}`;
                        const oStyle: CSSProperties = {
                          left: `${oLeft}%`,
                          width: `${oWidth}%`,
                          minWidth: segment.widthPercent < 10 ? "2px" : "4px",
                        };

                        if (onCellClick) {
                          return (
                            <button
                              key={oKey}
                              type="button"
                              aria-label={oAria}
                              style={oStyle}
                              onClick={() => {
                                const peerGroup = other.custom_group_id
                                  ? row.assignments.filter(
                                      (a) => a.custom_group_id === other.custom_group_id,
                                    )
                                  : [];
                                handleCellClick(
                                  row,
                                  other.date,
                                  other.demi_journee,
                                  other,
                                  oCellList,
                                  peerGroup.length >= 2 ? peerGroup : undefined,
                                );
                              }}
                              className={`absolute inset-y-0 ${oZClass} px-[0.5px] rounded-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset`}
                            >
                              <ShiftBadge
                                assignment={other}
                                dimmed={oDimmed}
                                widthPercent={oWidth}
                                effectivePx={oPx}
                                showYellowDot={segment.isSpillover ? false : undefined}
                                disableNativeTitle
                              />
                            </button>
                          );
                        }

                        return (
                          <div
                            key={oKey}
                            aria-label={oAria}
                            style={oStyle}
                            className={`absolute inset-y-0 ${oZClass} px-[0.5px]`}
                          >
                            <ShiftBadge
                              assignment={other}
                              dimmed={oDimmed}
                              widthPercent={oWidth}
                              effectivePx={oPx}
                              showYellowDot={segment.isSpillover ? false : undefined}
                              disableNativeTitle
                            />
                          </div>
                        );
                      })}
                    </div>
                  </td>,
                );

                vsIdx = merged.endIdx + 1;
                continue;
              }

              const { day, slot } = visibleSlots[vsIdx];
              const isHoliday = holidaysByIso.has(day.iso);
              const cellSlotKey = `${day.iso}|${slot.value}`;
              const nativeCellAssignments = cellMap?.get(cellSlotKey) ?? [];
              const cellSegments = segmentMap?.get(cellSlotKey) ?? [];
              const seenTooltipIds = new Set<number>();
              const tooltipCellAssignments: PlanningCellAssignment[] = [];
              for (const { assignment } of cellSegments) {
                if (!seenTooltipIds.has(assignment.id)) {
                  seenTooltipIds.add(assignment.id);
                  tooltipCellAssignments.push(assignment);
                }
              }
              const cellKey = `${rowKey}|${day.iso}|${slot.value}`;
              const cellTransports = showTransports
                ? (transportSlotMap?.get(cellSlotKey) ?? [])
                : [];
              const allerTransports = cellTransports.filter((t) => t.type === "aller");
              const retourTransports = cellTransports.filter((t) => t.type === "retour");

              const cellTone = getCellTone(day, isHoliday);
              const borderClass =
                slot.value === "19-07"
                  ? "border-r border-r-slate-300"
                  : "border-r border-r-slate-200";

              renderedCells.push(
                <td
                  key={cellKey}
                  onMouseEnter={(event) => {
                    const rect = event.currentTarget.getBoundingClientRect();
                    const pos = computeTooltipPosition(rect);
                    setHovered({
                      key: cellKey,
                      activeDayIso: day.iso,
                      left: pos.left,
                      top: pos.top,
                      placement: pos.placement,
                      kind: "cell",
                      rowKey,
                      day,
                      slot,
                      cellAssignments: tooltipCellAssignments,
                    });
                  }}
                  onMouseLeave={clearTooltip}
                  className={`group/cell relative w-[44px] min-w-[44px] ${rowBottomBorder} ${borderClass} ${cellTone} p-0.5 align-middle`}
                >
                  {allerTransports.length > 0 && (
                    <div
                      data-testid="transport-slot-aller"
                      className="pointer-events-auto absolute top-0 left-0 z-[19] flex items-center gap-0.5"
                    >
                      {allerTransports.map((tr) =>
                        renderTransportBadgeItem(tr, row, day.iso, onTransportClick),
                      )}
                    </div>
                  )}
                  {retourTransports.length > 0 && (
                    <div
                      data-testid="transport-slot-retour"
                      className="pointer-events-auto absolute top-0 right-0 z-[19] flex items-center gap-0.5"
                    >
                      {retourTransports.map((tr) =>
                        renderTransportBadgeItem(tr, row, day.iso, onTransportClick),
                      )}
                    </div>
                  )}
                  {cellSegments.length === 0 ? (
                    onCellClick ? (
                      <button
                        type="button"
                        aria-label={`${fullName} - ${day.displayDate} - ${slot.value} - Vide`}
                        onClick={() => handleCellClick(row, day.iso, slot.value, null, [])}
                        className="flex min-h-[22px] w-full items-center justify-center rounded hover:bg-slate-200/60 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset transition-colors"
                      >
                        <span className="sr-only">Vide</span>
                      </button>
                    ) : (
                      <div
                        aria-label={`${fullName} - ${day.displayDate} - ${slot.value} - Vide`}
                        className="flex min-h-[22px] w-full items-center justify-center"
                      />
                    )
                  ) : (
                    <div className="relative h-[22px] w-full">
                      {onCellClick && row.can_edit && (
                        <button
                          type="button"
                          aria-label={`${fullName} - ${day.displayDate} - ${slot.value} - Ajouter sur zone libre`}
                          onClick={() =>
                            handleCellClick(row, day.iso, slot.value, null, nativeCellAssignments)
                          }
                          className="absolute inset-0 z-0 rounded hover:bg-slate-200/50 focus:outline-none focus:ring-1 focus:ring-blue-500"
                        />
                      )}

                      {cellSegments.map(({ assignment, segment }) => {
                        const isDimmed =
                          highlightTypeHoraireId !== null &&
                          assignment.type_horaire_id !== highlightTypeHoraireId;
                        const ariaLabel = segment.isSpillover
                          ? `${fullName} - ${day.displayDate} - ${slot.value} - ${assignment.type_horaire_code} (${segment.heureDebut}–${segment.heureFin})`
                          : `${fullName} - ${day.displayDate} - ${slot.value} - ${assignment.type_horaire_code}`;
                        const zClass =
                          assignment.type_horaire_code.toUpperCase() === "HS"
                            ? "z-[15]"
                            : "z-10";
                        const segKey = `${assignment.id}-${segment.date}-${segment.demiJournee}-${segment.startOffsetMin}`;
                        const badgePositionStyle: CSSProperties =
                          segment.endOffsetMin === 720 && segment.widthPercent < 10
                            ? { right: "0%", width: `${segment.widthPercent}%`, minWidth: "2px" }
                            : {
                                left: `${segment.leftPercent}%`,
                                width: `${segment.widthPercent}%`,
                                minWidth: segment.widthPercent < 10 ? "2px" : "4px",
                              };

                        if (onCellClick) {
                          return (
                            <button
                              key={segKey}
                              type="button"
                              aria-label={ariaLabel}
                              style={badgePositionStyle}
                              onClick={() => {
                                const peerGroup = assignment.custom_group_id
                                  ? row.assignments.filter(
                                      (a) => a.custom_group_id === assignment.custom_group_id,
                                    )
                                  : [];
                                const originCellAssignments =
                                  cellMap?.get(`${assignment.date}|${assignment.demi_journee}`) ?? [
                                    assignment,
                                  ];
                                handleCellClick(
                                  row,
                                  assignment.date,
                                  assignment.demi_journee,
                                  assignment,
                                  originCellAssignments,
                                  peerGroup.length >= 2 ? peerGroup : undefined,
                                );
                              }}
                              className={`absolute inset-y-0 ${zClass} px-[0.5px] rounded-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset`}
                            >
                              <ShiftBadge
                                assignment={assignment}
                                dimmed={isDimmed}
                                widthPercent={segment.widthPercent}
                                showYellowDot={segment.isSpillover ? false : undefined}
                                disableNativeTitle
                              />
                            </button>
                          );
                        }

                        return (
                          <div
                            key={segKey}
                            aria-label={ariaLabel}
                            style={badgePositionStyle}
                            className={`absolute inset-y-0 ${zClass} px-[0.5px]`}
                          >
                            <ShiftBadge
                              assignment={assignment}
                              dimmed={isDimmed}
                              widthPercent={segment.widthPercent}
                              showYellowDot={segment.isSpillover ? false : undefined}
                              disableNativeTitle
                            />
                          </div>
                        );
                      })}

                      {onCellClick && row.can_edit && (
                        <button
                          type="button"
                          aria-label={`Ajouter un créneau pour ${fullName} - ${day.displayDate} - ${slot.value}`}
                          onClick={() =>
                            handleCellClick(row, day.iso, slot.value, null, nativeCellAssignments)
                          }
                          className={`absolute right-0 ${
                            retourTransports.length > 0 ? "bottom-0" : "top-1/2 -translate-y-1/2"
                          } z-[18] inline-flex h-[16px] w-[14px] items-center justify-center rounded border border-dashed border-slate-400 bg-white/95 text-[10px] font-bold leading-none text-slate-600 opacity-0 group-hover/cell:opacity-100 focus:opacity-100 hover:border-blue-500 hover:bg-blue-50 hover:text-blue-700 transition-opacity focus:outline-none focus:ring-1 focus:ring-blue-500`}
                        >
                          +
                        </button>
                      )}
                    </div>
                  )}
                </td>,
              );

              vsIdx += 1;
            }

            const deptBottomBorder =
              deptSpan?.show && rowIndex + deptSpan.rowSpan < grid.rows.length
                ? "border-b-2 border-b-slate-300"
                : "border-b border-b-slate-200";

            const hasTodayAller =
              showTransports &&
              !row.is_vacant_placeholder &&
              (row.transports ?? []).some(
                (tr) => tr.statut !== "annule" && tr.date === todayIso && tr.type === "aller",
              );
            const hasTodayRetour =
              showTransports &&
              !row.is_vacant_placeholder &&
              (row.transports ?? []).some(
                (tr) => tr.statut !== "annule" && tr.date === todayIso && tr.type === "retour",
              );
            let agentBgClass = "bg-white";
            let todayTransportAttr: "aller" | "retour" | "both" | undefined;
            let todayTransportSuffix = "";
            if (hasTodayAller && hasTodayRetour) {
              agentBgClass = "bg-gradient-to-r from-emerald-100 to-orange-100";
              todayTransportAttr = "both";
              todayTransportSuffix = " · Arrivée et départ aujourd'hui";
            } else if (hasTodayAller) {
              agentBgClass = "bg-emerald-100";
              todayTransportAttr = "aller";
              todayTransportSuffix = " · Arrive aujourd'hui";
            } else if (hasTodayRetour) {
              agentBgClass = "bg-orange-100";
              todayTransportAttr = "retour";
              todayTransportSuffix = " · Part aujourd'hui";
            }

            return (
              <tr
                key={rowKey}
                data-team-boundary={isLastOfTeam ? "true" : undefined}
                className="group hover:bg-slate-50/60"
              >
                {deptSpan?.show && (
                  <td
                    rowSpan={deptSpan.rowSpan}
                    title={row.departement_nom ?? undefined}
                    className={`sticky left-0 z-20 w-[26px] min-w-[26px] max-w-[26px] ${deptBottomBorder} border-r border-r-slate-200 bg-slate-50 px-0 py-0.5 text-center align-middle`}
                  >
                    <div className="mx-auto flex items-center justify-center">
                      <span
                        style={{ maxHeight: `${Math.max(18, deptSpan.rowSpan * 26 - 4)}px` }}
                        className="block overflow-hidden text-ellipsis whitespace-nowrap [writing-mode:vertical-rl] rotate-180 text-[10px] font-semibold uppercase tracking-wider text-slate-400 select-none leading-none"
                      >
                        {deptSpan.label}
                      </span>
                    </div>
                  </td>
                )}

                <td
                  title={row.equipe_nom ?? ""}
                  className={`sticky left-[26px] z-20 w-[96px] min-w-[96px] max-w-[96px] ${rowBottomBorder} border-r border-r-slate-200 bg-white px-2 py-0.5 text-slate-700`}
                >
                  <div className="flex items-center gap-1 min-w-0">
                    {row.equipe_couleur && (
                      <span
                        aria-hidden="true"
                        className="h-2 w-2 shrink-0 rounded-full border border-black/10"
                        style={{ backgroundColor: row.equipe_couleur }}
                      />
                    )}
                    <span className="truncate text-[11px]">{row.equipe_nom ?? "—"}</span>
                  </div>
                </td>

                <td
                  title={row.poste_nom ?? ""}
                  className={`sticky left-[122px] z-20 w-[105px] min-w-[105px] max-w-[105px] ${rowBottomBorder} border-r border-r-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 truncate`}
                >
                  {row.poste_nom ?? "—"}
                </td>

                <td
                  data-today-transport={todayTransportAttr}
                  title={`${fullName} (${row.matricule})${todayTransportSuffix}`}
                  className={`sticky left-[227px] z-20 w-[135px] min-w-[135px] max-w-[135px] ${rowBottomBorder} border-r-2 border-r-slate-300 ${agentBgClass} px-2 py-0.5`}
                >
                  <div className="flex items-center justify-between gap-1 min-w-0">
                    {row.is_vacant_placeholder ? (
                      <span className="inline-flex items-center rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium italic text-amber-800 ring-1 ring-inset ring-amber-600/20 truncate">
                        Poste Vacant
                      </span>
                    ) : (
                      <span className="min-w-0 truncate text-[11px] font-medium text-slate-900">
                        {fullName}
                      </span>
                    )}
                  </div>
                </td>

                {renderedCells}
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  }, [
    grid.rows,
    days,
    visibleSlots,
    slotIndexByKey,
    targetDayIso,
    holidaysByIso,
    rowAssignmentMaps,
    rowSegmentMaps,
    rowMergedSpans,
    rowTransportSlotMaps,
    deptRowSpans,
    onCellClick,
    handleCellClick,
    clearTooltip,
    highlightTypeHoraireId,
    showTransports,
    onTransportClick,
    todayIso,
  ]);

  if (grid.rows.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center shadow-sm">
        <p className="text-sm font-medium text-slate-900">Aucun agent à afficher</p>
        <p className="mt-1 text-sm text-slate-500">
          Aucun agent ne correspond à cette période ou à votre périmètre.
        </p>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="max-h-full overflow-auto rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      {tableElement}

      {hovered &&
        typeof document !== "undefined" &&
        createPortal(
          (() => {
            const dayMap = rowDayMaps.get(hovered.rowKey);

            return (
              <div
                role="tooltip"
                style={{
                  left: `${hovered.left}px`,
                  top: `${hovered.top}px`,
                  transform:
                    hovered.placement === "above"
                      ? "translate(-50%, -100%)"
                      : "translate(-50%, 0)",
                }}
                className="fixed pointer-events-none z-50 max-w-[310px] rounded-lg bg-slate-900/95 px-3 py-2 text-[11px] leading-snug text-slate-100 shadow-lg ring-1 ring-white/10"
              >
                {hovered.kind === "cell" && hovered.day && (() => {
                  const cellAssignments = hovered.cellAssignments ?? [];
                  const dayAssignments = dayMap?.get(hovered.day.iso) ?? [];
                  const daySummary = computeCellEffectiveWorkSummary(dayAssignments);
                  const holidayNames = holidaysByIso.get(hovered.day.iso);

                  return (
                    <div className="space-y-1">
                      <div className="font-semibold text-white">
                        {hovered.day.weekdayShort} {hovered.day.displayDate}
                      </div>
                      {holidayNames && holidayNames.length > 0 && (
                        <div className="text-[10px] font-medium text-amber-300">
                          Jour férié : {holidayNames.join(", ")}
                        </div>
                      )}
                      {cellAssignments.length === 0 ? (
                        <div className="italic text-slate-400">Aucun créneau</div>
                      ) : (
                        <ul className="space-y-0.5">
                          {cellAssignments.map((a) => {
                            const details = computeAssignmentEffectiveDetails(a);
                            const valueText = details.isAstreinte
                              ? "Astreinte"
                              : details.isRest
                                ? "Repos (0h)"
                                : `${formatDurationHours(details.effectiveMinutes)}${details.pauseMinutes > 0 ? ` (pause ${formatDurationHours(details.pauseMinutes)})` : ""}`;
                            return (
                              <li key={a.id} className="flex items-start gap-1.5">
                                <span
                                  aria-hidden="true"
                                  className="mt-1 h-2 w-2 shrink-0 rounded-full ring-1 ring-white/25"
                                  style={{ backgroundColor: a.type_horaire_couleur || "#64748b" }}
                                />
                                <div className="min-w-0">
                                  <span className="font-medium text-white">
                                    {a.type_horaire_code} — {a.type_horaire_nom}
                                    {details.timeRange}
                                  </span>
                                  <span className="text-slate-300"> · {valueText}</span>
                                  {a.description?.trim() && (
                                    <div className="mt-0.5 text-[10px] text-slate-300 whitespace-pre-wrap break-words">
                                      {a.description.trim()}
                                    </div>
                                  )}
                                </div>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                      <div className="border-t border-white/15 pt-1 font-semibold text-white">
                        Travail effectif 24h :{" "}
                        {formatDurationHours(daySummary.totalEffectiveMinutes)}
                      </div>
                    </div>
                  );
                })()}

                {hovered.kind === "merged" && hovered.merged && (() => {
                  const groupAssignments = hovered.merged.assignments;
                  const first = groupAssignments[0];
                  const groupRange = computeGroupDateTimeRange(groupAssignments);
                  const groupSummary = computeCellEffectiveWorkSummary(groupAssignments);
                  const pauseTotal = groupAssignments.reduce(
                    (acc, item) => acc + (item.duree_pause_minutes ?? 0),
                    0,
                  );
                  const isAstreinteGroup =
                    groupAssignments.some((a) => a.categorie === "astreinte") &&
                    groupSummary.totalEffectiveMinutes === 0;
                  const isRestGroup =
                    !isAstreinteGroup &&
                    groupAssignments.some(
                      (a) => a.categorie === "repos" || (!a.categorie && a.est_heure_repos),
                    ) &&
                    groupSummary.totalEffectiveMinutes === 0;
                  const groupDescription =
                    groupAssignments.find((a) => a.description?.trim())?.description?.trim() ??
                    null;
                  const otherList = hovered.otherAssignments ?? [];
                  const distinctDays = hovered.distinctDays ?? [];
                  const activeDaySummary = computeCellEffectiveWorkSummary(
                    dayMap?.get(hovered.activeDayIso) ?? [],
                  );
                  const shownDays = distinctDays.length > 5 ? distinctDays.slice(0, 4) : distinctDays;

                  return (
                    <div className="space-y-1">
                      <div className="font-semibold text-white">
                        {first.type_horaire_code} — {first.type_horaire_nom} (
                        {formatShortDateDdMm(groupRange.dateDebut)} {groupRange.heureDebut} →{" "}
                        {formatShortDateDdMm(groupRange.dateFin)} {groupRange.heureFin})
                      </div>
                      <div className="text-slate-200">
                        {isAstreinteGroup
                          ? "Astreinte · Travail effectif période : 0h"
                          : isRestGroup
                            ? "Repos · Travail effectif période : 0h"
                            : `Travail effectif période : ${formatDurationHours(groupSummary.totalEffectiveMinutes)}${pauseTotal > 0 ? ` (pause ${formatDurationHours(pauseTotal)})` : ""}`}
                      </div>
                      {groupDescription && (
                        <div className="text-[10px] text-slate-300 whitespace-pre-wrap break-words">
                          {groupDescription}
                        </div>
                      )}
                      {otherList.length > 0 && (
                        <ul className="space-y-0.5 border-t border-white/10 pt-1">
                          {otherList.map(({ assignment: other }) => {
                            const details = computeAssignmentEffectiveDetails(other);
                            const valueText = details.isAstreinte
                              ? "Astreinte"
                              : details.isRest
                                ? "Repos (0h)"
                                : `${formatDurationHours(details.effectiveMinutes)}${details.pauseMinutes > 0 ? ` (pause ${formatDurationHours(details.pauseMinutes)})` : ""}`;
                            return (
                              <li key={other.id} className="flex items-start gap-1.5">
                                <span
                                  aria-hidden="true"
                                  className="mt-1 h-2 w-2 shrink-0 rounded-full ring-1 ring-white/25"
                                  style={{ backgroundColor: other.type_horaire_couleur || "#64748b" }}
                                />
                                <div className="min-w-0">
                                  <span className="font-medium text-white">
                                    {other.type_horaire_code} — {other.type_horaire_nom}
                                    {details.timeRange}
                                  </span>
                                  <span className="text-slate-300"> · {valueText}</span>
                                  {other.description?.trim() && (
                                    <div className="mt-0.5 text-[10px] text-slate-300 whitespace-pre-wrap break-words">
                                      {other.description.trim()}
                                    </div>
                                  )}
                                </div>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                      {distinctDays.length <= 1 ? (
                        <div className="border-t border-white/15 pt-1 font-semibold text-white">
                          Travail effectif 24h :{" "}
                          {formatDurationHours(activeDaySummary.totalEffectiveMinutes)}
                        </div>
                      ) : (
                        <div className="space-y-0.5 border-t border-white/15 pt-1">
                          <div className="font-semibold text-white">
                            Travail effectif 24h ({formatShortDateDdMm(hovered.activeDayIso)}) :{" "}
                            {formatDurationHours(activeDaySummary.totalEffectiveMinutes)}
                          </div>
                          <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-[10px] text-slate-300">
                            {shownDays.map((d) => {
                              const dSummary = computeCellEffectiveWorkSummary(
                                dayMap?.get(d.iso) ?? [],
                              );
                              return (
                                <span
                                  key={d.iso}
                                  className={
                                    d.iso === hovered.activeDayIso ? "font-semibold text-amber-200" : ""
                                  }
                                >
                                  {formatShortDateDdMm(d.iso)} :{" "}
                                  {formatDurationHours(dSummary.totalEffectiveMinutes)}
                                </span>
                              );
                            })}
                            {distinctDays.length > 5 && <span>…</span>}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })()}
              </div>
            );
          })(),
          document.body,
        )}
    </div>
  );
}

export default memo(CalendarGrid);
