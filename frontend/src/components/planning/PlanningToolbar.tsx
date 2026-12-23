import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, RotateCcw, SlidersHorizontal } from "lucide-react";
import type { PlanningMeta, PlanningPeriod } from "../../lib/planningApi";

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
  isAdmin: boolean;
  meta: PlanningMeta | null;
  fallbackServiceName?: string | null;
  serviceId: number | null;
  departementId: number | null;
  equipeId: number | null;
  posteId: number | null;
  typeHoraireId: number | null;
  onPeriodChange: (period: PlanningPeriod) => void;
  onPrev: () => void;
  onNext: () => void;
  onToday: () => void;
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
  isAdmin,
  meta,
  fallbackServiceName = null,
  serviceId,
  departementId,
  equipeId,
  posteId,
  typeHoraireId,
  onPeriodChange,
  onPrev,
  onNext,
  onToday,
  onServiceChange,
  onDepartementChange,
  onEquipeChange,
  onPosteChange,
  onTypeHoraireChange,
  onResetFilters,
}: PlanningToolbarProps) {
  const [filtersOpen, setFiltersOpen] = useState(true);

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
    (isAdmin && serviceId !== null ? 1 : 0) +
    (departementId !== null ? 1 : 0) +
    (equipeId !== null ? 1 : 0) +
    (posteId !== null ? 1 : 0) +
    (typeHoraireId !== null ? 1 : 0);

  const periodLabel = formatPeriodLabel(period, periodStart, periodEnd);

  const readOnlyServiceName =
    (serviceId !== null
      ? meta?.services.find((service) => service.id === serviceId)?.nom
      : null) ??
    fallbackServiceName ??
    (meta && meta.services.length > 0 ? meta.services[0].nom : null) ??
    "—";

  return (
    <section
      aria-label="Navigation et filtres du planning"
      className="rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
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
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 ${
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
          <button
            type="button"
            onClick={onToday}
            className="inline-flex h-8 items-center rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            Aujourd&apos;hui
          </button>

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
          className="border-t border-slate-200 bg-slate-50/70 px-4 py-3"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end">
            <div>
              {isAdmin ? (
                <>
                  <label
                    htmlFor="planning-filter-service"
                    className="mb-1 block text-xs font-medium text-slate-700"
                  >
                    Service
                  </label>
                  <select
                    id="planning-filter-service"
                    value={serviceId !== null ? String(serviceId) : ""}
                    onChange={(event) =>
                      onServiceChange(parseOptionalSelectId(event.target.value))
                    }
                    className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  >
                    <option value="">Tous les services</option>
                    {(meta?.services ?? []).map((service) => (
                      <option key={service.id} value={String(service.id)}>
                        {service.nom}
                      </option>
                    ))}
                  </select>
                </>
              ) : (
                <div>
                  <span className="mb-1 block text-xs font-medium text-slate-700">Service</span>
                  <div className="flex h-10 items-center rounded-md border border-slate-200 bg-slate-100 px-3 text-sm font-medium text-slate-700 truncate">
                    {readOnlyServiceName}
                  </div>
                </div>
              )}
            </div>

            <div>
              <label
                htmlFor="planning-filter-departement"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Département
              </label>
              <select
                id="planning-filter-departement"
                value={departementId !== null ? String(departementId) : ""}
                onChange={(event) =>
                  onDepartementChange(parseOptionalSelectId(event.target.value))
                }
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les départements</option>
                {filteredDepartements.map((dept) => (
                  <option key={dept.id} value={String(dept.id)}>
                    {dept.nom}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="planning-filter-equipe"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Équipe
              </label>
              <select
                id="planning-filter-equipe"
                value={equipeId !== null ? String(equipeId) : ""}
                onChange={(event) =>
                  onEquipeChange(parseOptionalSelectId(event.target.value))
                }
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Toutes les équipes</option>
                {filteredEquipes.map((team) => (
                  <option key={team.id} value={String(team.id)}>
                    {team.nom}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="planning-filter-poste"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Poste
              </label>
              <select
                id="planning-filter-poste"
                value={posteId !== null ? String(posteId) : ""}
                onChange={(event) =>
                  onPosteChange(parseOptionalSelectId(event.target.value))
                }
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les postes</option>
                {(meta?.postes ?? []).map((poste) => (
                  <option key={poste.id} value={String(poste.id)}>
                    {poste.nom}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="planning-filter-type-horaire"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Type horaire
              </label>
              <select
                id="planning-filter-type-horaire"
                value={typeHoraireId !== null ? String(typeHoraireId) : ""}
                onChange={(event) =>
                  onTypeHoraireChange(parseOptionalSelectId(event.target.value))
                }
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les types</option>
                {(meta?.shift_types ?? []).map((shiftType) => (
                  <option key={shiftType.id} value={String(shiftType.id)}>
                    {shiftType.code} — {shiftType.nom}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {activeFilterCount > 0 && (
            <div className="mt-3 flex justify-end">
              <button
                type="button"
                onClick={onResetFilters}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Réinitialiser</span>
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
