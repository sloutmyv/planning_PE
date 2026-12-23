import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Bus,
  ChevronLeft,
  ChevronRight,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import PlanningTransportView from "../components/planning/PlanningTransportView";
import { useAuth } from "../context/AuthContext";
import { ApiError, type UserRole } from "../lib/api";
import { getPlanningMeta, type PlanningMeta } from "../lib/planningApi";

type PeriodPreset = "week" | "month" | "custom";

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  cadre: "Cadre",
  manager: "Manager",
  agent: "Exécutant",
};

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MS_PER_DAY = 86_400_000;

function formatDateIsoLocal(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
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

function getRangeForPreset(
  preset: Exclude<PeriodPreset, "custom">,
  anchor: Date,
): { start: string; end: string } {
  const y = anchor.getFullYear();
  const m = anchor.getMonth();
  const d = anchor.getDate();

  if (preset === "week") {
    const offset = (anchor.getDay() + 6) % 7;
    const start = new Date(y, m, d - offset);
    const end = new Date(y, m, d - offset + 6);
    return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
  }

  const start = new Date(y, m, 1);
  const end = new Date(y, m + 1, 0);
  return { start: formatDateIsoLocal(start), end: formatDateIsoLocal(end) };
}

function shiftRange(
  preset: PeriodPreset,
  startIso: string,
  endIso: string,
  direction: -1 | 1,
): { start: string; end: string } | null {
  const start = parseIsoDateLocal(startIso);
  if (!start) return null;

  const y = start.getFullYear();
  const m = start.getMonth();
  const d = start.getDate();

  if (preset === "week") {
    const offset = (start.getDay() + 6) % 7;
    const monday = new Date(y, m, d - offset + direction * 7);
    const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);
    return { start: formatDateIsoLocal(monday), end: formatDateIsoLocal(sunday) };
  }

  if (preset === "month") {
    const nextStart = new Date(y, m + direction, 1);
    const nextEnd = new Date(y, m + direction + 1, 0);
    return { start: formatDateIsoLocal(nextStart), end: formatDateIsoLocal(nextEnd) };
  }

  const end = parseIsoDateLocal(endIso);
  if (!end || startIso > endIso) return null;
  const startUtcNoon = Date.UTC(y, m, d, 12);
  const endUtcNoon = Date.UTC(end.getFullYear(), end.getMonth(), end.getDate(), 12);
  const spanDays = Math.round((endUtcNoon - startUtcNoon) / MS_PER_DAY) + 1;
  return {
    start: formatDateIsoLocal(new Date(y, m, d + direction * spanDays)),
    end: formatDateIsoLocal(
      new Date(end.getFullYear(), end.getMonth(), end.getDate() + direction * spanDays),
    ),
  };
}

export default function TransportPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const initialRange = useMemo(() => getRangeForPreset("month", new Date()), []);
  const [preset, setPreset] = useState<PeriodPreset>("month");
  const [startDate, setStartDate] = useState(initialRange.start);
  const [endDate, setEndDate] = useState(initialRange.end);
  const [meta, setMeta] = useState<PlanningMeta | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [serviceId, setServiceId] = useState<number | null>(null);
  const [equipeId, setEquipeId] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    async function loadMeta() {
      try {
        const data = await getPlanningMeta();
        if (!active) return;
        setMeta(data);
        if (user?.role !== "admin" && data.default_service_id !== null) {
          setServiceId(data.default_service_id);
        }
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError) {
          setMetaError(err.message);
        } else {
          setMetaError("Impossible de charger les métadonnées.");
        }
      }
    }
    void loadMeta();
    return () => {
      active = false;
    };
  }, [user?.role]);

  const services = meta?.services ?? [];
  const filteredEquipes = useMemo(() => {
    const list = meta?.equipes ?? [];
    if (serviceId === null) return list;
    return list.filter((eq) => eq.service_id === serviceId);
  }, [meta?.equipes, serviceId]);

  const handlePresetClick = (nextPreset: Exclude<PeriodPreset, "custom">) => {
    const anchor = parseIsoDateLocal(startDate) ?? new Date();
    const range = getRangeForPreset(nextPreset, anchor);
    setPreset(nextPreset);
    setStartDate(range.start);
    setEndDate(range.end);
  };

  const handleShift = (direction: -1 | 1) => {
    const shifted = shiftRange(preset, startDate, endDate, direction);
    if (!shifted) return;
    setStartDate(shifted.start);
    setEndDate(shifted.end);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const canEdit = Boolean(user && user.role !== "agent");

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <Link
            to="/planning"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors shrink-0"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Retour Planning</span>
          </Link>

          <div className="flex items-center gap-2.5 text-slate-900 font-semibold min-w-0">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white shrink-0">
              <Bus className="h-5 w-5" aria-hidden="true" />
            </span>
            <h1 className="text-base sm:text-lg font-semibold tracking-tight truncate">
              Transport
            </h1>
          </div>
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

          {user?.role === "admin" && (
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
            onClick={() => void handleLogout()}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>Déconnexion</span>
          </button>
        </div>
      </header>

      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-4 space-y-3">
        {metaError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {metaError}
          </div>
        )}

        <section
          aria-label="Période et périmètre transport"
          className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <div
                role="group"
                aria-label="Préréglage de période"
                className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5"
              >
                <button
                  type="button"
                  aria-pressed={preset === "week"}
                  onClick={() => handlePresetClick("week")}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    preset === "week"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Semaine
                </button>
                <button
                  type="button"
                  aria-pressed={preset === "month"}
                  onClick={() => handlePresetClick("month")}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    preset === "month"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Mois
                </button>
              </div>

              <div className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label="Période précédente"
                  onClick={() => handleShift(-1)}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  aria-label="Période suivante"
                  onClick={() => handleShift(1)}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <div className="flex items-center gap-1.5">
                <input
                  type="date"
                  aria-label="Date de début"
                  value={startDate}
                  onChange={(event) => {
                    setPreset("custom");
                    setStartDate(event.target.value);
                  }}
                  className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
                <span className="text-xs text-slate-400">→</span>
                <input
                  type="date"
                  aria-label="Date de fin"
                  value={endDate}
                  onChange={(event) => {
                    setPreset("custom");
                    setEndDate(event.target.value);
                  }}
                  className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {user?.role === "admin" && (
                <select
                  aria-label="Service"
                  value={serviceId !== null ? String(serviceId) : ""}
                  onChange={(event) => {
                    const val = event.target.value ? Number(event.target.value) : null;
                    setServiceId(val !== null && Number.isInteger(val) && val > 0 ? val : null);
                    setEquipeId(null);
                  }}
                  className="h-8 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                >
                  <option value="">Tous les services</option>
                  {services.map((service) => (
                    <option key={service.id} value={String(service.id)}>
                      {service.nom}
                    </option>
                  ))}
                </select>
              )}

              <select
                aria-label="Équipe"
                value={equipeId !== null ? String(equipeId) : ""}
                onChange={(event) => {
                  const val = event.target.value ? Number(event.target.value) : null;
                  setEquipeId(val !== null && Number.isInteger(val) && val > 0 ? val : null);
                }}
                className="h-8 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              >
                <option value="">Toutes équipes</option>
                {filteredEquipes.map((equipe) => (
                  <option key={equipe.id} value={String(equipe.id)}>
                    {equipe.nom}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </section>

        <PlanningTransportView
          meta={meta}
          serviceId={serviceId}
          equipeId={equipeId}
          startDate={startDate}
          endDate={endDate}
          canEdit={canEdit}
        />
      </main>
    </div>
  );
}
