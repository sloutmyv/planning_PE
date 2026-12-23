import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bus,
  CheckCircle2,
  FileDown,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { ApiError } from "../../lib/api";
import { downloadPdfExport } from "../../lib/exportApi";
import type { PlanningMeta } from "../../lib/planningApi";
import {
  generateTransports,
  listTransports,
  updateTransport,
  type TransportGenerateResult,
  type TransportItem,
  type TransportStatut,
  type TypeTransport,
} from "../../lib/transportApi";

export interface PlanningTransportViewProps {
  meta: PlanningMeta | null;
  serviceId: number | null;
  departementId?: number | null;
  equipeId?: number | null;
  startDate: string;
  endDate: string;
  canEdit: boolean;
  onExportPdf?: () => void;
}

const STATUT_LABELS: Record<TransportStatut, string> = {
  planifie: "Planifié",
  confirme: "Confirmé",
  annule: "Annulé",
};

const STATUT_BADGE_CLASSES: Record<TransportStatut, string> = {
  planifie: "bg-slate-100 text-slate-700 ring-slate-300/60",
  confirme: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  annule: "bg-red-50 text-red-700 ring-red-600/20",
};

const STATUT_ORDER: TransportStatut[] = ["planifie", "confirme", "annule"];

const TYPE_LABELS: Record<TypeTransport, string> = {
  aller: "Aller",
  retour: "Retour",
};

function formatDateLongFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    return iso;
  }
  const date = new Date(Date.UTC(year, month - 1, day));
  const formatted = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
  return formatted.charAt(0).toUpperCase() + formatted.slice(1);
}

function formatHourShort(heure: string | null): string | null {
  if (!heure) return null;
  const match = /^(\d{2}:\d{2})/.exec(heure.trim());
  return match ? match[1] : heure.trim();
}

function formatAgentName(item: TransportItem): string {
  const full = [item.user_prenom, item.user_nom].filter(Boolean).join(" ").trim();
  return full || item.user_matricule || `Agent #${item.user_id}`;
}

export default function PlanningTransportView({
  meta,
  serviceId,
  departementId = null,
  equipeId = null,
  startDate,
  endDate,
  canEdit,
  onExportPdf,
}: PlanningTransportViewProps) {
  const [items, setItems] = useState<TransportItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [isExporting, setIsExporting] = useState(false);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState<TypeTransport | "">("");
  const [statutFilter, setStatutFilter] = useState<TransportStatut | "">("");

  // Generation modal state
  const [isGenerateOpen, setIsGenerateOpen] = useState(false);
  const [genServiceId, setGenServiceId] = useState<number | null>(null);
  const [genEquipeIds, setGenEquipeIds] = useState<number[]>([]);
  const [genDateDebut, setGenDateDebut] = useState(startDate);
  const [genDateFin, setGenDateFin] = useState(endDate);
  const [genConserverModifs, setGenConserverModifs] = useState(true);
  const [genPreview, setGenPreview] = useState<TransportGenerateResult | null>(null);
  const [genError, setGenError] = useState<string | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isApplyLoading, setIsApplyLoading] = useState(false);

  const services = meta?.services ?? [];

  const loadTransports = useCallback(async () => {
    if (!startDate || !endDate) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await listTransports({
        service_id: serviceId ?? undefined,
        equipe_id: equipeId ?? undefined,
        type: typeFilter || undefined,
        statut: statutFilter || undefined,
        date_debut: startDate,
        date_fin: endDate,
      });
      setItems(data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Impossible de charger le planning transport.");
      }
    } finally {
      setIsLoading(false);
    }
  }, [serviceId, equipeId, typeFilter, statutFilter, startDate, endDate]);

  useEffect(() => {
    void loadTransports();
  }, [loadTransports]);

  const openGenerateModal = () => {
    const defaultSvc =
      serviceId ?? meta?.default_service_id ?? (services.length > 0 ? services[0].id : null);
    setGenServiceId(defaultSvc);
    setGenEquipeIds(equipeId !== null ? [equipeId] : []);
    setGenDateDebut(startDate);
    setGenDateFin(endDate);
    setGenConserverModifs(true);
    setGenPreview(null);
    setGenError(null);
    setIsGenerateOpen(true);
  };

  const closeGenerateModal = () => {
    if (isPreviewLoading || isApplyLoading) return;
    setIsGenerateOpen(false);
    setGenPreview(null);
    setGenError(null);
  };

  const availableEquipesForModal = useMemo(() => {
    const list = meta?.equipes ?? [];
    if (genServiceId === null) return list;
    return list.filter((eq) => eq.service_id === genServiceId);
  }, [meta?.equipes, genServiceId]);

  const handleGenServiceChange = (nextId: number | null) => {
    setGenServiceId(nextId);
    setGenEquipeIds([]);
    setGenPreview(null);
    setGenError(null);
  };

  const handleToggleGenEquipe = (id: number) => {
    setGenEquipeIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
    setGenPreview(null);
    setGenError(null);
  };

  const handlePreview = async () => {
    if (genServiceId === null) {
      setGenError("Veuillez sélectionner un service.");
      return;
    }
    if (!genDateDebut || !genDateFin || genDateDebut > genDateFin) {
      setGenError("Veuillez saisir une période valide (date de début ≤ date de fin).");
      return;
    }

    setIsPreviewLoading(true);
    setGenError(null);
    setGenPreview(null);
    try {
      const result = await generateTransports({
        service_id: genServiceId,
        date_debut: genDateDebut,
        date_fin: genDateFin,
        equipe_ids: genEquipeIds.length > 0 ? genEquipeIds : null,
        conserver_modifications: genConserverModifs,
        dry_run: true,
      });
      setGenPreview(result);
    } catch (err) {
      if (err instanceof ApiError) {
        setGenError(err.message);
      } else {
        setGenError("Impossible de calculer l'aperçu de génération.");
      }
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleApply = async () => {
    if (!genPreview || genServiceId === null) return;
    setIsApplyLoading(true);
    setGenError(null);
    try {
      const result = await generateTransports({
        service_id: genServiceId,
        date_debut: genDateDebut,
        date_fin: genDateFin,
        equipe_ids: genEquipeIds.length > 0 ? genEquipeIds : null,
        conserver_modifications: genConserverModifs,
        dry_run: false,
      });
      setIsGenerateOpen(false);
      setGenPreview(null);
      setSuccessMessage(
        `Génération terminée : ${result.to_create} créé(s), ${result.to_update} mis à jour, ${result.to_delete} supprimé(s).`,
      );
      await loadTransports();
    } catch (err) {
      if (err instanceof ApiError) {
        setGenError(err.message);
      } else {
        setGenError("Impossible d'appliquer la génération des transports.");
      }
    } finally {
      setIsApplyLoading(false);
    }
  };

  const handleStatutChange = async (item: TransportItem, nextStatut: TransportStatut) => {
    if (item.statut === nextStatut || updatingId !== null) return;
    setUpdatingId(item.id);
    setActionError(null);
    setSuccessMessage(null);
    try {
      const updated = await updateTransport(item.id, { statut: nextStatut });
      setItems((prev) => prev.map((row) => (row.id === updated.id ? updated : row)));
    } catch (err) {
      if (err instanceof ApiError) {
        setActionError(err.message);
      } else {
        setActionError("Impossible de mettre à jour le statut du transport.");
      }
    } finally {
      setUpdatingId(null);
    }
  };

  const handleExportClick = async () => {
    if (onExportPdf) {
      onExportPdf();
      return;
    }
    setIsExporting(true);
    setActionError(null);
    try {
      await downloadPdfExport({
        type: "transport",
        start_date: startDate,
        end_date: endDate,
        service_id: serviceId,
        departement_id: departementId,
        equipe_id: equipeId,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setActionError(err.message);
      } else {
        setActionError("Impossible d'exporter le listing transport en PDF.");
      }
    } finally {
      setIsExporting(false);
    }
  };

  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (typeFilter && item.type !== typeFilter) return false;
      if (statutFilter && item.statut !== statutFilter) return false;
      if (!query) return true;
      const haystack = [
        item.user_nom,
        item.user_prenom,
        item.user_matricule,
        item.equipe_nom,
        item.arret_navette_nom,
        item.trajet_nom,
        item.commentaire,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });
  }, [items, searchQuery, typeFilter, statutFilter]);

  const groupedByDate = useMemo(() => {
    const map = new Map<string, TransportItem[]>();
    for (const item of filteredItems) {
      const list = map.get(item.date);
      if (list) {
        list.push(item);
      } else {
        map.set(item.date, [item]);
      }
    }
    return Array.from(map.entries()).sort(([dateA], [dateB]) => dateA.localeCompare(dateB));
  }, [filteredItems]);

  return (
    <section
      aria-label="Planning transport"
      className="space-y-3"
    >
      {/* Barre de filtres et d'actions */}
      <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[260px]">
            <div className="relative flex-1 min-w-[200px] max-w-xs">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Rechercher un agent ou un arrêt"
                placeholder="Rechercher agent, arrêt, trajet…"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                className="h-9 w-full rounded-md border border-slate-300 bg-white pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            <select
              aria-label="Filtrer par type de transport"
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as TypeTransport | "")}
              className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Tous</option>
              <option value="aller">Aller</option>
              <option value="retour">Retour</option>
            </select>

            <select
              aria-label="Filtrer par statut"
              value={statutFilter}
              onChange={(event) => setStatutFilter(event.target.value as TransportStatut | "")}
              className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            >
              <option value="">Tous</option>
              <option value="planifie">Planifié</option>
              <option value="confirme">Confirmé</option>
              <option value="annule">Annulé</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => void loadTransports()}
              disabled={isLoading}
              aria-label="Actualiser les transports"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              <span className="hidden sm:inline">Actualiser</span>
            </button>

            <button
              type="button"
              onClick={() => void handleExportClick()}
              disabled={isExporting}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60"
            >
              {isExporting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FileDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Exporter PDF</span>
            </button>

            {canEdit && (
              <button
                type="button"
                onClick={openGenerateModal}
                className="inline-flex h-9 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Générer les transports</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Feedback banners */}
      {successMessage && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800"
        >
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{successMessage}</span>
          </span>
          <button
            type="button"
            onClick={() => setSuccessMessage(null)}
            className="text-xs font-medium text-emerald-900 underline hover:text-emerald-950"
          >
            Fermer
          </button>
        </div>
      )}

      {actionError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700"
        >
          <span>{actionError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            className="text-xs font-medium text-red-800 underline hover:text-red-950"
          >
            Fermer
          </button>
        </div>
      )}

      {/* Liste groupée par date */}
      {isLoading ? (
        <div
          role="status"
          aria-label="Chargement des transports"
          className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-600 shadow-sm"
        >
          <Loader2 className="h-5 w-5 animate-spin text-slate-500" aria-hidden="true" />
          <span>Chargement du planning transport…</span>
        </div>
      ) : error ? (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      ) : groupedByDate.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm">
          <Bus className="mx-auto h-8 w-8 text-slate-400" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-slate-900">
            Aucun transport sur cette période
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {canEdit
              ? "Utilisez « Générer les transports » pour calculer automatiquement les navettes à partir du planning."
              : "Aucun trajet n'est planifié pour vos critères actuels."}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {groupedByDate.map(([dateIso, dayItems]) => (
            <div
              key={dateIso}
              className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
            >
              <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-2">
                <h3 className="text-xs font-semibold text-slate-900">
                  {formatDateLongFr(dateIso)}
                </h3>
                <span className="text-xs text-slate-500">
                  {dayItems.length} trajet{dayItems.length > 1 ? "s" : ""}
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50/50 text-left text-[11px] font-medium uppercase tracking-wide text-slate-500">
                    <tr>
                      <th scope="col" className="px-4 py-2">Type</th>
                      <th scope="col" className="px-4 py-2">Agent</th>
                      <th scope="col" className="px-4 py-2">Arrêt navette</th>
                      <th scope="col" className="px-4 py-2">Trajet</th>
                      <th scope="col" className="px-4 py-2">Heure estimée</th>
                      <th scope="col" className="px-4 py-2">Statut</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dayItems.map((item) => {
                      const hourShort = formatHourShort(item.heure_estimee);
                      const isRowUpdating = updatingId === item.id;
                      const agentName = formatAgentName(item);

                      return (
                        <tr key={item.id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-2.5 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${
                                item.type === "aller"
                                  ? "bg-blue-50 text-blue-700 ring-blue-600/20"
                                  : "bg-amber-50 text-amber-800 ring-amber-600/20"
                              }`}
                            >
                              {TYPE_LABELS[item.type]}
                            </span>
                          </td>

                          <td className="px-4 py-2.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-medium text-slate-900">{agentName}</span>
                              {item.is_manual && (
                                <span className="inline-flex items-center rounded bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700 ring-1 ring-inset ring-violet-600/20">
                                  Manuel
                                </span>
                              )}
                            </div>
                            <p className="text-[11px] text-slate-500">
                              {[item.user_matricule, item.equipe_nom].filter(Boolean).join(" · ") ||
                                "—"}
                            </p>
                          </td>

                          <td className="px-4 py-2.5 text-slate-800">
                            <p className="font-medium">{item.arret_navette_nom}</p>
                            {item.commentaire && (
                              <p className="text-[11px] text-slate-500">{item.commentaire}</p>
                            )}
                          </td>

                          <td className="px-4 py-2.5 text-slate-700">
                            {item.trajet_nom ?? "—"}
                          </td>

                          <td className="px-4 py-2.5 whitespace-nowrap font-mono text-slate-800">
                            {hourShort ?? "—"}
                          </td>

                          <td className="px-4 py-2.5 whitespace-nowrap">
                            {canEdit ? (
                              <div
                                role="group"
                                aria-label={`Statut du transport de ${agentName}`}
                                className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 p-0.5"
                              >
                                {STATUT_ORDER.map((statut) => {
                                  const isActive = item.statut === statut;
                                  const activeStyle =
                                    statut === "confirme"
                                      ? "bg-emerald-600 text-white shadow-sm"
                                      : statut === "annule"
                                        ? "bg-red-600 text-white shadow-sm"
                                        : "bg-white text-slate-900 shadow-sm";
                                  return (
                                    <button
                                      key={statut}
                                      type="button"
                                      disabled={isRowUpdating}
                                      aria-pressed={isActive}
                                      onClick={() => void handleStatutChange(item, statut)}
                                      className={`rounded px-2 py-1 text-[11px] font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-50 ${
                                        isActive
                                          ? activeStyle
                                          : "text-slate-600 hover:text-slate-900"
                                      }`}
                                    >
                                      {STATUT_LABELS[statut]}
                                    </button>
                                  );
                                })}
                              </div>
                            ) : (
                              <span
                                className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${STATUT_BADGE_CLASSES[item.statut]}`}
                              >
                                {STATUT_LABELS[item.statut]}
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modale Générer les transports */}
      {isGenerateOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="generate-transport-title"
        >
          <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2
                id="generate-transport-title"
                className="text-base font-semibold text-slate-900"
              >
                Générer les transports
              </h2>
              <button
                type="button"
                aria-label="Fermer"
                onClick={closeGenerateModal}
                disabled={isPreviewLoading || isApplyLoading}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="space-y-4 px-5 py-4 text-sm">
              <div>
                <label
                  htmlFor="gen-service"
                  className="block text-xs font-medium text-slate-700 mb-1"
                >
                  Service
                </label>
                <select
                  id="gen-service"
                  value={genServiceId !== null ? String(genServiceId) : ""}
                  onChange={(event) => {
                    const val = event.target.value ? Number(event.target.value) : null;
                    handleGenServiceChange(
                      val !== null && Number.isInteger(val) && val > 0 ? val : null,
                    );
                  }}
                  disabled={serviceId !== null && services.length <= 1}
                  className="h-9 w-full rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 disabled:bg-slate-100"
                >
                  <option value="">Sélectionner un service</option>
                  {services.map((service) => (
                    <option key={service.id} value={String(service.id)}>
                      {service.nom}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label
                    htmlFor="gen-date-debut"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Date début
                  </label>
                  <input
                    id="gen-date-debut"
                    type="date"
                    value={genDateDebut}
                    onChange={(event) => {
                      setGenDateDebut(event.target.value);
                      setGenPreview(null);
                      setGenError(null);
                    }}
                    className="h-9 w-full rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  />
                </div>
                <div>
                  <label
                    htmlFor="gen-date-fin"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Date fin
                  </label>
                  <input
                    id="gen-date-fin"
                    type="date"
                    value={genDateFin}
                    onChange={(event) => {
                      setGenDateFin(event.target.value);
                      setGenPreview(null);
                      setGenError(null);
                    }}
                    className="h-9 w-full rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  />
                </div>
              </div>

              {availableEquipesForModal.length > 0 && (
                <div>
                  <span className="block text-xs font-medium text-slate-700 mb-1.5">
                    Équipes (optionnel — toutes par défaut)
                  </span>
                  <div className="max-h-32 overflow-y-auto rounded-md border border-slate-200 bg-slate-50/50 p-2 space-y-1">
                    {availableEquipesForModal.map((equipe) => (
                      <label
                        key={equipe.id}
                        className="flex items-center gap-2 rounded px-1.5 py-1 text-xs text-slate-800 hover:bg-white cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={genEquipeIds.includes(equipe.id)}
                          onChange={() => handleToggleGenEquipe(equipe.id)}
                          className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                        />
                        <span>{equipe.nom}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}

              <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={genConserverModifs}
                  onChange={(event) => {
                    setGenConserverModifs(event.target.checked);
                    setGenPreview(null);
                    setGenError(null);
                  }}
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                <span>Conserver les modifications manuelles</span>
              </label>

              {genError && (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {genError}
                </div>
              )}

              {genPreview && (
                <div
                  aria-label="Résultat de l'aperçu"
                  className="rounded-lg border border-blue-200 bg-blue-50/70 p-3 space-y-2"
                >
                  <p className="text-xs font-semibold text-blue-900">
                    Aperçu de la génération ({genPreview.total_targeted} ciblé
                    {genPreview.total_targeted > 1 ? "s" : ""})
                  </p>
                  <dl className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                    <div className="rounded bg-white px-2.5 py-1.5 border border-blue-100">
                      <dt className="text-slate-500">À créer</dt>
                      <dd className="font-semibold text-emerald-700 text-sm">
                        {genPreview.to_create}
                      </dd>
                    </div>
                    <div className="rounded bg-white px-2.5 py-1.5 border border-blue-100">
                      <dt className="text-slate-500">À mettre à jour</dt>
                      <dd className="font-semibold text-blue-700 text-sm">
                        {genPreview.to_update}
                      </dd>
                    </div>
                    <div className="rounded bg-white px-2.5 py-1.5 border border-blue-100">
                      <dt className="text-slate-500">À supprimer</dt>
                      <dd className="font-semibold text-red-700 text-sm">
                        {genPreview.to_delete}
                      </dd>
                    </div>
                    <div className="rounded bg-white px-2.5 py-1.5 border border-blue-100">
                      <dt className="text-slate-500">Préservés</dt>
                      <dd className="font-semibold text-slate-800 text-sm">
                        {genPreview.preserved}
                      </dd>
                    </div>
                    <div className="rounded bg-white px-2.5 py-1.5 border border-blue-100 sm:col-span-2">
                      <dt className="text-slate-500">Sans arrêt affecté</dt>
                      <dd className="font-semibold text-amber-700 text-sm">
                        {genPreview.skipped_no_arret}
                      </dd>
                    </div>
                  </dl>
                </div>
              )}
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-slate-200 px-5 py-3">
              <button
                type="button"
                onClick={closeGenerateModal}
                disabled={isPreviewLoading || isApplyLoading}
                className="inline-flex h-9 items-center rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60"
              >
                Annuler
              </button>

              <button
                type="button"
                onClick={() => void handlePreview()}
                disabled={isPreviewLoading || isApplyLoading}
                className="inline-flex h-9 items-center gap-1.5 rounded-md border border-blue-300 bg-blue-50 px-3 text-xs font-semibold text-blue-800 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60"
              >
                {isPreviewLoading && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                )}
                <span>Aperçu</span>
              </button>

              <button
                type="button"
                onClick={() => void handleApply()}
                disabled={!genPreview || isPreviewLoading || isApplyLoading}
                className="inline-flex h-9 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-xs font-semibold text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isApplyLoading && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                )}
                <span>Appliquer</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
