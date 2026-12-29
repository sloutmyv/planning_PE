import { useEffect, useMemo, useRef, useState } from "react";
import { Bus, CalendarPlus, ChevronDown, ChevronLeft, ChevronRight, Plus, RotateCcw, SlidersHorizontal } from "lucide-react";
import { PERIOD_PRESETS, type PeriodPreset } from "../../lib/periodRange";
import type { PlanningMeta, PlanningViewMode } from "../../lib/planningApi";

export interface PlanningToolbarProps {
  periodPreset: PeriodPreset;
  startDate: string;
  endDate: string;
  isRangeInvalid: boolean;
  viewMode: PlanningViewMode;
  isAdmin: boolean;
  canAddSlot: boolean;
  showTransports?: boolean;
  onToggleShowTransports?: (checked: boolean) => void;
  meta: PlanningMeta | null;
  fallbackServiceName?: string | null;
  serviceId: number | null;
  departementId: number | null;
  equipeId: number | null;
  posteId: number | null;
  typeHoraireId: number | null;
  onSelectPreset: (preset: Exclude<PeriodPreset, "custom">) => void;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onViewModeChange: (viewMode: PlanningViewMode) => void;
  onPrev: () => void;
  onNext: () => void;
  onAddSlot: () => void;
  onAddTransport?: () => void;
  onDepartementChange: (departementId: number | null) => void;
  onEquipeChange: (equipeId: number | null) => void;
  onPosteChange: (posteId: number | null) => void;
  onTypeHoraireChange: (typeHoraireId: number | null) => void;
  onResetFilters: () => void;
}

function parseOptionalSelectId(value: string): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

export default function PlanningToolbar({
  periodPreset,
  startDate,
  endDate,
  isRangeInvalid,
  viewMode,
  isAdmin,
  canAddSlot,
  showTransports = false,
  onToggleShowTransports,
  meta,
  fallbackServiceName = null,
  serviceId,
  departementId,
  equipeId,
  posteId,
  typeHoraireId,
  onSelectPreset,
  onStartDateChange,
  onEndDateChange,
  onViewModeChange,
  onPrev,
  onNext,
  onAddSlot,
  onAddTransport,
  onDepartementChange,
  onEquipeChange,
  onPosteChange,
  onTypeHoraireChange,
  onResetFilters,
}: PlanningToolbarProps) {
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const addMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!addMenuOpen) return;
    const handleMouseDown = (event: MouseEvent) => {
      if (addMenuRef.current && !addMenuRef.current.contains(event.target as Node)) {
        setAddMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAddMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [addMenuOpen]);

  const services = meta?.services ?? [];

  const filteredDepartements = useMemo(() => {
    const list = meta?.departements ?? [];
    if (serviceId === null) return list;
    return list.filter((dept) => dept.service_id === serviceId);
  }, [meta?.departements, serviceId]);

  const filteredEquipes = useMemo(() => {
    const list = meta?.equipes ?? [];
    return list.filter((team) => {
      if (serviceId !== null && team.service_id !== serviceId) return false;
      if (departementId !== null && team.departement_id !== departementId) return false;
      return true;
    });
  }, [meta?.equipes, serviceId, departementId]);

  const activeFilterCount =
    (departementId !== null ? 1 : 0) +
    (equipeId !== null ? 1 : 0) +
    (posteId !== null ? 1 : 0) +
    (typeHoraireId !== null ? 1 : 0);

  const hasAnyResettableFilter = activeFilterCount > 0 || (isAdmin && serviceId !== null);

  const serviceIndicatorLabel =
    serviceId !== null
      ? (services.find((service) => service.id === serviceId)?.nom ??
        fallbackServiceName ??
        "—")
      : isAdmin
        ? "Tous les services"
        : (fallbackServiceName ?? services[0]?.nom ?? "—");

  return (
    <section
      aria-label="Navigation et filtres du planning"
      className="shrink-0 rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="service-indicator"
            className="inline-flex h-8 items-center rounded-md border border-slate-200 bg-slate-100 px-2.5 text-xs font-medium text-slate-700 whitespace-nowrap"
          >
            {serviceIndicatorLabel}
          </span>

          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Période précédente"
              disabled={isRangeInvalid}
              onClick={onPrev}
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>

            <div
              role="group"
              aria-label="Granularité de période"
              className="inline-flex overflow-hidden rounded-md border border-slate-300 divide-x divide-slate-300"
            >
              {PERIOD_PRESETS.map((preset) => {
                const isActive = periodPreset === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={isActive}
                    onClick={() => onSelectPreset(preset.id)}
                    className={`h-8 px-2.5 text-xs font-medium whitespace-nowrap transition-colors focus:relative focus:z-10 focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                      isActive
                        ? "bg-slate-900 text-white"
                        : "bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              aria-label="Période suivante"
              disabled={isRangeInvalid}
              onClick={onNext}
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <div className="inline-flex items-center gap-1.5">
            <label
              htmlFor="planning-start-date"
              className="text-xs font-medium text-slate-600"
            >
              Du
            </label>
            <input
              id="planning-start-date"
              type="date"
              value={startDate}
              onChange={(event) => onStartDateChange(event.target.value)}
              className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
          </div>

          <div className="inline-flex items-center gap-1.5">
            <label
              htmlFor="planning-end-date"
              className="text-xs font-medium text-slate-600"
            >
              Au
            </label>
            <input
              id="planning-end-date"
              type="date"
              value={endDate}
              onChange={(event) => onEndDateChange(event.target.value)}
              className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
          </div>

          {periodPreset === "custom" && (
            <span className="inline-flex h-8 items-center rounded-md border border-slate-200 bg-slate-100 px-2 text-xs font-medium text-slate-600 whitespace-nowrap">
              Personnalisée
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {viewMode === "planning" && onToggleShowTransports && (
            <label
              htmlFor="planning-show-transports"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer select-none whitespace-nowrap"
            >
              <input
                id="planning-show-transports"
                type="checkbox"
                checked={showTransports}
                onChange={(event) => onToggleShowTransports(event.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <Bus className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
              <span>Afficher transports</span>
            </label>
          )}

          {canAddSlot && (
            <div ref={addMenuRef} className="relative">
              <button
                type="button"
                aria-haspopup="menu"
                aria-expanded={addMenuOpen}
                onClick={() => setAddMenuOpen((prev) => !prev)}
                className="inline-flex h-8 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Ajouter</span>
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              </button>

              {addMenuOpen && (
                <div
                  role="menu"
                  aria-label="Options d'ajout"
                  className="absolute right-0 mt-1.5 w-44 rounded-lg border border-slate-200 bg-white py-1 shadow-lg z-50"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setAddMenuOpen(false);
                      onAddSlot();
                    }}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:bg-slate-50 focus:outline-none"
                  >
                    <CalendarPlus className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                    <span>Un créneau</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setAddMenuOpen(false);
                      onAddTransport?.();
                    }}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:bg-slate-50 focus:outline-none"
                  >
                    <Bus className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                    <span>Une navette</span>
                  </button>
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            aria-expanded={filtersOpen}
            aria-controls="planning-filters-panel"
            onClick={() => setFiltersOpen((prev) => !prev)}
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Filtres</span>
            {activeFilterCount > 0 && (
              <span
                aria-label={`${activeFilterCount} filtre${activeFilterCount > 1 ? "s" : ""} actif${activeFilterCount > 1 ? "s" : ""}`}
                className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-blue-600 px-1 text-[10px] font-semibold text-white"
              >
                {activeFilterCount}
              </span>
            )}
          </button>
        </div>
      </div>

      {filtersOpen && (
        <div
          id="planning-filters-panel"
          className="border-t border-slate-200 bg-slate-50/70 px-4 py-2.5"
        >
          <div className="flex flex-nowrap items-center gap-2 overflow-x-auto">
            <select
              aria-label="Type de planning"
              value={viewMode}
              onChange={(event) => onViewModeChange(event.target.value as PlanningViewMode)}
              className="h-9 shrink-0 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="planning">Planning</option>
              <option value="base_vie">Planning mise à blanc</option>
            </select>

            <select
              aria-label="Département"
              value={departementId !== null ? String(departementId) : ""}
              onChange={(event) =>
                onDepartementChange(parseOptionalSelectId(event.target.value))
              }
              className="h-9 shrink-0 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Tous départements</option>
              {filteredDepartements.map((dept) => (
                <option key={dept.id} value={String(dept.id)}>
                  {dept.nom}
                </option>
              ))}
            </select>

            <select
              aria-label="Équipe"
              value={equipeId !== null ? String(equipeId) : ""}
              onChange={(event) => onEquipeChange(parseOptionalSelectId(event.target.value))}
              className="h-9 shrink-0 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Toutes équipes</option>
              {filteredEquipes.map((team) => (
                <option key={team.id} value={String(team.id)}>
                  {team.nom}
                </option>
              ))}
            </select>

            <select
              aria-label="Poste"
              value={posteId !== null ? String(posteId) : ""}
              onChange={(event) => onPosteChange(parseOptionalSelectId(event.target.value))}
              className="h-9 shrink-0 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Tous postes</option>
              {(meta?.postes ?? []).map((poste) => (
                <option key={poste.id} value={String(poste.id)}>
                  {poste.nom}
                </option>
              ))}
            </select>

            <select
              aria-label="Type horaire"
              value={typeHoraireId !== null ? String(typeHoraireId) : ""}
              onChange={(event) =>
                onTypeHoraireChange(parseOptionalSelectId(event.target.value))
              }
              className="h-9 shrink-0 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Tous types</option>
              {[...(meta?.shift_types ?? [])]
                .sort((a, b) =>
                  a.code.localeCompare(b.code, "fr", { sensitivity: "base" }),
                )
                .map((shiftType) => (
                  <option key={shiftType.id} value={String(shiftType.id)}>
                    {shiftType.code} — {shiftType.nom}
                  </option>
                ))}
            </select>

            {hasAnyResettableFilter && (
              <button
                type="button"
                onClick={onResetFilters}
                className="inline-flex h-9 shrink-0 items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Réinitialiser</span>
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
