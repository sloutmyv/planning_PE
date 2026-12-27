export type PeriodPreset = "day" | "week" | "month" | "quarter" | "year" | "custom";

export const PERIOD_PRESETS: ReadonlyArray<{
  id: Exclude<PeriodPreset, "custom">;
  label: string;
}> = [
  { id: "day", label: "Jour" },
  { id: "week", label: "Semaine" },
  { id: "month", label: "Mois" },
  { id: "quarter", label: "Trimestre" },
  { id: "year", label: "Année" },
];

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MS_PER_DAY = 86_400_000;

export function parseIsoDateLocal(iso: string): Date | null {
  const match = ISO_DATE_RE.exec(iso);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(year, month - 1, day);
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  return date;
}

export function formatDateIsoLocal(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function getTodayLocal(): Date {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

export function getRangeForPreset(
  preset: Exclude<PeriodPreset, "custom">,
  anchor: Date,
): { start: string; end: string } {
  const y = anchor.getFullYear();
  const m = anchor.getMonth();
  const d = anchor.getDate();

  switch (preset) {
    case "day": {
      const day = formatDateIsoLocal(new Date(y, m, d));
      return { start: day, end: day };
    }
    case "week": {
      const offset = (anchor.getDay() + 6) % 7;
      const start = new Date(y, m, d - offset);
      const end = new Date(y, m, d - offset + 6);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "month": {
      const start = new Date(y, m, 1);
      const end = new Date(y, m + 1, 0);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "quarter": {
      const qStart = Math.floor(m / 3) * 3;
      const start = new Date(y, qStart, 1);
      const end = new Date(y, qStart + 3, 0);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "year": {
      const start = new Date(y, 0, 1);
      const end = new Date(y, 11, 31);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
  }
}

export function countRangeDays(startIso: string, endIso: string): number | null {
  const start = parseIsoDateLocal(startIso);
  const end = parseIsoDateLocal(endIso);
  if (!start || !end || endIso < startIso) {
    return null;
  }
  const startUtcNoon = Date.UTC(
    start.getFullYear(),
    start.getMonth(),
    start.getDate(),
    12,
  );
  const endUtcNoon = Date.UTC(end.getFullYear(), end.getMonth(), end.getDate(), 12);
  return Math.round((endUtcNoon - startUtcNoon) / MS_PER_DAY) + 1;
}

export function shiftRange(
  preset: PeriodPreset,
  startIso: string,
  endIso: string,
  direction: -1 | 1,
): { start: string; end: string } | null {
  const start = parseIsoDateLocal(startIso);
  if (!start) return null;

  const y = start.getFullYear();
  const m = start.getMonth();
  const d = start.getDate();

  switch (preset) {
    case "day": {
      const shifted = formatDateIsoLocal(new Date(y, m, d + direction));
      return { start: shifted, end: shifted };
    }
    case "week": {
      const offset = (start.getDay() + 6) % 7;
      const monday = new Date(y, m, d - offset + direction * 7);
      const sunday = new Date(
        monday.getFullYear(),
        monday.getMonth(),
        monday.getDate() + 6,
      );
      return { start: formatDateIsoLocal(monday), end: formatDateIsoLocal(sunday) };
    }
    case "month": {
      const nextStart = new Date(y, m + direction, 1);
      const nextEnd = new Date(y, m + direction + 1, 0);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "quarter": {
      const qStart = Math.floor(m / 3) * 3;
      const nextStart = new Date(y, qStart + direction * 3, 1);
      const nextEnd = new Date(y, qStart + direction * 3 + 3, 0);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "year": {
      const nextStart = new Date(y + direction, 0, 1);
      const nextEnd = new Date(y + direction, 11, 31);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "custom": {
      const end = parseIsoDateLocal(endIso);
      const spanDays = countRangeDays(startIso, endIso);
      if (!end || spanDays === null) return null;
      const nextStart = new Date(y, m, d + direction * spanDays);
      const nextEnd = new Date(
        end.getFullYear(),
        end.getMonth(),
        end.getDate() + direction * spanDays,
      );
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
  }
}
