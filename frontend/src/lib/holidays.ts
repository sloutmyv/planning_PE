import type { JourFerie } from "./adminApi";

export const MOIS_FR: ReadonlyArray<string> = [
  "Janvier",
  "Février",
  "Mars",
  "Avril",
  "Mai",
  "Juin",
  "Juillet",
  "Août",
  "Septembre",
  "Octobre",
  "Novembre",
  "Décembre",
];

export const MAX_DAYS_BY_MONTH: ReadonlyArray<number> = [
  31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31,
];

export function formatJourFerieDate(
  jf: Pick<JourFerie, "type" | "jour" | "mois" | "date">,
): string {
  if (jf.type === "date_annuel" && jf.jour !== null && jf.mois !== null) {
    const monthName = MOIS_FR[jf.mois - 1];
    if (!monthName) {
      return "—";
    }
    const dayLabel = jf.jour === 1 ? "1er" : String(jf.jour);
    return `${dayLabel} ${monthName.toLowerCase()}`;
  }

  if (jf.type === "chome_specifique" && jf.date) {
    const parts = jf.date.slice(0, 10).split("-");
    if (parts.length === 3) {
      const [year, month, day] = parts;
      return `${day}/${month}/${year}`;
    }
    return jf.date;
  }

  return "—";
}
