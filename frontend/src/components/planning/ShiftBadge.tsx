import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { AssignmentStatut, PlanningCellAssignment } from "../../lib/planningApi";
import {
  canCodeFitInWidth,
  computeHalfDayGeometry,
  formatDurationHours,
} from "./slotGeometry";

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
  widthPercent?: number;
  cellEffectiveMinutes?: number;
  cellOvertimeMinutes?: number;
  overrideTooltip?: string;
  showYellowDot?: boolean;
  effectivePx?: number;
}

export default function ShiftBadge({
  assignment,
  dimmed = false,
  widthPercent = 100,
  cellEffectiveMinutes,
  cellOvertimeMinutes,
  overrideTooltip,
  showYellowDot,
  effectivePx,
}: ShiftBadgeProps) {
  const badgeRef = useRef<HTMLSpanElement | null>(null);
  const [measuredWidthPx, setMeasuredWidthPx] = useState<number | null>(null);

  useEffect(() => {
    const el = badgeRef.current;
    if (!el || typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry) {
        setMeasuredWidthPx(entry.contentRect.width);
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, []);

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

  let tooltip: string;
  if (overrideTooltip !== undefined) {
    tooltip = overrideTooltip;
  } else {
    const timeRange =
      assignment.heure_debut && assignment.heure_fin
        ? ` (${assignment.heure_debut.slice(0, 5)}–${assignment.heure_fin.slice(0, 5)})`
        : "";
    if (assignment.est_heure_repos) {
      tooltip = `${assignment.type_horaire_code} — ${assignment.type_horaire_nom}${timeRange} · Repos · Travail effectif : 0h`;
    } else {
      const workMin =
        assignment.duree_travail_minutes ??
        computeHalfDayGeometry(
          assignment.demi_journee,
          assignment.heure_debut,
          assignment.heure_fin,
        ).durationMinutes;
      const pauseMin = assignment.duree_pause_minutes ?? 0;
      const durationPart =
        pauseMin > 0
          ? ` · Travail effectif : ${formatDurationHours(workMin)} (pause ${formatDurationHours(pauseMin)})`
          : ` · Travail effectif : ${formatDurationHours(workMin)}`;
      tooltip = `${assignment.type_horaire_code} — ${assignment.type_horaire_nom}${timeRange}${durationPart}`;
    }

    if (cellEffectiveMinutes !== undefined) {
      const hsPart =
        cellOvertimeMinutes && cellOvertimeMinutes > 0
          ? ` (dont ${formatDurationHours(cellOvertimeMinutes)} HS)`
          : "";
      tooltip += ` | Travail effectif ${assignment.demi_journee} : ${formatDurationHours(cellEffectiveMinutes)}${hsPart}`;
    }
  }

  const availablePx =
    measuredWidthPx !== null && measuredWidthPx > 0
      ? measuredWidthPx
      : effectivePx !== undefined
        ? effectivePx
        : (widthPercent / 100) * 42;
  const showLabel = canCodeFitInWidth(assignment.type_horaire_code, availablePx);
  const shouldShowYellowDot =
    showYellowDot !== undefined
      ? showYellowDot
      : Boolean(assignment.is_manual && !assignment.plan_journalier_id);

  return (
    <span
      ref={badgeRef}
      title={tooltip}
      data-label-hidden={showLabel ? undefined : "true"}
      style={style}
      className={[
        "relative flex h-full w-full items-center justify-center rounded px-0.5 text-[10px] font-semibold leading-none tracking-tight select-none transition-opacity overflow-hidden",
        getStatutClasses(assignment.statut),
        dimmed ? "opacity-25" : "",
      ]
        .filter(Boolean)
        .join(" ")}
    >
      {showLabel && <span className="truncate">{assignment.type_horaire_code}</span>}
      {shouldShowYellowDot && (
        <span
          title="Créneau sur mesure"
          aria-label="Créneau sur mesure"
          className="absolute -top-0.5 -right-0.5 h-1.5 w-1.5 rounded-full bg-amber-400 ring-1 ring-white"
        />
      )}
    </span>
  );
}
