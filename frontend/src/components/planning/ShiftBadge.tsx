import type { CSSProperties } from "react";
import type { AssignmentStatut, PlanningCellAssignment } from "../../lib/planningApi";

const FALLBACK_COLOR = "#64748b";
const HEX_COLOR_RE = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;

function normalizeHexColor(color: string | null | undefined): string {
  if (!color || !HEX_COLOR_RE.test(color.trim())) {
    return FALLBACK_COLOR;
  }
  const trimmed = color.trim();
  if (trimmed.length === 4) {
    const [, r, g, b] = trimmed;
    return `#${r}${r}${g}${g}${b}${b}`;
  }
  return trimmed;
}

function getRelativeLuminance(hex: string): number {
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;

  const toLinear = (channel: number): number =>
    channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);

  return 0.2126 * toLinear(r) + 0.7152 * toLinear(g) + 0.0722 * toLinear(b);
}

function getContrastTextColor(hex: string): "#ffffff" | "#0f172a" {
  return getRelativeLuminance(hex) > 0.42 ? "#0f172a" : "#ffffff";
}

function getStatutClasses(statut: AssignmentStatut): string {
  switch (statut) {
    case "planifie":
      return "border border-black/15";
    case "confirme":
      return "border border-black/30 ring-1 ring-slate-900/20";
    case "realise":
      return "border border-transparent shadow-sm";
    case "annule":
      return "opacity-50 line-through border border-black/20";
    case "absent":
      return "border border-dashed border-slate-900/60";
  }
}

export interface ShiftBadgeProps {
  assignment: PlanningCellAssignment;
  dimmed?: boolean;
  compact?: boolean;
}

export default function ShiftBadge({
  assignment,
  dimmed = false,
  compact = false,
}: ShiftBadgeProps) {
  const bgColor = normalizeHexColor(assignment.type_horaire_couleur);
  const textColor = getContrastTextColor(bgColor);

  const style: CSSProperties = {
    backgroundColor: bgColor,
    color: textColor,
    ...(assignment.statut === "absent"
      ? {
          backgroundImage:
            "repeating-linear-gradient(-45deg, rgba(15,23,42,0.12), rgba(15,23,42,0.12) 4px, transparent 4px, transparent 8px)",
        }
      : {}),
  };

  const timeRange =
    assignment.heure_debut && assignment.heure_fin
      ? ` (${assignment.heure_debut.slice(0, 5)}–${assignment.heure_fin.slice(0, 5)})`
      : "";
  const tooltip = `${assignment.type_horaire_nom}${timeRange} — ${assignment.statut}`;

  return (
    <span
      title={tooltip}
      style={style}
      className={[
        "relative inline-flex items-center justify-center rounded py-0 text-[10px] font-semibold leading-[18px] tracking-tight select-none transition-opacity",
        compact ? "min-w-[24px] px-0.5 flex-1" : "w-full min-w-[26px] px-1",
        getStatutClasses(assignment.statut),
        dimmed ? "opacity-25" : "",
      ]
        .filter(Boolean)
        .join(" ")}
    >
      <span className="truncate">{assignment.type_horaire_code}</span>
      {assignment.is_manual && (
        <span
          title="Modification manuelle"
          aria-label="Modification manuelle"
          className="absolute -top-0.5 -right-0.5 h-1.5 w-1.5 rounded-full bg-amber-400 ring-1 ring-white"
        />
      )}
    </span>
  );
}
