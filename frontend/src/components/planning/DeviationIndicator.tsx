import { useEffect, useRef, useState } from "react";
import { AlertTriangle } from "lucide-react";
import type { PlanningDeviation } from "../../lib/planningApi";

export interface DeviationIndicatorProps {
  deviations: PlanningDeviation[];
  label: string;
  compact?: boolean;
}

export default function DeviationIndicator({
  deviations,
  label,
  compact = false,
}: DeviationIndicatorProps) {
  const [isHovered, setIsHovered] = useState(false);
  const [isPinned, setIsPinned] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const isOpen = isHovered || isPinned;

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsPinned(false);
        setIsHovered(false);
      }
    };

    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsPinned(false);
        setIsHovered(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handlePointerDown);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handlePointerDown);
    };
  }, [isOpen]);

  if (deviations.length === 0) {
    return null;
  }

  const handleToggle = () => {
    if (isPinned) {
      setIsPinned(false);
      setIsHovered(false);
    } else {
      setIsPinned(true);
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative inline-flex items-center"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      <button
        type="button"
        aria-label={label}
        aria-expanded={isOpen}
        onClick={(event) => {
          event.stopPropagation();
          handleToggle();
        }}
        className={
          compact
            ? "inline-flex h-2.5 w-2.5 items-center justify-center rounded-full bg-red-500 ring-1 ring-white hover:bg-red-600 focus:outline-none focus:ring-2 focus:ring-red-500"
            : "inline-flex shrink-0 items-center gap-0.5 rounded-full border border-red-200 bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700 hover:bg-red-100 focus:outline-none focus:ring-2 focus:ring-red-500"
        }
      >
        {!compact && (
          <>
            <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span>{deviations.length}</span>
          </>
        )}
      </button>

      {isOpen && (
        <div
          role="tooltip"
          className="absolute left-0 top-full z-50 mt-1 w-64 rounded-lg border border-red-200 bg-white p-2.5 text-left text-xs text-slate-800 shadow-lg"
        >
          <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-red-700">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {deviations.length} alerte{deviations.length > 1 ? "s" : ""}
            </span>
          </p>
          <ul className="space-y-1.5">
            {deviations.map((dev, index) => (
              <li
                key={`${dev.user_id}-${dev.regle}-${dev.date}-${dev.scope}-${index}`}
                className="border-t border-red-100 pt-1.5 first:border-t-0 first:pt-0"
              >
                <div className="font-semibold text-slate-900">{dev.libelle}</div>
                <div className="text-[11px] leading-snug text-slate-600">{dev.detail}</div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
