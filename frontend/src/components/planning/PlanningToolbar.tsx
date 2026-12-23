import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Plus, RotateCcw, SlidersHorizontal } from "lucide-react";
import type { PlanningMeta, PlanningPeriod, PlanningViewMode } from "../../lib/planningApi";

const PERIOD_OPTIONS: { value: PlanningPeriod; label: string }[] = [
  { value: "1j", label: "1j" },
  { value: "1w", label: "1 sem." },
  { value: "1m", label: "1 mois" },
  { value: "3m", label: "3 mois" },
];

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

function formatNumericDateFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatPeriodLabel(
  period: PlanningPeriod,
  periodStart: string | null,
  periodEnd: string | null,
): string {
  if (!periodStart || !periodEnd) return "";

  if (period === "1m") {
    const startDate = parseIsoDateUtc(periodStart);
    if (startDate) {
      const formatted = new Intl.DateTimeFormat("fr-FR", {
        month: "long",
        year: "numeric",
        timeZone: "UTC",
      }).format(startDate);
      return formatted.charAt(0).toUpperCase() + formatted.slice(1);
    }
  }

  if (period === "1j" || periodStart === periodEnd) {
    return formatNumericDateFr(periodStart);
  }

  return `${formatNumericDateFr(periodStart)} → ${formatNumericDateFr(periodEnd)}`;
}

export interface PlanningToolbarProps {
  period: PlanningPeriod;
  periodStart: string | null;
  periodEnd: string | null;
  viewMode: PlanningViewMode;
  isAdmin: boolean;
  canAddSlot: boolean;
  meta: PlanningMeta | null;
  fallbackServiceName?: string | null;
  serviceId: number | null;
  departementId: number | null;
  equipeId: number | null;
  posteId: number | null;
  typeHoraireId: number | null;
  onPeriodChange: (period: PlanningPeriod) => void;
  onViewModeChange: (viewMode: PlanningViewMode) => void;
  onPrev: () => void;
  onNext: () => void;
  onAddSlot: () => void;
  onServiceChange: (serviceId: number | null) => void;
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
  period,
  periodStart,
  periodEnd,
  viewMode,
  isAdmin,
  canAddSlot,
  meta,
  fallbackServiceName = null,
  serviceId,
  departementId,
  equipeId,
  posteId,
  typeHoraireId,
  onPeriodChange,
  onViewModeChange,
  onPrev,
  onNext,
  onAddSlot,
  onServiceChange,
  onDepartementChange,
  onEquipeChange,
  onPosteChange,
  onTypeHoraireChange,
  onResetFilters,
}: PlanningToolbarProps) {
  const [filtersOpen, setFiltersOpen] = useState(false);

  const services = meta?.services ?? [];

  const cycleService = (direction: -1 | 1) => {
    const options: (number | null)[] = [null, ...services.map((s) => s.id)];
    const currentIndex = options.indexOf(serviceId);
    const safeIndex = currentIndex === -1 ? 0 : currentIndex;
    const nextIndex = (safeIndex + direction + options.length) % options.length;
    onServiceChange(options[nextIndex]);
  };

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

  const periodLabel = formatPeriodLabel(period, periodStart, periodEnd);

  const readOnlyServiceName =
    (serviceId !== null
      ? services.find((service) => service.id === serviceId)?.nom
      : null) ??
    fallbackServiceName ??
    (services.length > 0 ? services[0].nom : null) ??
    "—";

  return (
    <section
      aria-label="Navigation et filtres du planning"
      className="rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          {isAdmin ? (
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Service précédent"
                onClick={() => cycleService(-1)}
                className="inline-flex h-8 w-7 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              </button>
              <select
                aria-label="Service"
                value={serviceId !== null ? String(serviceId) : ""}
                onChange={(event) => onServiceChange(parseOptionalSelectId(event.target.value))}
                className="h-8 min-w-[150px] rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={String(service.id)}>
                    {service.nom}
                  </option>
                ))}
              </select>
              <button
                type="button"
                aria-label="Service suivant"
                onClick={() => cycleService(1)}
                className="inline-flex h-8 w-7 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <span className="inline-flex h-8 items-center rounded-md border border-slate-200 bg-slate-100 px-2.5 text-xs font-medium text-slate-700">
              {readOnlyServiceName}
            </span>
          )}

          <div
            role="group"
            aria-label="Période affichée"
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5"
          >
            {PERIOD_OPTIONS.map((option) => {
              const isActive = period === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => onPeriodChange(option.value)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                    isActive
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {option.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Période précédente"
              onClick={onPrev}
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Période suivante"
              onClick={onNext}
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {periodLabel && (
            <span className="text-sm font-semibold text-slate-900 min-w-[140px]">
              {periodLabel}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {canAddSlot && (
            <button
              type="button"
              onClick={onAddSlot}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Ajouter un créneau</span>
            </button>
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
              <option value="transport">Planning transport (en prévision)</option>
              <option value="base_vie">Planning mise à blanc (en prévision)</option>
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
              {(meta?.shift_types ?? []).map((shiftType) => (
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
