import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  FileDown,
  Info,
  Loader2,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import {
  fetchAllPages,
  listDepartements,
  listEquipes,
  type Departement,
  type Service,
  type Team,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";
import { downloadPdfExport } from "../../lib/exportApi";
import {
  getDailyTransportLists,
  listTransportConfigs,
  runAutoGenerateTransports,
  upsertTransportConfig,
  type AutoGenerateFrequency,
  type DailyTransportDay,
  type TransportAutoGenerateServiceResult,
  type TransportConfig,
} from "../../lib/transportApi";
import { TransportGenerateModal } from "../planning/TransportPlanningModals";

export interface TransportListsTabProps {
  services: Service[];
}

type SubTab = "listes" | "regles";
type TemporalFilter = "all" | "upcoming" | "past";

interface ScheduleDraft {
  auto_generate_enabled: boolean;
  auto_generate_frequency: AutoGenerateFrequency;
  auto_generate_time: string;
  auto_generate_weekday: number;
  horizon_mois: number;
  purge_previous_months: boolean;
}

const WEEKDAY_LABELS: { value: number; label: string }[] = [
  { value: 0, label: "Lundi" },
  { value: 1, label: "Mardi" },
  { value: 2, label: "Mercredi" },
  { value: 3, label: "Jeudi" },
  { value: 4, label: "Vendredi" },
  { value: 5, label: "Samedi" },
  { value: 6, label: "Dimanche" },
];

function getErrMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message;
  return fallback;
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function toIsoLocal(dt: Date): string {
  return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`;
}

function getMonthBounds(year: number, monthZero: number): { start: string; end: string } {
  const first = new Date(year, monthZero, 1);
  const last = new Date(year, monthZero + 1, 0);
  return { start: toIsoLocal(first), end: toIsoLocal(last) };
}

function getPresetRange(
  preset: "m_m1" | "m" | "m1" | "from_today",
): { start: string; end: string } {
  const now = new Date();
  const y = now.getFullYear();
  const m = now.getMonth();
  const current = getMonthBounds(y, m);
  const next = getMonthBounds(y, m + 1);
  if (preset === "m") return current;
  if (preset === "m1") return next;
  if (preset === "from_today") return { start: toIsoLocal(now), end: next.end };
  return { start: current.start, end: next.end };
}

function formatHourShort(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^(\d{2}:\d{2})/.exec(value.trim());
  return match ? match[1] : value.trim();
}

function formatDateFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatDateLongFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const dt = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
  const label = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(dt);
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function formatDateTimeLocal(iso: string | null | undefined, tz?: string): string {
  if (!iso) return "Jamais";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("fr-FR", {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: tz || "Pacific/Noumea",
    }).format(dt);
  } catch {
    return dt.toLocaleString("fr-FR");
  }
}

function draftFromConfig(cfg: TransportConfig): ScheduleDraft {
  return {
    auto_generate_enabled: cfg.auto_generate_enabled ?? true,
    auto_generate_frequency: cfg.auto_generate_frequency ?? "daily",
    auto_generate_time: formatHourShort(cfg.auto_generate_time) === "—"
      ? "00:00"
      : formatHourShort(cfg.auto_generate_time),
    auto_generate_weekday: cfg.auto_generate_weekday ?? 0,
    horizon_mois: cfg.horizon_mois ?? 2,
    purge_previous_months: cfg.purge_previous_months ?? true,
  };
}

export default function TransportListsTab({ services }: TransportListsTabProps) {
  const [subTab, setSubTab] = useState<SubTab>("listes");

  // Filtres de la vue listes
  const [defaultRange] = useState(() => getPresetRange("m_m1"));
  const [serviceFilter, setServiceFilter] = useState<string>("");
  const [startDate, setStartDate] = useState(defaultRange.start);
  const [endDate, setEndDate] = useState(defaultRange.end);
  const [temporalFilter, setTemporalFilter] = useState<TemporalFilter>("all");
  const [selectedDay, setSelectedDay] = useState<string>("");
  const [expandedDays, setExpandedDays] = useState<Set<string>>(() => new Set());

  // Données listes
  const [days, setDays] = useState<DailyTransportDay[]>([]);
  const [isLoadingLists, setIsLoadingLists] = useState(false);
  const [listsError, setListsError] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);

  // Régénération immédiate (bypass)
  const [isRunningBypass, setIsRunningBypass] = useState(false);
  const [bypassResults, setBypassResults] = useState<TransportAutoGenerateServiceResult[] | null>(
    null,
  );
  const [bypassError, setBypassError] = useState<string | null>(null);

  // Modale génération personnalisée (période / équipes / aperçu)
  const [genModalOpen, setGenModalOpen] = useState(false);
  const [teamsForModal, setTeamsForModal] = useState<
    { id: number; nom: string; service_id: number }[]
  >([]);

  // Configuration de planification auto
  const [configs, setConfigs] = useState<TransportConfig[]>([]);
  const [configsLoading, setConfigsLoading] = useState(false);
  const [configsError, setConfigsError] = useState<string | null>(null);
  const [scheduleDrafts, setScheduleDrafts] = useState<Record<number, ScheduleDraft>>({});
  const [savingServiceId, setSavingServiceId] = useState<number | null>(null);
  const [savedServiceId, setSavedServiceId] = useState<number | null>(null);
  const [cardErrors, setCardErrors] = useState<Record<number, string>>({});

  useEffect(() => {
    if (!serviceFilter && services.length > 0) {
      setServiceFilter(String(services[0].id));
    }
  }, [services, serviceFilter]);

  const loadConfigs = useCallback(async () => {
    setConfigsLoading(true);
    setConfigsError(null);
    try {
      const items = await listTransportConfigs();
      setConfigs(items);
      const nextDrafts: Record<number, ScheduleDraft> = {};
      for (const cfg of items) {
        nextDrafts[cfg.service_id] = draftFromConfig(cfg);
      }
      setScheduleDrafts(nextDrafts);
    } catch (err) {
      setConfigsError(
        getErrMsg(err, "Impossible de charger la planification automatique."),
      );
    } finally {
      setConfigsLoading(false);
    }
  }, []);

  const loadLists = useCallback(async () => {
    if (!startDate || !endDate || endDate < startDate) {
      return;
    }
    setIsLoadingLists(true);
    setListsError(null);
    try {
      const svcId = serviceFilter ? Number(serviceFilter) : undefined;
      const items = await getDailyTransportLists({
        service_id: svcId,
        date_debut: startDate,
        date_fin: endDate,
      });
      setDays(items);
    } catch (err) {
      setListsError(getErrMsg(err, "Impossible de charger les listes de transport."));
    } finally {
      setIsLoadingLists(false);
    }
  }, [serviceFilter, startDate, endDate]);

  useEffect(() => {
    void loadConfigs();
  }, [loadConfigs]);

  useEffect(() => {
    if (subTab === "listes") {
      void loadLists();
    }
  }, [subTab, loadLists]);

  const loadTeamsForModal = useCallback(async () => {
    try {
      const [eqList, deptList]: [Team[], Departement[]] = await Promise.all([
        fetchAllPages((page, pageSize) => listEquipes({ page, page_size: pageSize }), 200),
        fetchAllPages((page, pageSize) => listDepartements({ page, page_size: pageSize }), 200),
      ]);
      const svcByDept = new Map<number, number>();
      for (const d of deptList) {
        svcByDept.set(d.id, d.service_id);
      }
      setTeamsForModal(
        eqList
          .map((eq) => ({
            id: eq.id,
            nom: eq.nom,
            service_id: eq.service_id ?? svcByDept.get(eq.departement_id) ?? 0,
          }))
          .filter((eq) => eq.service_id > 0),
      );
    } catch {
      setTeamsForModal([]);
    }
  }, []);

  const openCustomGenerateModal = () => {
    void loadTeamsForModal();
    setGenModalOpen(true);
  };

  const applyPreset = (preset: "m_m1" | "m" | "m1" | "from_today") => {
    const r = getPresetRange(preset);
    setStartDate(r.start);
    setEndDate(r.end);
    setSelectedDay("");
  };

  const handleRunBypass = async (targetServiceId?: number | null) => {
    setIsRunningBypass(true);
    setBypassError(null);
    setBypassResults(null);
    try {
      const svcId =
        targetServiceId !== undefined
          ? targetServiceId
          : serviceFilter
            ? Number(serviceFilter)
            : null;
      const res = await runAutoGenerateTransports({
        service_id: svcId,
        conserver_modifications: true,
      });
      setBypassResults(res.results);
      await Promise.all([loadLists(), loadConfigs()]);
    } catch (err) {
      setBypassError(
        getErrMsg(err, "Impossible de régénérer immédiatement les navettes."),
      );
    } finally {
      setIsRunningBypass(false);
    }
  };

  const handleExportPdf = async () => {
    setIsExporting(true);
    setListsError(null);
    try {
      await downloadPdfExport({
        type: "transport",
        start_date: selectedDay || startDate,
        end_date: selectedDay || endDate,
        service_id: serviceFilter ? Number(serviceFilter) : null,
      });
    } catch (err) {
      setListsError(getErrMsg(err, "Impossible d'exporter le PDF transport."));
    } finally {
      setIsExporting(false);
    }
  };

  const updateDraft = (serviceId: number, patch: Partial<ScheduleDraft>) => {
    setScheduleDrafts((prev) => ({
      ...prev,
      [serviceId]: {
        ...(prev[serviceId] ?? {
          auto_generate_enabled: true,
          auto_generate_frequency: "daily" as AutoGenerateFrequency,
          auto_generate_time: "00:00",
          auto_generate_weekday: 0,
          horizon_mois: 2,
          purge_previous_months: true,
        }),
        ...patch,
      },
    }));
    if (savedServiceId === serviceId) {
      setSavedServiceId(null);
    }
    setCardErrors((prev) => {
      if (!(serviceId in prev)) return prev;
      const next = { ...prev };
      delete next[serviceId];
      return next;
    });
  };

  const handleSaveSchedule = async (serviceId: number) => {
    const draft = scheduleDrafts[serviceId];
    if (!draft) return;
    setSavingServiceId(serviceId);
    setSavedServiceId(null);
    setCardErrors((prev) => {
      const next = { ...prev };
      delete next[serviceId];
      return next;
    });
    try {
      const updated = await upsertTransportConfig(serviceId, {
        auto_generate_enabled: draft.auto_generate_enabled,
        auto_generate_frequency: draft.auto_generate_frequency,
        auto_generate_time: `${draft.auto_generate_time}:00`,
        auto_generate_weekday: draft.auto_generate_weekday,
        horizon_mois: draft.horizon_mois,
        purge_previous_months: draft.purge_previous_months,
      });
      setConfigs((prev) =>
        prev.map((cfg) => (cfg.service_id === serviceId ? updated : cfg)),
      );
      setScheduleDrafts((prev) => ({
        ...prev,
        [serviceId]: draftFromConfig(updated),
      }));
      setSavedServiceId(serviceId);
    } catch (err) {
      setCardErrors((prev) => ({
        ...prev,
        [serviceId]: getErrMsg(
          err,
          "Impossible d'enregistrer la planification automatique.",
        ),
      }));
    } finally {
      setSavingServiceId(null);
    }
  };

  const visibleDays = useMemo(() => {
    return days.filter((d) => {
      if (selectedDay && d.date !== selectedDay) return false;
      const status = d.temporal_status ?? "future";
      if (temporalFilter === "past" && status !== "past") return false;
      if (temporalFilter === "upcoming" && status === "past") return false;
      return true;
    });
  }, [days, selectedDay, temporalFilter]);

  const toggleDay = (dayIso: string) => {
    setExpandedDays((prev) => {
      const next = new Set(prev);
      if (next.has(dayIso)) {
        next.delete(dayIso);
      } else {
        next.add(dayIso);
      }
      return next;
    });
  };

  const expandAllVisibleDays = () => {
    setExpandedDays((prev) => {
      const next = new Set(prev);
      for (const d of visibleDays) {
        next.add(d.date);
      }
      return next;
    });
  };

  const collapseAllDays = () => {
    setExpandedDays(new Set());
  };

  const allVisibleExpanded =
    visibleDays.length > 0 && visibleDays.every((d) => expandedDays.has(d.date));

  const serviceOptions = useMemo(() => {
    if (services.length > 0) return services;
    return configs.map((c) => ({
      id: c.service_id,
      nom: c.service_nom ?? `Service #${c.service_id}`,
      code: c.service_code ?? "",
    }));
  }, [services, configs]);

  return (
    <div className="space-y-4">
      {/* Sous-onglets */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label="Sous-sections listes de transport"
          className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 text-xs font-medium"
        >
          <button
            type="button"
            role="tab"
            id="subtab-transport-listes"
            aria-selected={subTab === "listes"}
            onClick={() => setSubTab("listes")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
              subTab === "listes"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Listes journalières</span>
          </button>
          <button
            type="button"
            role="tab"
            id="subtab-transport-regles"
            aria-selected={subTab === "regles"}
            onClick={() => setSubTab("regles")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
              subTab === "regles"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Règles de génération</span>
          </button>
        </div>

        <button
          type="button"
          onClick={() => void handleRunBypass()}
          disabled={isRunningBypass}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 text-xs font-semibold text-white shadow-sm hover:bg-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
        >
          {isRunningBypass ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>Régénérer maintenant (M et M+1)</span>
        </button>
      </div>

      {/* Bilan régénération immédiate (bypass) */}
      {bypassError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
          <span>{bypassError}</span>
        </div>
      )}

      {bypassResults && bypassResults.length > 0 && (
        <div
          role="status"
          className="space-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              <span>Régénération immédiate terminée</span>
            </span>
            <button
              type="button"
              onClick={() => setBypassResults(null)}
              className="text-emerald-800 underline hover:text-emerald-950"
            >
              Fermer
            </button>
          </div>
          {bypassResults.map((res) => (
            <div key={res.service_id} className="space-y-1 border-t border-emerald-200/70 pt-2">
              <p className="font-medium">
                {res.service_nom} : {res.summary}
              </p>
              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Créés : <strong>{res.to_create}</strong>
                </span>
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Maj : <strong>{res.to_update}</strong>
                </span>
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Suppr. : <strong>{res.to_delete}</strong>
                </span>
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Purgés (M-1) : <strong>{res.purged_old}</strong>
                </span>
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Manuels conservés : <strong>{res.preserved}</strong>
                </span>
                <span className="rounded bg-white/80 px-2 py-0.5">
                  Sans trajet : <strong>{res.skipped_no_trajet}</strong>
                </span>
              </div>
              {res.unmatched_samples.length > 0 && (
                <div className="mt-1 rounded border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-amber-900">
                  <p className="inline-flex items-center gap-1 font-semibold">
                    <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
                    <span>Créneaux sans heure sur site correspondante :</span>
                  </p>
                  <ul className="list-disc pl-5 mt-0.5">
                    {res.unmatched_samples.map((s, idx) => (
                      <li key={idx}>{s}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Sous-onglet 1 : Listes journalières */}
      {subTab === "listes" && (
        <div
          role="tabpanel"
          aria-labelledby="subtab-transport-listes"
          className="space-y-4"
        >
          {/* Barre de filtres et actions */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-1">
                <label
                  htmlFor="tr-lists-service"
                  className="block text-xs font-medium text-slate-700"
                >
                  Service
                </label>
                <select
                  id="tr-lists-service"
                  value={serviceFilter}
                  onChange={(event) => {
                    setServiceFilter(event.target.value);
                    setSelectedDay("");
                  }}
                  className="h-9 min-w-[180px] rounded-lg border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Tous les services</option>
                  {serviceOptions.map((s) => (
                    <option key={s.id} value={String(s.id)}>
                      {s.nom}
                      {s.code ? ` (${s.code})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="tr-lists-start"
                  className="block text-xs font-medium text-slate-700"
                >
                  Du
                </label>
                <input
                  id="tr-lists-start"
                  type="date"
                  value={startDate}
                  onChange={(event) => {
                    setStartDate(event.target.value);
                    setSelectedDay("");
                  }}
                  className="h-9 rounded-lg border border-slate-300 px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="tr-lists-end"
                  className="block text-xs font-medium text-slate-700"
                >
                  Au
                </label>
                <input
                  id="tr-lists-end"
                  type="date"
                  value={endDate}
                  onChange={(event) => {
                    setEndDate(event.target.value);
                    setSelectedDay("");
                  }}
                  className="h-9 rounded-lg border border-slate-300 px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="flex flex-wrap items-center gap-1.5 pb-0.5">
                <button
                  type="button"
                  onClick={() => applyPreset("m_m1")}
                  className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  M et M+1
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset("m")}
                  className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Mois M
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset("m1")}
                  className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Mois M+1
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset("from_today")}
                  className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Depuis aujourd&apos;hui
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
              <div className="flex flex-wrap items-center gap-2">
                <div
                  role="group"
                  aria-label="Filtrer par temporalité"
                  className="inline-flex overflow-hidden rounded-lg border border-slate-300 divide-x divide-slate-300 text-xs font-medium"
                >
                  {(
                    [
                      { id: "all", label: "Tous" },
                      { id: "upcoming", label: "À venir" },
                      { id: "past", label: "Passés" },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      aria-pressed={temporalFilter === item.id}
                      onClick={() => setTemporalFilter(item.id)}
                      className={`h-8 px-2.5 transition-colors ${
                        temporalFilter === item.id
                          ? "bg-slate-900 text-white"
                          : "bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>

                {days.length > 0 && (
                  <select
                    aria-label="Aller à un jour"
                    value={selectedDay}
                    onChange={(event) => {
                      const val = event.target.value;
                      setSelectedDay(val);
                      if (val) {
                        setExpandedDays((prev) => {
                          const next = new Set(prev);
                          next.add(val);
                          return next;
                        });
                      }
                    }}
                    className="h-8 rounded-lg border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">Tous les jours ({days.length})</option>
                    {days.map((d) => (
                      <option key={d.date} value={d.date}>
                        {formatDateFr(d.date)} ({d.total_passagers} pass.)
                      </option>
                    ))}
                  </select>
                )}

                {visibleDays.length > 0 && (
                  <button
                    type="button"
                    onClick={allVisibleExpanded ? collapseAllDays : expandAllVisibleDays}
                    className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {allVisibleExpanded ? (
                      <>
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Tout plier</span>
                      </>
                    ) : (
                      <>
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Tout déplier</span>
                      </>
                    )}
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={openCustomGenerateModal}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Sparkles className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                  <span>Générer (période…)</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleExportPdf()}
                  disabled={isExporting || isLoadingLists || visibleDays.length === 0}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {isExporting ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <FileDown className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>Exporter PDF</span>
                </button>
              </div>
            </div>
          </div>

          {listsError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{listsError}</span>
            </div>
          )}

          {isLoadingLists ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-12 text-sm text-slate-500 shadow-sm">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Chargement des listes de transport…</span>
            </div>
          ) : visibleDays.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-10 text-center text-sm text-slate-500 shadow-sm">
              Aucune navette planifiée sur cette période.
            </div>
          ) : (
            <div className="space-y-4">
              {visibleDays.map((day) => {
                const status = day.temporal_status ?? "future";
                const isPastDay = status === "past";
                const isToday = status === "today";
                const bannerClass = isPastDay
                  ? "bg-slate-500"
                  : isToday
                    ? "bg-teal-700"
                    : "bg-slate-800";
                const badgeClass = isPastDay
                  ? "bg-slate-200 text-slate-800"
                  : isToday
                    ? "bg-teal-100 text-teal-900"
                    : "bg-sky-100 text-sky-900";
                const badgeLabel = isPastDay
                  ? "Passé"
                  : isToday
                    ? "Aujourd'hui"
                    : "À venir";

                const isExpanded = expandedDays.has(day.date);
                const allerCount = day.creneaux
                  .filter((c) => c.type === "aller")
                  .reduce((acc, c) => acc + c.total_passagers, 0);
                const retourCount = day.creneaux
                  .filter((c) => c.type === "retour")
                  .reduce((acc, c) => acc + c.total_passagers, 0);

                return (
                  <section
                    key={day.date}
                    data-temporal-status={status}
                    className={`rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm ${
                      isPastDay ? "opacity-80" : ""
                    }`}
                  >
                    <button
                      type="button"
                      aria-expanded={isExpanded}
                      onClick={() => toggleDay(day.date)}
                      className={`w-full flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-left text-xs font-semibold text-white transition-opacity hover:opacity-95 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-white/60 ${bannerClass}`}
                    >
                      <div className="flex items-center gap-2">
                        {isExpanded ? (
                          <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
                        ) : (
                          <ChevronRight className="h-4 w-4 shrink-0" aria-hidden="true" />
                        )}
                        <span>{formatDateLongFr(day.date)}</span>
                        <span
                          className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${badgeClass}`}
                        >
                          {badgeLabel}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {allerCount > 0 && (
                          <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-600/90 px-2 py-0.5 text-[10px] font-medium text-white">
                            <ArrowUp className="h-2.5 w-2.5" aria-hidden="true" />
                            <span>{allerCount}</span>
                          </span>
                        )}
                        {retourCount > 0 && (
                          <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-500/90 px-2 py-0.5 text-[10px] font-medium text-white">
                            <ArrowDown className="h-2.5 w-2.5" aria-hidden="true" />
                            <span>{retourCount}</span>
                          </span>
                        )}
                        <span>
                          {day.total_passagers} passager{day.total_passagers > 1 ? "s" : ""}
                        </span>
                      </div>
                    </button>

                    {isExpanded && (
                    <div className="divide-y divide-slate-200">
                      {day.creneaux.map((slot, sIdx) => {
                        const isAller = slot.type === "aller";
                        const slotIsPast = slot.is_past ?? isPastDay;
                        return (
                          <div
                            key={`${day.date}-${slot.type}-${slot.heure_sur_site}-${sIdx}`}
                            className="p-3.5 space-y-2.5"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                              <div className="flex items-center gap-2 font-semibold text-slate-900">
                                <span
                                  className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-white ${
                                    isAller ? "bg-emerald-600" : "bg-amber-600"
                                  }`}
                                >
                                  {isAller ? (
                                    <ArrowUp className="h-3 w-3" aria-hidden="true" />
                                  ) : (
                                    <ArrowDown className="h-3 w-3" aria-hidden="true" />
                                  )}
                                </span>
                                <span>
                                  {isAller
                                    ? `Vers service — Arrivée site ${formatHourShort(slot.heure_sur_site)}`
                                    : `Vers domicile — Départ site ${formatHourShort(slot.heure_sur_site)}`}
                                </span>
                                <span className="font-normal text-slate-500">
                                  ({slot.total_passagers} passager{slot.total_passagers > 1 ? "s" : ""})
                                </span>
                              </div>
                              <span
                                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                                  slotIsPast
                                    ? "bg-slate-100 text-slate-600 border border-slate-200"
                                    : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                }`}
                              >
                                <Clock className="h-2.5 w-2.5" aria-hidden="true" />
                                <span>{slotIsPast ? "Passé" : "À venir"}</span>
                              </span>
                            </div>

                            <div className="space-y-2 pl-2">
                              {slot.trajets.map((tr, tIdx) => {
                                const servedArrets = tr.arrets.filter(
                                  (a) => a.passagers.length > 0,
                                );
                                return (
                                  <div
                                    key={`${tr.trajet_id ?? "none"}-${tIdx}`}
                                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 space-y-1.5"
                                  >
                                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                                      <span className="font-semibold text-blue-900">
                                        {tr.trajet_nom}
                                        {tr.heure_depart && (
                                          <span className="ml-1.5 font-mono font-normal text-slate-600">
                                            Départ {formatHourShort(tr.heure_depart)}
                                          </span>
                                        )}
                                      </span>
                                      <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-700">
                                        {tr.total_passagers} passager
                                        {tr.total_passagers > 1 ? "s" : ""}
                                      </span>
                                    </div>

                                    {tr.correspondance_sources.length > 0 && (
                                      <p className="text-[11px] text-sky-700">
                                        {isAller
                                          ? `En correspondance depuis : ${tr.correspondance_sources.join(", ")}`
                                          : `Correspondance vers : ${tr.correspondance_sources.join(", ")}`}
                                      </p>
                                    )}

                                    {servedArrets.length > 0 ? (
                                      <div className="overflow-x-auto rounded border border-slate-200 bg-white">
                                        <table className="min-w-full divide-y divide-slate-100 text-xs">
                                          <thead className="bg-slate-50">
                                            <tr>
                                              <th className="px-2.5 py-1.5 text-left font-medium text-slate-600">
                                                Arrêt
                                              </th>
                                              <th className="px-2.5 py-1.5 text-left font-medium text-slate-600 w-20">
                                                Passage
                                              </th>
                                              <th className="px-2.5 py-1.5 text-left font-medium text-slate-600">
                                                Agents
                                              </th>
                                            </tr>
                                          </thead>
                                          <tbody className="divide-y divide-slate-100">
                                            {servedArrets.map((arret) => (
                                              <tr key={arret.arret_navette_id}>
                                                <td className="px-2.5 py-1.5 font-medium text-slate-800 whitespace-nowrap">
                                                  {arret.arret_nom}
                                                </td>
                                                <td className="px-2.5 py-1.5 font-mono text-slate-600 whitespace-nowrap">
                                                  {formatHourShort(arret.heure_passage)}
                                                </td>
                                                <td className="px-2.5 py-1.5 text-slate-700">
                                                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                                                    {arret.passagers.map((p) => (
                                                      <span
                                                        key={p.transport_id}
                                                        className="inline-flex items-center gap-1"
                                                      >
                                                        <span>
                                                          {p.prenom} {p.nom}
                                                          {p.equipe_nom
                                                            ? ` (${p.equipe_nom})`
                                                            : ""}
                                                        </span>
                                                        {p.is_manual && (
                                                          <span className="rounded bg-amber-100 px-1 py-0.5 text-[10px] font-medium text-amber-800">
                                                            Manuel
                                                          </span>
                                                        )}
                                                        {p.commentaire && (
                                                          <span className="text-[10px] italic text-slate-500">
                                                            — {p.commentaire}
                                                          </span>
                                                        )}
                                                      </span>
                                                    ))}
                                                  </div>
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                      </div>
                                    ) : (
                                      <p className="text-[11px] italic text-slate-500">
                                        Passagers en correspondance uniquement.
                                      </p>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                    )}
                  </section>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Sous-onglet 2 : Règles de génération & planification automatique */}
      {subTab === "regles" && (
        <div
          role="tabpanel"
          aria-labelledby="subtab-transport-regles"
          className="space-y-5"
        >
          {/* Carte 1 : Planification automatique & bypass */}
          <div className="space-y-3">
            <h2 className="text-base font-semibold text-slate-900">
              Planification automatique de la génération
            </h2>

            {configsError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
              >
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
                <span>{configsError}</span>
              </div>
            )}

            {configsLoading ? (
              <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-8 text-sm text-slate-500 shadow-sm">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Chargement de la planification…</span>
              </div>
            ) : configs.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-8 text-center text-sm text-slate-500 shadow-sm">
                Aucun service disponible.
              </div>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {configs.map((cfg) => {
                  const draft = scheduleDrafts[cfg.service_id] ?? draftFromConfig(cfg);
                  const isSaving = savingServiceId === cfg.service_id;
                  const isSaved = savedServiceId === cfg.service_id;
                  const cardError = cardErrors[cfg.service_id];
                  const tzLabel = cfg.service_fuseau_horaire || "Pacific/Noumea";

                  return (
                    <section
                      key={cfg.service_id}
                      aria-label={`Planification ${cfg.service_nom ?? `Service #${cfg.service_id}`}`}
                      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <h3 className="text-sm font-semibold text-slate-900">
                            {cfg.service_nom}
                            {cfg.service_code ? ` (${cfg.service_code})` : ""}
                          </h3>
                          <p className="text-xs text-slate-500">Fuseau horaire : {tzLabel}</p>
                        </div>
                        <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer select-none">
                          <input
                            type="checkbox"
                            checked={draft.auto_generate_enabled}
                            onChange={(event) =>
                              updateDraft(cfg.service_id, {
                                auto_generate_enabled: event.target.checked,
                              })
                            }
                            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                          />
                          <span>Génération automatique active</span>
                        </label>
                      </div>

                      {cardError && (
                        <div
                          role="alert"
                          className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
                        >
                          <AlertCircle
                            className="h-4 w-4 mt-0.5 shrink-0 text-red-600"
                            aria-hidden="true"
                          />
                          <span>{cardError}</span>
                        </div>
                      )}

                      {isSaved && (
                        <div
                          role="status"
                          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800"
                        >
                          <CheckCircle2
                            className="h-4 w-4 shrink-0 text-emerald-600"
                            aria-hidden="true"
                          />
                          <span>Planification enregistrée.</span>
                        </div>
                      )}

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div className="space-y-1">
                          <label
                            htmlFor={`sched-freq-${cfg.service_id}`}
                            className="block text-xs font-medium text-slate-700"
                          >
                            Fréquence
                          </label>
                          <select
                            id={`sched-freq-${cfg.service_id}`}
                            value={draft.auto_generate_frequency}
                            onChange={(event) =>
                              updateDraft(cfg.service_id, {
                                auto_generate_frequency: event.target
                                  .value as AutoGenerateFrequency,
                              })
                            }
                            className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                          >
                            <option value="daily">Quotidienne</option>
                            <option value="every_12h">Toutes les 12h</option>
                            <option value="every_6h">Toutes les 6h</option>
                            <option value="weekly">Hebdomadaire</option>
                          </select>
                        </div>

                        {draft.auto_generate_frequency === "weekly" && (
                          <div className="space-y-1">
                            <label
                              htmlFor={`sched-wd-${cfg.service_id}`}
                              className="block text-xs font-medium text-slate-700"
                            >
                              Jour d&apos;exécution
                            </label>
                            <select
                              id={`sched-wd-${cfg.service_id}`}
                              value={draft.auto_generate_weekday}
                              onChange={(event) =>
                                updateDraft(cfg.service_id, {
                                  auto_generate_weekday: Number(event.target.value),
                                })
                              }
                              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                            >
                              {WEEKDAY_LABELS.map((wd) => (
                                <option key={wd.value} value={wd.value}>
                                  {wd.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        )}

                        <div className="space-y-1">
                          <label
                            htmlFor={`sched-time-${cfg.service_id}`}
                            className="block text-xs font-medium text-slate-700"
                          >
                            Heure d&apos;exécution ({tzLabel})
                          </label>
                          <input
                            id={`sched-time-${cfg.service_id}`}
                            type="time"
                            value={draft.auto_generate_time}
                            onChange={(event) =>
                              updateDraft(cfg.service_id, {
                                auto_generate_time: event.target.value,
                              })
                            }
                            className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                          />
                        </div>

                        <div className="space-y-1">
                          <label
                            htmlFor={`sched-horizon-${cfg.service_id}`}
                            className="block text-xs font-medium text-slate-700"
                          >
                            Horizon
                          </label>
                          <select
                            id={`sched-horizon-${cfg.service_id}`}
                            value={draft.horizon_mois}
                            onChange={(event) =>
                              updateDraft(cfg.service_id, {
                                horizon_mois: Number(event.target.value),
                              })
                            }
                            className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                          >
                            <option value={1}>Mois M uniquement</option>
                            <option value={2}>Mois M et M+1 (défaut)</option>
                            <option value={3}>Mois M à M+2</option>
                          </select>
                        </div>
                      </div>

                      <label className="flex items-start gap-2 text-xs text-slate-700 cursor-pointer select-none">
                        <input
                          type="checkbox"
                          checked={draft.purge_previous_months}
                          onChange={(event) =>
                            updateDraft(cfg.service_id, {
                              purge_previous_months: event.target.checked,
                            })
                          }
                          className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                        />
                        <span>
                          Purger automatiquement l&apos;historique des mois précédents (M-1 et
                          antérieurs)
                        </span>
                      </label>

                      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-700 space-y-1">
                        <div>
                          <span className="font-medium">Dernière exécution :</span>{" "}
                          {formatDateTimeLocal(cfg.last_auto_generated_at, tzLabel)}
                        </div>
                        {cfg.last_auto_generate_summary && (
                          <div className="text-slate-600">{cfg.last_auto_generate_summary}</div>
                        )}
                        <div>
                          <span className="font-medium">Prochaine exécution :</span>{" "}
                          {cfg.next_auto_generate_at
                            ? formatDateTimeLocal(cfg.next_auto_generate_at, tzLabel)
                            : "Désactivée"}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => void handleRunBypass(cfg.service_id)}
                          disabled={isRunningBypass || isSaving}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
                        >
                          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Régénérer immédiatement</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleSaveSchedule(cfg.service_id)}
                          disabled={isSaving}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                        >
                          {isSaving && (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          )}
                          <span>Enregistrer la planification</span>
                        </button>
                      </div>
                    </section>
                  );
                })}
              </div>
            )}
          </div>

          {/* Carte 2 : Règles métier de génération des navettes */}
          <div className="space-y-3">
            <h2 className="inline-flex items-center gap-2 text-base font-semibold text-slate-900">
              <Info className="h-4 w-4 text-blue-600" aria-hidden="true" />
              <span>Règles métier de génération des navettes</span>
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">1. Horizon & automatisation</h3>
                <p className="text-slate-600 leading-relaxed">
                  Génération automatique par défaut <strong>chaque jour à 00h00</strong> (fuseau
                  du service) du <strong>jour J</strong> à la fin de <strong>M+1</strong>. Les
                  navettes passées du mois M (1er → J-1) sont figées, les mois antérieurs (M-1)
                  peuvent être purgés automatiquement et les navettes manuelles sont conservées.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">2. Créneaux sur site vs hors site</h3>
                <p className="text-slate-600 leading-relaxed">
                  Comptent sur site : créneaux de catégorie <strong>travail</strong> (hors repos,{" "}
                  <code>JTT</code>, <code>FE</code>, <code>MI</code>) et astreintes sur site{" "}
                  <code>AS</code> / <code>NS</code>. Sont exclus : <code>AD</code> (domicile),
                  télétravail, congés/JF, annulés/absents et <code>Poste Vacant</code>.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">3. Plans QUART</h3>
                <p className="text-slate-600 leading-relaxed">
                  Sur un plan coché <strong>Plan en QUART</strong> : un <strong>aller</strong>{" "}
                  est créé le 1er jour de la série (veille hors site) et un{" "}
                  <strong>retour</strong> à la fin de la série (lendemain hors site). Un retour
                  de nuit (ex. J+1 à 07:00) apparaît dans la liste de J+1 mais est ancré sur la
                  case Nuit de J dans le planning.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">4. Plans hors QUART</h3>
                <p className="text-slate-600 leading-relaxed">
                  Un <strong>aller</strong> est déclenché si la veille est hors site ou sans nuit
                  préalable avec début à <code>07:45</code>. Un <strong>retour</strong> est créé
                  si le lendemain est hors site ou si la fin en journée (<code>07:01–18:59</code>)
                  sans nuit correspond à une heure sur site configurée sur un trajet{" "}
                  <code>vers_domicile</code>.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">
                  5. Mode strict, relais & arrêts vides
                </h3>
                <p className="text-slate-600 leading-relaxed">
                  Appariement strict sur les <strong>heures sur site</strong> des trajets (les
                  écarts sont listés sans création). Sur les arrêts relais, le trajet fille est
                  prioritaire vers le service et le parent vers le domicile. Seuls les arrêts
                  ayant au moins 1 passager sont affichés.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5">
                <h3 className="font-semibold text-slate-900">6. Légende visuelle (Planning)</h3>
                <ul className="space-y-1 text-slate-600">
                  <li className="flex items-center gap-2">
                    <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-emerald-600 text-white">
                      <ArrowUp className="h-2.5 w-2.5" aria-hidden="true" />
                    </span>
                    <span>Haut gauche : navette aller (vers service)</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-amber-600 text-white">
                      <ArrowDown className="h-2.5 w-2.5" aria-hidden="true" />
                    </span>
                    <span>Haut droite : navette retour (vers domicile)</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400 ring-1 ring-slate-300" />
                    <span>Bas gauche : créneau sur mesure</span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}

      <TransportGenerateModal
        isOpen={genModalOpen}
        services={services}
        equipes={teamsForModal}
        serviceId={serviceFilter ? Number(serviceFilter) : null}
        startDate={startDate}
        endDate={endDate}
        onClose={() => setGenModalOpen(false)}
        onGenerated={() => {
          void loadLists();
          void loadConfigs();
        }}
      />
    </div>
  );
}
