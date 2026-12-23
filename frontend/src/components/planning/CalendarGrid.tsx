import { useEffect, useMemo, useRef } from "react";
import type {
  DemiJournee,
  PlanningCellAssignment,
  PlanningDeviation,
  PlanningGrid,
  PlanningGridRow,
} from "../../lib/planningApi";
import DeviationIndicator from "./DeviationIndicator";
import ShiftBadge from "./ShiftBadge";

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
  ) => void;
  highlightTypeHoraireId?: number | null;
}

export default function CalendarGrid({
  grid,
  onCellClick,
  highlightTypeHoraireId = null,
}: CalendarGridProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const targetDayThRef = useRef<HTMLTableCellElement | null>(null);

  const days = useMemo(
    () => buildDayList(grid.period_start, grid.period_end),
    [grid.period_start, grid.period_end],
  );

  const targetDayIso = useMemo(() => {
    const todayDay = days.find((d) => d.isToday);
    if (todayDay) return todayDay.iso;
    return grid.reference_date;
  }, [days, grid.reference_date]);

  useEffect(() => {
    const container = containerRef.current;
    const th = targetDayThRef.current;
    if (!container || !th) return;

    const scrollLeft = Math.max(
      0,
      th.offsetLeft - STICKY_WIDTH - (container.clientWidth - STICKY_WIDTH - th.offsetWidth) / 2,
    );
    container.scrollLeft = scrollLeft;
  }, [grid.period, grid.period_start, grid.period_end, grid.reference_date, grid.rows.length]);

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
      const rowKey = `${row.equipe_id ?? "none"}|${row.user_id}`;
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

  const deviationsByUser = useMemo(() => {
    const map = new Map<number, PlanningDeviation[]>();
    for (const deviation of grid.deviations) {
      const existing = map.get(deviation.user_id);
      if (existing) {
        existing.push(deviation);
      } else {
        map.set(deviation.user_id, [deviation]);
      }
    }
    return map;
  }, [grid.deviations]);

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
      className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <table className="w-max min-w-full border-separate border-spacing-0 text-left text-xs">
        <thead>
          <tr>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-0 z-30 w-[26px] min-w-[26px] max-w-[26px] border-b border-r border-slate-200 bg-slate-50 px-0 py-1 font-semibold text-slate-700 align-bottom"
            >
              <span className="sr-only">Département</span>
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[26px] z-30 w-[96px] min-w-[96px] max-w-[96px] border-b border-r border-slate-200 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Équipe
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[122px] z-30 w-[105px] min-w-[105px] max-w-[105px] border-b border-r border-slate-200 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Poste
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[227px] z-30 w-[135px] min-w-[135px] max-w-[135px] border-b border-r-2 border-slate-300 bg-slate-50 px-2 py-1.5 font-semibold text-slate-700 align-bottom"
            >
              Agent
            </th>

            {days.map((day) => {
              const holidayNames = holidaysByIso.get(day.iso);
              const isHoliday = Boolean(holidayNames && holidayNames.length > 0);
              const headerTone = isHoliday
                ? "bg-amber-100/80 text-amber-900"
                : day.isToday
                  ? "bg-blue-50 text-blue-700"
                  : day.isWeekend
                    ? "bg-slate-100 text-slate-600"
                    : "bg-slate-50 text-slate-700";
              const title = isHoliday ? `Jour férié : ${holidayNames?.join(", ")}` : undefined;

              return (
                <th
                  key={day.iso}
                  ref={day.iso === targetDayIso ? targetDayThRef : undefined}
                  scope="colgroup"
                  colSpan={2}
                  title={title}
                  className={`border-b border-r border-slate-200 px-1 py-1 text-center text-[10px] font-semibold whitespace-nowrap ${headerTone}`}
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
                const subTone = isHoliday
                  ? "bg-amber-100/80 text-amber-900"
                  : day.isToday
                    ? "bg-blue-50/70 text-blue-700"
                    : day.isWeekend
                      ? "bg-slate-100 text-slate-500"
                      : "bg-slate-50 text-slate-500";
                const borderClass =
                  slotIdx === 1
                    ? "border-r border-slate-200"
                    : "border-r border-slate-200/60";

                return (
                  <th
                    key={`${day.iso}|${slot.value}`}
                    scope="col"
                    title={holidayTitle ? `${slot.value} — ${holidayTitle}` : slot.value}
                    className={`w-[44px] min-w-[44px] border-b ${borderClass} px-0.5 py-0.5 text-center text-[10px] font-medium ${subTone}`}
                  >
                    {slot.label}
                  </th>
                );
              });
            })}
          </tr>
        </thead>

        <tbody>
          {grid.rows.map((row, rowIndex) => {
            const rowKey = `${row.equipe_id ?? "none"}|${row.user_id}`;
            const cellMap = rowAssignmentMaps.get(rowKey);
            const fullName = `${row.prenom} ${row.nom}`;
            const userDeviations = deviationsByUser.get(row.user_id) ?? [];
            const deptSpan = deptRowSpans.get(rowIndex);

            return (
              <tr key={rowKey} className="group hover:bg-slate-50/60">
                {deptSpan?.show && (
                  <td
                    rowSpan={deptSpan.rowSpan}
                    title={row.departement_nom ?? undefined}
                    className="sticky left-0 z-20 w-[26px] min-w-[26px] max-w-[26px] border-b border-r border-slate-200 bg-slate-50 px-0 py-1 text-center align-middle"
                  >
                    <div className="mx-auto flex items-center justify-center [writing-mode:vertical-rl] rotate-180 text-[10px] font-semibold uppercase tracking-wider text-slate-400 select-none whitespace-nowrap">
                      {deptSpan.label}
                    </div>
                  </td>
                )}

                <td
                  title={row.equipe_nom ?? ""}
                  className="sticky left-[26px] z-20 w-[96px] min-w-[96px] max-w-[96px] border-b border-r border-slate-200 bg-white px-2 py-0.5 text-slate-700"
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
                  className="sticky left-[122px] z-20 w-[105px] min-w-[105px] max-w-[105px] border-b border-r border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 truncate"
                >
                  {row.poste_nom ?? "—"}
                </td>

                <td
                  title={`${fullName} (${row.matricule})`}
                  className="sticky left-[227px] z-20 w-[135px] min-w-[135px] max-w-[135px] border-b border-r-2 border-slate-300 bg-white px-2 py-0.5"
                >
                  <div className="flex items-center justify-between gap-1 min-w-0">
                    <span className="min-w-0 truncate text-[11px] font-medium text-slate-900">
                      {fullName}
                    </span>
                    {userDeviations.length > 0 && (
                      <DeviationIndicator
                        compact
                        deviations={userDeviations}
                        label={`Alertes pour ${fullName}`}
                      />
                    )}
                  </div>
                </td>

                {days.map((day) => {
                  const isHoliday = holidaysByIso.has(day.iso);
                  const dayDeviations = userDeviations.filter(
                    (dev) =>
                      (dev.scope === "jour" && dev.date === day.iso) ||
                      (dev.scope === "semaine" &&
                        dev.week_start !== null &&
                        dev.week_end !== null &&
                        dev.week_start <= day.iso &&
                        day.iso <= dev.week_end),
                  );
                  const hasDayDeviation = dayDeviations.length > 0;

                  return DEMI_JOURNEES.map((slot, slotIdx) => {
                    const cellAssignments = cellMap?.get(`${day.iso}|${slot.value}`) ?? [];

                    const cellTone = isHoliday
                      ? "bg-amber-50/40"
                      : day.isToday
                        ? "bg-blue-50/30"
                        : day.isWeekend
                          ? "bg-slate-50"
                          : "bg-white";
                    const borderClass =
                      slotIdx === 1
                        ? "border-r border-slate-200"
                        : "border-r border-slate-100";
                    const deviationClass = hasDayDeviation
                      ? "border-t-2 border-t-red-400 ring-1 ring-inset ring-red-300/70"
                      : "";

                    return (
                      <td
                        key={`${rowKey}|${day.iso}|${slot.value}`}
                        className={`relative w-[44px] min-w-[44px] border-b ${borderClass} ${cellTone} ${deviationClass} p-0.5 align-middle`}
                      >
                        {hasDayDeviation && slotIdx === 0 && (
                          <div className="absolute right-0.5 top-0.5 z-10 flex">
                            <DeviationIndicator
                              compact
                              deviations={dayDeviations}
                              label={`Alertes du ${day.displayDate} pour ${fullName}`}
                            />
                          </div>
                        )}

                        {cellAssignments.length === 0 ? (
                          onCellClick ? (
                            <button
                              type="button"
                              aria-label={`${fullName} - ${day.displayDate} - ${slot.value} - Vide`}
                              onClick={() => onCellClick(row, day.iso, slot.value, null, [])}
                              className="flex min-h-[24px] w-full items-center justify-center rounded hover:bg-slate-200/60 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset transition-colors"
                            >
                              <span className="sr-only">Vide</span>
                            </button>
                          ) : (
                            <div
                              aria-label={`${fullName} - ${day.displayDate} - ${slot.value} - Vide`}
                              className="flex min-h-[24px] w-full items-center justify-center"
                            />
                          )
                        ) : (
                          <div className="flex min-h-[24px] w-full items-center gap-0.5">
                            {cellAssignments.map((assignment) => {
                              const isDimmed =
                                highlightTypeHoraireId !== null &&
                                assignment.type_horaire_id !== highlightTypeHoraireId;
                              const ariaLabel = `${fullName} - ${day.displayDate} - ${slot.value} - ${assignment.type_horaire_code}`;

                              if (onCellClick) {
                                return (
                                  <button
                                    key={assignment.id}
                                    type="button"
                                    aria-label={ariaLabel}
                                    onClick={() =>
                                      onCellClick(
                                        row,
                                        day.iso,
                                        slot.value,
                                        assignment,
                                        cellAssignments,
                                      )
                                    }
                                    className="flex flex-1 min-w-0 items-center justify-center rounded focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset"
                                  >
                                    <ShiftBadge
                                      assignment={assignment}
                                      dimmed={isDimmed}
                                      compact={cellAssignments.length >= 2}
                                    />
                                  </button>
                                );
                              }

                              return (
                                <div
                                  key={assignment.id}
                                  aria-label={ariaLabel}
                                  className="flex flex-1 min-w-0 items-center justify-center"
                                >
                                  <ShiftBadge
                                    assignment={assignment}
                                    dimmed={isDimmed}
                                    compact={cellAssignments.length >= 2}
                                  />
                                </div>
                              );
                            })}

                            {onCellClick && row.can_edit && (
                              <button
                                type="button"
                                aria-label={`Ajouter un créneau pour ${fullName} - ${day.displayDate} - ${slot.value}`}
                                title="Ajouter un créneau"
                                onClick={() =>
                                  onCellClick(row, day.iso, slot.value, null, cellAssignments)
                                }
                                className="inline-flex h-[18px] w-[14px] shrink-0 items-center justify-center rounded border border-dashed border-slate-300 bg-white/80 text-[10px] font-bold leading-none text-slate-500 hover:border-blue-400 hover:bg-blue-50 hover:text-blue-700 focus:outline-none focus:ring-1 focus:ring-blue-500"
                              >
                                +
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                    );
                  });
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
