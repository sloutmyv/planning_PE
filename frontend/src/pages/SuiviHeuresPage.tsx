import { Fragment, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  FileDown,
  Loader2,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import SuiviHistogram from "../components/SuiviHistogram";
import { useAuth } from "../context/AuthContext";
import { ApiError, type UserRole } from "../lib/api";
import { downloadPdfExport } from "../lib/exportApi";
import { getPlanningMeta, type PlanningMeta } from "../lib/planningApi";
import {
  getSuiviHeures,
  type GetSuiviHeuresParams,
  type SuiviHeuresResponse,
} from "../lib/suiviApi";

type SuiviTab = "agents" | "equipes" | "types";
type SuiviPeriodPreset = "day" | "week" | "month" | "quarter" | "year" | "custom";

const PERIOD_PRESETS: ReadonlyArray<{
  id: Exclude<SuiviPeriodPreset, "custom">;
  label: string;
}> = [
  { id: "day", label: "Jour" },
  { id: "week", label: "Semaine" },
  { id: "month", label: "Mois" },
  { id: "quarter", label: "Trimestre" },
  { id: "year", label: "Année" },
];

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MS_PER_DAY = 86_400_000;

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  cadre: "Cadre",
  manager: "Manager",
  agent: "Exécutant",
};

const HOUR_FORMATTER = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

function formatHeures(value: number): string {
  const rounded = Math.round(value * 100) / 100;
  const normalized = Object.is(rounded, -0) ? 0 : rounded;
  return `${HOUR_FORMATTER.format(normalized)} h`;
}

function parseIsoDateLocal(iso: string): Date | null {
  const match = ISO_DATE_RE.exec(iso);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(year, month - 1, day);
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  return date;
}

function formatDateIsoLocal(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getRangeForPreset(
  preset: Exclude<SuiviPeriodPreset, "custom">,
  anchor: Date,
): { start: string; end: string } {
  const y = anchor.getFullYear();
  const m = anchor.getMonth();
  const d = anchor.getDate();

  switch (preset) {
    case "day": {
      const day = formatDateIsoLocal(new Date(y, m, d));
      return { start: day, end: day };
    }
    case "week": {
      const offset = (anchor.getDay() + 6) % 7;
      const start = new Date(y, m, d - offset);
      const end = new Date(y, m, d - offset + 6);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "month": {
      const start = new Date(y, m, 1);
      const end = new Date(y, m + 1, 0);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "quarter": {
      const qStart = Math.floor(m / 3) * 3;
      const start = new Date(y, qStart, 1);
      const end = new Date(y, qStart + 3, 0);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
    case "year": {
      const start = new Date(y, 0, 1);
      const end = new Date(y, 11, 31);
      return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
    }
  }
}

function shiftRange(
  preset: SuiviPeriodPreset,
  startIso: string,
  endIso: string,
  direction: -1 | 1,
): { start: string; end: string } | null {
  const start = parseIsoDateLocal(startIso);
  if (!start) return null;

  const y = start.getFullYear();
  const m = start.getMonth();
  const d = start.getDate();

  switch (preset) {
    case "day": {
      const shifted = formatDateIsoLocal(new Date(y, m, d + direction));
      return { start: shifted, end: shifted };
    }
    case "week": {
      const offset = (start.getDay() + 6) % 7;
      const monday = new Date(y, m, d - offset + direction * 7);
      const sunday = new Date(
        monday.getFullYear(),
        monday.getMonth(),
        monday.getDate() + 6,
      );
      return { start: formatDateIsoLocal(monday), end: formatDateIsoLocal(sunday) };
    }
    case "month": {
      const nextStart = new Date(y, m + direction, 1);
      const nextEnd = new Date(y, m + direction + 1, 0);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "quarter": {
      const qStart = Math.floor(m / 3) * 3;
      const nextStart = new Date(y, qStart + direction * 3, 1);
      const nextEnd = new Date(y, qStart + direction * 3 + 3, 0);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "year": {
      const nextStart = new Date(y + direction, 0, 1);
      const nextEnd = new Date(y + direction, 11, 31);
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
    case "custom": {
      const end = parseIsoDateLocal(endIso);
      if (!end || startIso > endIso) return null;
      const startUtcNoon = Date.UTC(y, m, d, 12);
      const endUtcNoon = Date.UTC(end.getFullYear(), end.getMonth(), end.getDate(), 12);
      const spanDays = Math.round((endUtcNoon - startUtcNoon) / MS_PER_DAY) + 1;
      const nextStart = new Date(y, m, d + direction * spanDays);
      const nextEnd = new Date(
        end.getFullYear(),
        end.getMonth(),
        end.getDate() + direction * spanDays,
      );
      return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
    }
  }
}

function parseOptionalPositiveInt(value: string): number | undefined {
  if (!value) return undefined;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : undefined;
}

export default function SuiviHeuresPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const defaultRange = useMemo(() => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return getRangeForPreset("month", today);
  }, []);

  const [periodPreset, setPeriodPreset] = useState<SuiviPeriodPreset>("month");
  const [startDate, setStartDate] = useState(defaultRange.start);
  const [endDate, setEndDate] = useState(defaultRange.end);
  const [serviceId, setServiceId] = useState<string>("");
  const [departementId, setDepartementId] = useState<string>("");
  const [equipeId, setEquipeId] = useState<string>("");
  const [agentId, setAgentId] = useState<string>("");
  const [typeHoraireId, setTypeHoraireId] = useState<string>("");

  const [meta, setMeta] = useState<PlanningMeta | null>(null);
  const [data, setData] = useState<SuiviHeuresResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<SuiviTab>("agents");
  const [expandedUserIds, setExpandedUserIds] = useState<Set<number>>(() => new Set());
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";

  useEffect(() => {
    let active = true;

    async function loadMeta() {
      try {
        const metaData = await getPlanningMeta();
        if (!active) return;
        setMeta(metaData);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Impossible de charger les filtres du suivi des heures.");
        }
      }
    }

    void loadMeta();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    async function loadSuivi() {
      setIsLoading(true);
      setError(null);
      try {
        const params: GetSuiviHeuresParams = {};
        if (startDate) params.start_date = startDate;
        if (endDate) params.end_date = endDate;

        const parsedServiceId = parseOptionalPositiveInt(serviceId);
        const parsedDepartementId = parseOptionalPositiveInt(departementId);
        const parsedEquipeId = parseOptionalPositiveInt(equipeId);
        const parsedAgentId = parseOptionalPositiveInt(agentId);
        const parsedTypeHoraireId = parseOptionalPositiveInt(typeHoraireId);

        if (isAdmin && parsedServiceId !== undefined) params.service_id = parsedServiceId;
        if (parsedDepartementId !== undefined) params.departement_id = parsedDepartementId;
        if (parsedEquipeId !== undefined) params.equipe_id = parsedEquipeId;
        if (parsedAgentId !== undefined) params.user_id = parsedAgentId;
        if (parsedTypeHoraireId !== undefined) params.type_horaire_id = parsedTypeHoraireId;

        const response = await getSuiviHeures(params);
        if (!active) return;
        setData(response);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Impossible de charger le suivi des heures. Veuillez réessayer.");
        }
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    }

    void loadSuivi();

    return () => {
      active = false;
    };
  }, [
    startDate,
    endDate,
    serviceId,
    departementId,
    equipeId,
    agentId,
    typeHoraireId,
    isAdmin,
  ]);

  const services = meta?.services ?? [];

  const filteredDepartements = useMemo(() => {
    const list = meta?.departements ?? [];
    const parsedServiceId = parseOptionalPositiveInt(serviceId);
    if (parsedServiceId === undefined) return list;
    return list.filter((d) => d.service_id === parsedServiceId);
  }, [meta, serviceId]);

  const filteredEquipes = useMemo(() => {
    const list = meta?.equipes ?? [];
    const parsedServiceId = parseOptionalPositiveInt(serviceId);
    const parsedDepartementId = parseOptionalPositiveInt(departementId);
    return list.filter((eq) => {
      if (parsedServiceId !== undefined && eq.service_id !== parsedServiceId) return false;
      if (parsedDepartementId !== undefined && eq.departement_id !== parsedDepartementId) {
        return false;
      }
      return true;
    });
  }, [meta, serviceId, departementId]);

  const filteredAgents = useMemo(() => {
    const list = meta?.agents ?? [];
    const parsedServiceId = parseOptionalPositiveInt(serviceId);
    const parsedDepartementId = parseOptionalPositiveInt(departementId);
    const parsedEquipeId = parseOptionalPositiveInt(equipeId);
    return list
      .filter((a) => {
        if (parsedServiceId !== undefined && a.service_id !== parsedServiceId) return false;
        if (parsedDepartementId !== undefined && a.departement_id !== parsedDepartementId) {
          return false;
        }
        if (parsedEquipeId !== undefined && a.equipe_id !== parsedEquipeId) return false;
        return true;
      })
      .sort((a, b) =>
        `${a.nom} ${a.prenom}`.localeCompare(`${b.nom} ${b.prenom}`, "fr", {
          sensitivity: "base",
        }),
      );
  }, [meta, serviceId, departementId, equipeId]);

  const sortedShiftTypes = useMemo(() => {
    return [...(meta?.shift_types ?? [])].sort((a, b) =>
      a.code.localeCompare(b.code, "fr", { sensitivity: "base" }),
    );
  }, [meta]);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const handleExportPdf = async () => {
    setIsExporting(true);
    setExportError(null);
    try {
      await downloadPdfExport({
        type: "suivi",
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        service_id: isAdmin ? parseOptionalPositiveInt(serviceId) : undefined,
        departement_id: parseOptionalPositiveInt(departementId),
        equipe_id: parseOptionalPositiveInt(equipeId),
        user_id: parseOptionalPositiveInt(agentId),
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setExportError(err.message);
      } else {
        setExportError("Impossible d'exporter le PDF. Veuillez réessayer.");
      }
    } finally {
      setIsExporting(false);
    }
  };

  const applyRange = (range: { start: string; end: string }) => {
    setStartDate(range.start);
    setEndDate(range.end);
  };

  const isRangeInvalid = !startDate || !endDate || endDate < startDate;

  const handleSelectPreset = (preset: Exclude<SuiviPeriodPreset, "custom">) => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const todayIso = formatDateIsoLocal(today);
    const baseDate =
      startDate && endDate && startDate <= todayIso && todayIso <= endDate
        ? today
        : (parseIsoDateLocal(startDate) ?? today);
    setPeriodPreset(preset);
    applyRange(getRangeForPreset(preset, baseDate));
  };

  const handleShiftPeriod = (direction: -1 | 1) => {
    if (isRangeInvalid) return;
    const shifted = shiftRange(periodPreset, startDate, endDate, direction);
    if (!shifted) return;
    applyRange(shifted);
  };

  const toggleExpandAgent = (userId: number) => {
    setExpandedUserIds((prev) => {
      const next = new Set(prev);
      if (next.has(userId)) {
        next.delete(userId);
      } else {
        next.add(userId);
      }
      return next;
    });
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2.5 text-slate-900 font-semibold shrink-0">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <Clock className="h-5 w-5" aria-hidden="true" />
            </span>
            <h1 className="text-base sm:text-lg font-semibold tracking-tight">
              Suivi des heures
            </h1>
          </div>

          <Link
            to="/planning"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Retour Planning</span>
          </Link>
        </div>

        <div className="flex items-center gap-3 sm:gap-4 shrink-0">
          {user && (
            <div className="text-right hidden sm:block">
              <p className="text-sm font-medium text-slate-900 leading-tight">
                {user.prenom} {user.nom}
              </p>
              <p className="text-xs text-slate-500 leading-tight">
                {user.matricule} · {ROLE_LABELS[user.role]}
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={() => void handleExportPdf()}
            disabled={isExporting}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60 disabled:cursor-not-allowed transition-colors"
          >
            {isExporting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <FileDown className="h-4 w-4" aria-hidden="true" />
            )}
            <span>Exporter PDF</span>
          </button>

          {isAdmin && (
            <Link
              to="/admin"
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600 transition-colors"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <span>Administration</span>
            </Link>
          )}

          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>Déconnexion</span>
          </button>
        </div>
      </header>

      <main className="flex-1 w-full px-4 sm:px-6 py-4 space-y-4">
        {exportError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between gap-3"
          >
            <span>{exportError}</span>
            <button
              type="button"
              onClick={() => setExportError(null)}
              className="text-xs font-medium text-red-800 underline hover:text-red-950"
            >
              Fermer
            </button>
          </div>
        )}

        <section
          aria-label="Filtres"
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
        >
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                aria-label="Période précédente"
                disabled={isRangeInvalid}
                onClick={() => handleShiftPeriod(-1)}
                className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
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
                      onClick={() => handleSelectPreset(preset.id)}
                      className={`h-9 px-3 text-xs font-medium transition-colors focus:relative focus:z-10 focus:outline-none focus:ring-2 focus:ring-blue-500 ${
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
                onClick={() => handleShiftPeriod(1)}
                className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="suivi-start-date" className="text-xs font-medium text-slate-600">
                Du
              </label>
              <input
                id="suivi-start-date"
                type="date"
                value={startDate}
                onChange={(e) => {
                  setPeriodPreset("custom");
                  setStartDate(e.target.value);
                }}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="suivi-end-date" className="text-xs font-medium text-slate-600">
                Au
              </label>
              <input
                id="suivi-end-date"
                type="date"
                value={endDate}
                onChange={(e) => {
                  setPeriodPreset("custom");
                  setEndDate(e.target.value);
                }}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            {periodPreset === "custom" && (
              <span className="inline-flex h-9 items-center rounded-md border border-slate-200 bg-slate-100 px-2.5 text-xs font-medium text-slate-600">
                Personnalisée
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-end gap-3">
            {isAdmin && (
              <div className="flex flex-col gap-1 min-w-[160px]">
                <label htmlFor="suivi-service" className="text-xs font-medium text-slate-600">
                  Service
                </label>
                <select
                  id="suivi-service"
                  value={serviceId}
                  onChange={(e) => {
                    setServiceId(e.target.value);
                    setDepartementId("");
                    setEquipeId("");
                    setAgentId("");
                  }}
                  className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                >
                  <option value="">Tous les services</option>
                  {services.map((s) => (
                    <option key={s.id} value={String(s.id)}>
                      {s.nom}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="flex flex-col gap-1 min-w-[160px]">
              <label htmlFor="suivi-departement" className="text-xs font-medium text-slate-600">
                Département
              </label>
              <select
                id="suivi-departement"
                value={departementId}
                onChange={(e) => {
                  setDepartementId(e.target.value);
                  setEquipeId("");
                  setAgentId("");
                }}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les départements</option>
                {filteredDepartements.map((d) => (
                  <option key={d.id} value={String(d.id)}>
                    {d.nom}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1 min-w-[160px]">
              <label htmlFor="suivi-equipe" className="text-xs font-medium text-slate-600">
                Équipe
              </label>
              <select
                id="suivi-equipe"
                value={equipeId}
                onChange={(e) => {
                  setEquipeId(e.target.value);
                  setAgentId("");
                }}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Toutes les équipes</option>
                {filteredEquipes.map((eq) => (
                  <option key={eq.id} value={String(eq.id)}>
                    {eq.nom}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1 min-w-[180px]">
              <label htmlFor="suivi-agent" className="text-xs font-medium text-slate-600">
                Agent
              </label>
              <select
                id="suivi-agent"
                value={agentId}
                onChange={(e) => setAgentId(e.target.value)}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les agents</option>
                {filteredAgents.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.nom} {a.prenom} ({a.matricule})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1 min-w-[180px]">
              <label htmlFor="suivi-type-horaire" className="text-xs font-medium text-slate-600">
                Type horaire
              </label>
              <select
                id="suivi-type-horaire"
                value={typeHoraireId}
                onChange={(e) => setTypeHoraireId(e.target.value)}
                className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Tous les types</option>
                {sortedShiftTypes.map((st) => (
                  <option key={st.id} value={String(st.id)}>
                    {st.code} — {st.nom}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </section>

        {isLoading && (
          <div
            className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-600 shadow-sm"
            role="status"
            aria-label="Chargement du suivi des heures"
          >
            <Loader2 className="h-5 w-5 animate-spin text-slate-500" aria-hidden="true" />
            <span>Chargement du suivi des heures…</span>
          </div>
        )}

        {error && !isLoading && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        {!isLoading && !error && data && (
          <>
            <SuiviHistogram data={data} />

            <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <div
              role="tablist"
              aria-label="Vues du suivi des heures"
              className="flex border-b border-slate-200 bg-slate-50/70 px-4 pt-2 gap-1"
            >
              {(
                [
                  { id: "agents", label: "Par agent" },
                  { id: "equipes", label: "Par équipe" },
                  { id: "types", label: "Par type horaire" },
                ] as const
              ).map((tab) => {
                const selected = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    id={`tab-${tab.id}`}
                    aria-selected={selected}
                    aria-controls={`panel-${tab.id}`}
                    onClick={() => setActiveTab(tab.id)}
                    className={`rounded-t-lg px-4 py-2 text-sm font-medium border-b-2 transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                      selected
                        ? "border-slate-900 bg-white text-slate-900"
                        : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {activeTab === "agents" && (
              <div
                role="tabpanel"
                id="panel-agents"
                aria-labelledby="tab-agents"
                className="overflow-x-auto"
              >
                {data.agents.length === 0 ? (
                  <div className="p-10 text-center text-sm text-slate-500">
                    Aucune donnée pour les filtres sélectionnés.
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                      <tr>
                        <th className="w-10 px-3 py-3" scope="col">
                          <span className="sr-only">Détails</span>
                        </th>
                        <th className="px-4 py-3" scope="col">
                          Agent
                        </th>
                        <th className="px-4 py-3" scope="col">
                          Équipe
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Travaillées
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Repos
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Total
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Jours trav.
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {data.agents.map((agent) => {
                        const isExpanded = expandedUserIds.has(agent.user_id);
                        return (
                          <Fragment key={agent.user_id}>
                            <tr className="hover:bg-slate-50">
                              <td className="px-3 py-3">
                                <button
                                  type="button"
                                  aria-expanded={isExpanded}
                                  aria-label={`${isExpanded ? "Masquer" : "Afficher"} le détail de ${agent.prenom} ${agent.nom}`}
                                  onClick={() => toggleExpandAgent(agent.user_id)}
                                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-200/70 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                                >
                                  {isExpanded ? (
                                    <ChevronDown className="h-4 w-4" aria-hidden="true" />
                                  ) : (
                                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                                  )}
                                </button>
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap">
                                <p className="font-medium text-slate-900">
                                  {agent.nom} {agent.prenom}
                                </p>
                                <p className="text-xs text-slate-500">{agent.matricule}</p>
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap text-slate-700">
                                {agent.equipe_nom ?? "—"}
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap text-right font-medium text-slate-900">
                                {formatHeures(agent.heures_travaillees)}
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap text-right text-slate-700">
                                {formatHeures(agent.heures_repos)}
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap text-right font-semibold text-slate-900">
                                {formatHeures(agent.total_heures)}
                              </td>
                              <td className="px-4 py-3 whitespace-nowrap text-right text-slate-700">
                                {agent.jours_travailles}
                              </td>
                            </tr>
                            {isExpanded && (
                              <tr className="bg-slate-50/80">
                                <td colSpan={7} className="px-6 py-3">
                                  {agent.compteurs.length === 0 ? (
                                    <p className="text-xs text-slate-500">
                                      Aucun compteur par type horaire.
                                    </p>
                                  ) : (
                                    <div className="flex flex-wrap gap-2">
                                      {agent.compteurs.map((c) => (
                                        <div
                                          key={c.type_horaire_id}
                                          className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs shadow-sm"
                                        >
                                          <span
                                            className="h-2.5 w-2.5 rounded-full shrink-0"
                                            style={{ backgroundColor: c.type_horaire_couleur }}
                                            aria-hidden="true"
                                          />
                                          <span className="font-semibold text-slate-900">
                                            {c.type_horaire_code} — {c.type_horaire_nom}
                                          </span>
                                          {c.est_heure_repos && (
                                            <span className="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                                              Repos
                                            </span>
                                          )}
                                          <span className="text-slate-700 font-medium">
                                            {formatHeures(c.heures)}
                                          </span>
                                          <span className="text-slate-400">·</span>
                                          <span className="text-slate-500">{c.jours} j</span>
                                          <span className="text-slate-400">·</span>
                                          <span className="text-slate-500">
                                            {c.creneaux} cr.
                                          </span>
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {activeTab === "equipes" && (
              <div
                role="tabpanel"
                id="panel-equipes"
                aria-labelledby="tab-equipes"
                className="overflow-x-auto"
              >
                {data.par_equipe.length === 0 ? (
                  <div className="p-10 text-center text-sm text-slate-500">
                    Aucune donnée par équipe pour les filtres sélectionnés.
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                      <tr>
                        <th className="px-4 py-3" scope="col">
                          Équipe
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Agents
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Travaillées
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Repos
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Total
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {data.par_equipe.map((eq) => (
                        <tr key={eq.equipe_id ?? "none"} className="hover:bg-slate-50">
                          <td className="px-4 py-3 font-medium text-slate-900">
                            {eq.equipe_nom}
                          </td>
                          <td className="px-4 py-3 text-right text-slate-700">{eq.nb_agents}</td>
                          <td className="px-4 py-3 text-right font-medium text-slate-900">
                            {formatHeures(eq.heures_travaillees)}
                          </td>
                          <td className="px-4 py-3 text-right text-slate-700">
                            {formatHeures(eq.heures_repos)}
                          </td>
                          <td className="px-4 py-3 text-right font-semibold text-slate-900">
                            {formatHeures(eq.total_heures)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {activeTab === "types" && (
              <div
                role="tabpanel"
                id="panel-types"
                aria-labelledby="tab-types"
                className="overflow-x-auto"
              >
                {data.par_type_horaire.length === 0 ? (
                  <div className="p-10 text-center text-sm text-slate-500">
                    Aucune donnée par type horaire pour les filtres sélectionnés.
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                      <tr>
                        <th className="px-4 py-3" scope="col">
                          Code — Nom
                        </th>
                        <th className="px-4 py-3" scope="col">
                          Catégorie
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Heures
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Jours-agents
                        </th>
                        <th className="px-4 py-3 text-right" scope="col">
                          Créneaux
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {data.par_type_horaire.map((t) => (
                        <tr key={t.type_horaire_id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-2.5">
                              <span
                                className="h-3 w-3 rounded-full shrink-0"
                                style={{ backgroundColor: t.type_horaire_couleur }}
                                aria-hidden="true"
                              />
                              <span className="font-medium text-slate-900">
                                {t.type_horaire_code} — {t.type_horaire_nom}
                              </span>
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            {t.est_heure_repos ? (
                              <span className="inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                                Repos
                              </span>
                            ) : (
                              <span className="inline-flex rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20">
                                Travail
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right font-semibold text-slate-900">
                            {formatHeures(t.heures)}
                          </td>
                          <td className="px-4 py-3 text-right text-slate-700">{t.jours}</td>
                          <td className="px-4 py-3 text-right text-slate-700">{t.creneaux}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
