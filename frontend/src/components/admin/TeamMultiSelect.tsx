import { useMemo, useState } from "react";
import type { Departement, Service, Team } from "../../lib/adminApi";

export interface TeamMultiSelectProps {
  idPrefix: string;
  equipes: Team[];
  departements: Departement[];
  services: Service[];
  selectedIds: number[];
  onChange: (ids: number[]) => void;
  disabled?: boolean;
}

export default function TeamMultiSelect({
  idPrefix,
  equipes,
  departements,
  services,
  selectedIds,
  onChange,
  disabled = false,
}: TeamMultiSelectProps) {
  const [serviceFilter, setServiceFilter] = useState("");

  const departementMap = useMemo(() => {
    const map = new Map<number, Departement>();
    for (const dept of departements) {
      map.set(dept.id, dept);
    }
    return map;
  }, [departements]);

  const serviceNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const service of services) {
      map.set(service.id, service.nom);
    }
    return map;
  }, [services]);

  const visibleEquipes = useMemo(() => {
    if (!serviceFilter) {
      return equipes;
    }
    const targetServiceId = Number(serviceFilter);
    return equipes.filter((team) => {
      const dept = departementMap.get(team.departement_id);
      return dept?.service_id === targetServiceId;
    });
  }, [equipes, serviceFilter, departementMap]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  const handleToggle = (teamId: number) => {
    if (selectedSet.has(teamId)) {
      onChange(selectedIds.filter((id) => id !== teamId));
    } else {
      onChange([...selectedIds, teamId]);
    }
  };

  const handleSelectAllVisible = () => {
    const next = new Set(selectedIds);
    for (const team of visibleEquipes) {
      next.add(team.id);
    }
    onChange(Array.from(next));
  };

  const handleDeselectAll = () => {
    onChange([]);
  };

  const legendLabel =
    selectedIds.length > 0
      ? `Équipes (${selectedIds.length} sélectionnée(s))`
      : "Équipes";

  return (
    <fieldset className="space-y-2.5" disabled={disabled}>
      <legend className="text-sm font-medium text-slate-700">{legendLabel}</legend>

      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={`${idPrefix}-service-filter`} className="sr-only">
          Filtrer les équipes par service
        </label>
        <select
          id={`${idPrefix}-service-filter`}
          value={serviceFilter}
          onChange={(e) => setServiceFilter(e.target.value)}
          className="h-10 min-w-[180px] flex-1 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
        >
          <option value="">Tous les services</option>
          {services.map((service) => (
            <option key={service.id} value={service.id}>
              {service.nom}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={handleSelectAllVisible}
          disabled={disabled || visibleEquipes.length === 0}
          className="inline-flex h-10 items-center justify-center rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          Tout sélectionner
        </button>

        <button
          type="button"
          onClick={handleDeselectAll}
          disabled={disabled || selectedIds.length === 0}
          className="inline-flex h-10 items-center justify-center rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          Tout désélectionner
        </button>
      </div>

      <div className="max-h-44 overflow-y-auto rounded-lg border border-slate-300 bg-white divide-y divide-slate-100">
        {visibleEquipes.length === 0 ? (
          <p className="px-3 py-4 text-center text-xs text-slate-500">
            Aucune équipe disponible pour ce service.
          </p>
        ) : (
          visibleEquipes.map((team) => {
            const checkboxId = `${idPrefix}-team-${team.id}`;
            const dept = departementMap.get(team.departement_id);
            const deptName = team.departement_nom ?? dept?.nom ?? null;
            const serviceName =
              dept?.service_nom ??
              (dept ? (serviceNameMap.get(dept.service_id) ?? null) : null);
            const attachmentLabel = [deptName, serviceName]
              .filter(Boolean)
              .join(" · ");
            const isChecked = selectedSet.has(team.id);

            return (
              <div
                key={team.id}
                className="flex items-center gap-3 px-3 py-2 hover:bg-slate-50/70"
              >
                <input
                  id={checkboxId}
                  type="checkbox"
                  checked={isChecked}
                  onChange={() => handleToggle(team.id)}
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-2 focus:ring-blue-600"
                />
                <label
                  htmlFor={checkboxId}
                  className="flex min-w-0 flex-1 cursor-pointer items-center justify-between gap-2 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    {team.couleur && (
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: team.couleur }}
                        aria-hidden="true"
                      />
                    )}
                    <span className="truncate font-medium text-slate-900">
                      {team.nom}
                    </span>
                  </span>
                  {attachmentLabel && (
                    <span className="shrink-0 text-xs text-slate-500">
                      {attachmentLabel}
                    </span>
                  )}
                </label>
              </div>
            );
          })
        )}
      </div>
    </fieldset>
  );
}
