import { useMemo } from "react";
import type {
  DemiJournee,
  PlanningCellAssignment,
  PlanningDeviation,
  PlanningGrid,
  PlanningGridRow,
} from "../../lib/planningApi";
import DeviationIndicator from "./DeviationIndicator";
import ShiftBadge from "./ShiftBadge";

const DEMI_JOURNEES: { value: DemiJournee; label: string }[] = [
  { value: "07-19", label: "J" },
  { value: "19-07", label: "N" },
];

const SHORT_WEEKDAYS_FR = ["Dim", "Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"];

interface DayDescriptor {
  iso: string;
  weekdayShort: string;
  dayNum: string;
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

    days.push({
      iso,
      weekdayShort: SHORT_WEEKDAYS_FR[weekday] ?? "",
      dayNum,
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
  ) => void;
  highlightTypeHoraireId?: number | null;
}

export default function CalendarGrid({
  grid,
  onCellClick,
  highlightTypeHoraireId = null,
}: CalendarGridProps) {
  const days = useMemo(
    () => buildDayList(grid.period_start, grid.period_end),
    [grid.period_start, grid.period_end],
  );

  const rowAssignmentMaps = useMemo(() => {
    const maps = new Map<string, Map<string, PlanningCellAssignment>>();
    for (const row of grid.rows) {
      const rowKey = `${row.equipe_id ?? "none"}|${row.user_id}`;
      const cellMap = new Map<string, PlanningCellAssignment>();
      for (const assignment of row.assignments) {
        cellMap.set(`${assignment.date}|${assignment.demi_journee}`, assignment);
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
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="w-max min-w-full border-separate border-spacing-0 text-left text-xs">
        <thead>
          <tr>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-0 z-30 w-[130px] min-w-[130px] border-b border-r border-slate-200 bg-slate-50 px-2.5 py-2 font-semibold text-slate-700 align-bottom"
            >
              Département
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[130px] z-30 w-[140px] min-w-[140px] border-b border-r border-slate-200 bg-slate-50 px-2.5 py-2 font-semibold text-slate-700 align-bottom"
            >
              Équipe
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[270px] z-30 w-[130px] min-w-[130px] border-b border-r border-slate-200 bg-slate-50 px-2.5 py-2 font-semibold text-slate-700 align-bottom"
            >
              Poste
            </th>
            <th
              scope="col"
              rowSpan={2}
              className="sticky left-[400px] z-30 w-[180px] min-w-[180px] border-b border-r-2 border-slate-300 bg-slate-50 px-2.5 py-2 font-semibold text-slate-700 align-bottom"
            >
              Agent
            </th>

            {days.map((day) => {
              const headerTone = day.isToday
                ? "bg-blue-50 text-blue-700"
                : day.isWeekend
                  ? "bg-slate-100 text-slate-600"
                  : "bg-slate-50 text-slate-700";

              return (
                <th
                  key={day.iso}
                  scope="colgroup"
                  colSpan={2}
                  className={`border-b border-r border-slate-200 px-1 py-1.5 text-center font-semibold whitespace-nowrap ${headerTone}`}
                >
                  {day.weekdayShort} {day.dayNum}
                </th>
              );
            })}
          </tr>

          <tr>
            {days.map((day) =>
              DEMI_JOURNEES.map((slot, slotIdx) => {
                const subTone = day.isToday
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
                    title={slot.value}
                    className={`w-[44px] min-w-[44px] border-b ${borderClass} px-0.5 py-1 text-center text-[10px] font-medium ${subTone}`}
                  >
                    {slot.label}
                  </th>
                );
              }),
            )}
          </tr>
        </thead>

        <tbody>
          {grid.rows.map((row) => {
            const rowKey = `${row.equipe_id ?? "none"}|${row.user_id}`;
            const cellMap = rowAssignmentMaps.get(rowKey);
            const fullName = `${row.prenom} ${row.nom}`;
            const userDeviations = deviationsByUser.get(row.user_id) ?? [];

            return (
              <tr key={rowKey} className="group hover:bg-slate-50/60">
                <td className="sticky left-0 z-20 w-[130px] min-w-[130px] border-b border-r border-slate-200 bg-white px-2.5 py-2 text-slate-700 truncate">
                  {row.departement_nom ?? "—"}
                </td>

                <td className="sticky left-[130px] z-20 w-[140px] min-w-[140px] border-b border-r border-slate-200 bg-white px-2.5 py-2 text-slate-700">
                  <div className="flex items-center gap-1.5 min-w-0">
                    {row.equipe_couleur && (
                      <span
                        aria-hidden="true"
                        className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/10"
                        style={{ backgroundColor: row.equipe_couleur }}
                      />
                    )}
                    <span className="truncate">{row.equipe_nom ?? "—"}</span>
                  </div>
                </td>

                <td className="sticky left-[270px] z-20 w-[130px] min-w-[130px] border-b border-r border-slate-200 bg-white px-2.5 py-2 text-slate-700 truncate">
                  {row.poste_nom ?? "—"}
                </td>

                <td className="sticky left-[400px] z-20 w-[180px] min-w-[180px] border-b border-r-2 border-slate-300 bg-white px-2.5 py-1.5">
                  <div className="flex items-center justify-between gap-1.5">
                    <span className="min-w-0 truncate font-medium text-slate-900">{fullName}</span>
                    {userDeviations.length > 0 && (
                      <DeviationIndicator
                        deviations={userDeviations}
                        label={`Alertes pour ${fullName}`}
                      />
                    )}
                  </div>
                  <div className="truncate text-[10px] text-slate-500">{row.matricule}</div>
                </td>

                {days.map((day) => {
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
                    const assignment = cellMap?.get(`${day.iso}|${slot.value}`) ?? null;
                    const isDimmed =
                      assignment !== null &&
                      highlightTypeHoraireId !== null &&
                      assignment.type_horaire_id !== highlightTypeHoraireId;

                    const cellTone = day.isToday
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

                    const ariaLabel = `${fullName} - ${day.displayDate} - ${slot.value} - ${
                      assignment ? assignment.type_horaire_code : "Vide"
                    }`;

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
                        {onCellClick ? (
                          <button
                            type="button"
                            aria-label={ariaLabel}
                            onClick={() => onCellClick(row, day.iso, slot.value, assignment)}
                            className="flex min-h-[28px] w-full items-center justify-center rounded hover:bg-slate-200/60 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-inset transition-colors"
                          >
                            {assignment ? (
                              <ShiftBadge assignment={assignment} dimmed={isDimmed} />
                            ) : (
                              <span className="sr-only">Vide</span>
                            )}
                          </button>
                        ) : (
                          <div
                            aria-label={ariaLabel}
                            className="flex min-h-[28px] w-full items-center justify-center"
                          >
                            {assignment && (
                              <ShiftBadge assignment={assignment} dimmed={isDimmed} />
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
