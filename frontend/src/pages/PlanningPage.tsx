import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  BarChart3,
  CalendarClock,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileDown,
  Loader2,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import AddSlotModal from "../components/planning/AddSlotModal";
import AssignmentEditModal, {
  type AssignmentSavedContext,
} from "../components/planning/AssignmentEditModal";
import CalendarGrid from "../components/planning/CalendarGrid";
import PlanningBaseVieView from "../components/planning/PlanningBaseVieView";
import PlanningToolbar from "../components/planning/PlanningToolbar";
import {
  TransportDailyListsModal,
  TransportEditModal,
  TransportGenerateModal,
} from "../components/planning/TransportPlanningModals";
import { useAuth } from "../context/AuthContext";
import { ApiError, type UserRole } from "../lib/api";
import { downloadPdfExport, type PdfExportType } from "../lib/exportApi";
import {
  countRangeDays,
  formatDateIsoLocal,
  getRangeForPreset,
  getTodayLocal,
  parseIsoDateLocal,
  shiftRange,
  type PeriodPreset,
} from "../lib/periodRange";
import {
  getPlanningGrid,
  getPlanningMeta,
  type AssignmentOut,
  type DemiJournee,
  type GetPlanningGridParams,
  type PlanningCellAssignment,
  type PlanningGrid,
  type PlanningGridRow,
  type PlanningMeta,
  type PlanningPeriod,
  type PlanningTransportIndicator,
  type PlanningViewMode,
} from "../lib/planningApi";

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  cadre: "Cadre",
  manager: "Manager",
  agent: "Exécutant",
};

const MAX_PLANNING_SPAN_DAYS = 366;

const API_PERIOD_TO_PRESET: Record<PlanningPeriod, PeriodPreset> = {
  "1j": "day",
  "1w": "week",
  "1m": "month",
  "3m": "quarter",
  "1y": "year",
  custom: "custom",
};

const PRESET_TO_API_PERIOD: Record<PeriodPreset, PlanningPeriod> = {
  day: "1j",
  week: "1w",
  month: "1m",
  quarter: "3m",
  year: "1y",
  custom: "custom",
};

function parseApiPeriodParam(value: string | null): PlanningPeriod | null {
  if (value && Object.prototype.hasOwnProperty.call(API_PERIOD_TO_PRESET, value)) {
    return value as PlanningPeriod;
  }
  return null;
}

function parsePositiveIntParam(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function resolveInitialPeriodState(searchParams: URLSearchParams): {
  preset: PeriodPreset;
  startDate: string;
  endDate: string;
} {
  const apiPeriod = parseApiPeriodParam(searchParams.get("period"));
  const urlStart = searchParams.get("start_date");
  const urlEnd = searchParams.get("end_date");
  if (
    urlStart &&
    urlEnd &&
    parseIsoDateLocal(urlStart) !== null &&
    parseIsoDateLocal(urlEnd) !== null &&
    urlEnd >= urlStart
  ) {
    return {
      preset: apiPeriod ? API_PERIOD_TO_PRESET[apiPeriod] : "custom",
      startDate: urlStart,
      endDate: urlEnd,
    };
  }

  const rawPreset =
    apiPeriod && apiPeriod !== "custom" ? API_PERIOD_TO_PRESET[apiPeriod] : "month";
  const mappedPreset: Exclude<PeriodPreset, "custom"> =
    rawPreset === "custom" ? "month" : rawPreset;
  const dateParam = searchParams.get("date");
  const anchor = (dateParam ? parseIsoDateLocal(dateParam) : null) ?? getTodayLocal();
  const range = getRangeForPreset(mappedPreset, anchor);
  return {
    preset: mappedPreset,
    startDate: range.start,
    endDate: range.end,
  };
}

function matchesGridRow(row: PlanningGridRow, target: PlanningGridRow): boolean {
  return (
    row.equipe_id === target.equipe_id &&
    row.user_id === target.user_id &&
    (!row.is_vacant_placeholder ||
      (row.equipe_poste_id ?? row.poste_id) ===
        (target.equipe_poste_id ?? target.poste_id))
  );
}

interface SelectedCellState {
  row: PlanningGridRow;
  date: string;
  demiJournee: DemiJournee;
  assignment: PlanningCellAssignment | null;
  existingCellAssignments: PlanningCellAssignment[];
  groupAssignments?: PlanningCellAssignment[];
}

export default function PlanningPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [initialPeriod] = useState(() => resolveInitialPeriodState(searchParams));
  const [periodPreset, setPeriodPreset] = useState<PeriodPreset>(initialPeriod.preset);
  const [startDate, setStartDate] = useState<string>(initialPeriod.startDate);
  const [endDate, setEndDate] = useState<string>(initialPeriod.endDate);

  const serviceFilter = parsePositiveIntParam(searchParams.get("service_id"));
  const departementFilter = parsePositiveIntParam(searchParams.get("departement_id"));
  const equipeFilter = parsePositiveIntParam(searchParams.get("equipe_id"));
  const posteFilter = parsePositiveIntParam(searchParams.get("poste_id"));
  const typeHoraireFilter = parsePositiveIntParam(searchParams.get("type_horaire_id"));

  const rangeDays = countRangeDays(startDate, endDate);
  const isRangeTooLong = rangeDays !== null && rangeDays > MAX_PLANNING_SPAN_DAYS;
  const isRangeInvalid = rangeDays === null || isRangeTooLong;

  const [viewMode, setViewMode] = useState<PlanningViewMode>("planning");
  const [showTransports, setShowTransports] = useState(false);
  const [isGenTransportOpen, setIsGenTransportOpen] = useState(false);
  const [isTransportListsOpen, setIsTransportListsOpen] = useState(false);
  const [editingTransport, setEditingTransport] = useState<{
    row: PlanningGridRow;
    transport: PlanningTransportIndicator;
  } | null>(null);
  const [meta, setMeta] = useState<PlanningMeta | null>(null);
  const [grid, setGrid] = useState<PlanningGrid | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCell, setSelectedCell] = useState<SelectedCellState | null>(null);
  const [isAddSlotOpen, setIsAddSlotOpen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [isExportMenuOpen, setIsExportMenuOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const exportMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isExportMenuOpen) return;

    const handleMouseDown = (event: MouseEvent) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(event.target as Node)) {
        setIsExportMenuOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsExportMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isExportMenuOpen]);

  const handleExportPdf = async (type: PdfExportType) => {
    setIsExportMenuOpen(false);
    setIsExporting(true);
    setExportError(null);
    try {
      await downloadPdfExport({
        type,
        start_date: !isRangeInvalid ? startDate : grid?.period_start,
        end_date: !isRangeInvalid ? endDate : grid?.period_end,
        service_id: serviceFilter,
        departement_id: departementFilter,
        equipe_id: equipeFilter,
        poste_id: posteFilter,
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
          setError("Impossible de charger les métadonnées du planning.");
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

    async function loadGrid() {
      if (!startDate || !endDate) {
        setIsLoading(false);
        return;
      }
      if (parseIsoDateLocal(startDate) === null || parseIsoDateLocal(endDate) === null) {
        setError("Veuillez saisir des dates de période valides.");
        setIsLoading(false);
        return;
      }
      if (endDate < startDate) {
        setError("La date de fin doit être postérieure ou égale à la date de début.");
        setIsLoading(false);
        return;
      }
      if (isRangeTooLong) {
        setError(`La période affichée ne peut pas dépasser ${MAX_PLANNING_SPAN_DAYS} jours.`);
        setIsLoading(false);
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const params: GetPlanningGridParams = {
          period: PRESET_TO_API_PERIOD[periodPreset],
          start_date: startDate,
          end_date: endDate,
          include_deviations: false,
        };
        if (serviceFilter !== null) params.service_id = serviceFilter;
        if (departementFilter !== null) params.departement_id = departementFilter;
        if (equipeFilter !== null) params.equipe_id = equipeFilter;
        if (posteFilter !== null) params.poste_id = posteFilter;
        if (typeHoraireFilter !== null) params.type_horaire_id = typeHoraireFilter;

        const gridData = await getPlanningGrid(params);
        if (!active) return;
        setGrid(gridData);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Impossible de charger le planning. Veuillez réessayer.");
        }
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    }

    void loadGrid();

    return () => {
      active = false;
    };
  }, [
    periodPreset,
    startDate,
    endDate,
    isRangeTooLong,
    serviceFilter,
    departementFilter,
    equipeFilter,
    posteFilter,
    typeHoraireFilter,
    refreshTick,
  ]);

  const updateParams = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(updates)) {
      if (value === null || value === "") {
        next.delete(key);
      } else {
        next.set(key, value);
      }
    }
    setSearchParams(next, { replace: false });
  };

  const applyPeriodState = (
    nextPreset: PeriodPreset,
    nextStart: string,
    nextEnd: string,
  ) => {
    setPeriodPreset(nextPreset);
    setStartDate(nextStart);
    setEndDate(nextEnd);
    updateParams({
      period: PRESET_TO_API_PERIOD[nextPreset],
      start_date: nextStart,
      end_date: nextEnd,
      date: null,
    });
  };

  const handleSelectPreset = (preset: Exclude<PeriodPreset, "custom">) => {
    const today = getTodayLocal();
    const todayIso = formatDateIsoLocal(today);
    const baseDate =
      startDate && endDate && startDate <= todayIso && todayIso <= endDate
        ? today
        : (parseIsoDateLocal(startDate) ?? today);
    const range = getRangeForPreset(preset, baseDate);
    applyPeriodState(preset, range.start, range.end);
  };

  const handleNavigatePeriod = (direction: -1 | 1) => {
    if (isRangeInvalid) return;
    const shifted = shiftRange(periodPreset, startDate, endDate, direction);
    if (!shifted) return;
    applyPeriodState(periodPreset, shifted.start, shifted.end);
  };

  const handleStartDateChange = (value: string) => {
    setPeriodPreset("custom");
    setStartDate(value);
    const days = countRangeDays(value, endDate);
    if (days !== null && days <= MAX_PLANNING_SPAN_DAYS) {
      updateParams({
        period: "custom",
        start_date: value,
        end_date: endDate,
        date: null,
      });
    }
  };

  const handleEndDateChange = (value: string) => {
    setPeriodPreset("custom");
    setEndDate(value);
    const days = countRangeDays(startDate, value);
    if (days !== null && days <= MAX_PLANNING_SPAN_DAYS) {
      updateParams({
        period: "custom",
        start_date: startDate,
        end_date: value,
        date: null,
      });
    }
  };

  const handleServiceChange = (nextServiceId: number | null) => {
    updateParams({
      service_id: nextServiceId !== null ? String(nextServiceId) : null,
      departement_id: null,
      equipe_id: null,
    });
  };

  const handleDepartementChange = (nextDepartementId: number | null) => {
    updateParams({
      departement_id: nextDepartementId !== null ? String(nextDepartementId) : null,
      equipe_id: null,
    });
  };

  const handleEquipeChange = (nextEquipeId: number | null) => {
    updateParams({
      equipe_id: nextEquipeId !== null ? String(nextEquipeId) : null,
    });
  };

  const handlePosteChange = (nextPosteId: number | null) => {
    updateParams({
      poste_id: nextPosteId !== null ? String(nextPosteId) : null,
    });
  };

  const handleTypeHoraireChange = (nextTypeHoraireId: number | null) => {
    updateParams({
      type_horaire_id: nextTypeHoraireId !== null ? String(nextTypeHoraireId) : null,
    });
  };

  const handleResetFilters = () => {
    updateParams({
      service_id: null,
      departement_id: null,
      equipe_id: null,
      poste_id: null,
      type_horaire_id: null,
    });
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const handleCellClick = useCallback(
    (
      row: PlanningGridRow,
      date: string,
      demiJournee: DemiJournee,
      assignment: PlanningCellAssignment | null,
      existingCellAssignments: PlanningCellAssignment[],
      groupAssignments?: PlanningCellAssignment[],
    ) => {
      setSelectedCell({
        row,
        date,
        demiJournee,
        assignment,
        existingCellAssignments,
        groupAssignments,
      });
    },
    [],
  );

  const handleCellSaved = (
    targetRow: PlanningGridRow,
    saved: AssignmentOut,
    context?: AssignmentSavedContext,
  ) => {
    const savedCell: PlanningCellAssignment = {
      id: saved.id,
      date: saved.date,
      demi_journee: saved.demi_journee,
      type_horaire_id: saved.type_horaire_id,
      type_horaire_code: saved.type_horaire_code,
      type_horaire_nom: saved.type_horaire_nom,
      type_horaire_couleur: saved.type_horaire_couleur,
      heure_debut: saved.heure_debut,
      heure_fin: saved.heure_fin,
      duree_travail_minutes: saved.duree_travail_minutes,
      duree_pause_minutes: saved.duree_pause_minutes,
      plan_journalier_id: saved.plan_journalier_id,
      categorie: saved.categorie,
      est_heure_repos: saved.est_heure_repos,
      custom_group_id: saved.custom_group_id,
      statut: saved.statut,
      is_manual: saved.is_manual,
      description: saved.description ?? null,
      override_reason: saved.override_reason,
      poste_id: saved.poste_id,
      equipe_id: saved.equipe_id,
    };

    const items = saved.affected_assignments ?? saved.cell_assignments ?? [savedCell];
    const touchedCells = new Set<string>(
      items.map((item) => `${item.date}|${item.demi_journee}`),
    );
    if (selectedCell) {
      touchedCells.add(`${selectedCell.date}|${selectedCell.demiJournee}`);
      for (const groupItem of selectedCell.groupAssignments ?? []) {
        touchedCells.add(`${groupItem.date}|${groupItem.demi_journee}`);
      }
    }
    for (const origCell of context?.originalCells ?? []) {
      touchedCells.add(`${origCell.date}|${origCell.demi_journee}`);
    }

    setGrid((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((row) => {
          if (!matchesGridRow(row, targetRow)) {
            return row;
          }

          let nextAssignments = row.assignments.filter((item) => {
            if (
              context?.originalAssignmentId !== undefined &&
              item.id === context.originalAssignmentId
            ) {
              return false;
            }
            if (
              context?.originalGroupId &&
              item.custom_group_id === context.originalGroupId
            ) {
              return false;
            }
            if (touchedCells.has(`${item.date}|${item.demi_journee}`)) {
              return false;
            }
            return true;
          });

          const inPeriod = items.filter(
            (item) => prev.period_start <= item.date && item.date <= prev.period_end,
          );
          const mergedById = new Map<number, PlanningCellAssignment>();
          for (const existing of nextAssignments) {
            mergedById.set(existing.id, existing);
          }
          for (const updated of inPeriod) {
            mergedById.set(updated.id, updated);
          }
          nextAssignments = Array.from(mergedById.values());

          nextAssignments.sort((a, b) => {
            const byDate = a.date.localeCompare(b.date);
            if (byDate !== 0) return byDate;
            const bySlot = a.demi_journee.localeCompare(b.demi_journee);
            if (bySlot !== 0) return bySlot;
            const byStart = (a.heure_debut ?? "").localeCompare(b.heure_debut ?? "");
            if (byStart !== 0) return byStart;
            return a.id - b.id;
          });

          return {
            ...row,
            assignments: nextAssignments,
          };
        }),
      };
    });
  };

  const handleCellDeleted = (
    targetRow: PlanningGridRow,
    _date: string,
    _demiJournee: DemiJournee,
    deletedId: number,
    deletedGroupId?: string | null,
  ) => {
    setGrid((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((row) => {
          if (!matchesGridRow(row, targetRow)) {
            return row;
          }
          return {
            ...row,
            assignments: row.assignments.filter((item) => {
              if (deletedGroupId && item.custom_group_id === deletedGroupId) {
                return false;
              }
              return item.id !== deletedId;
            }),
          };
        }),
      };
    });
  };

  const services = meta?.services ?? [];

  const cycleService = (direction: -1 | 1) => {
    const options: (number | null)[] = [null, ...services.map((s) => s.id)];
    const currentIndex = options.indexOf(serviceFilter);
    const safeIndex = currentIndex === -1 ? 0 : currentIndex;
    const nextIndex = (safeIndex + direction + options.length) % options.length;
    handleServiceChange(options[nextIndex]);
  };

  const displayedService =
    grid?.service ?? (meta && meta.services.length === 1 ? meta.services[0] : null);

  const canAddSlot = user ? user.role !== "agent" : false;
  const isPlanningView = viewMode === "planning";

  const todayIso = formatDateIsoLocal(getTodayLocal());
  const viewStartDate = !isRangeInvalid
    ? startDate
    : (grid?.period_start ?? todayIso);
  const viewEndDate = !isRangeInvalid
    ? endDate
    : (grid?.period_end ?? todayIso);
  const addSlotDefaultDate =
    !isRangeInvalid && startDate <= todayIso && todayIso <= endDate
      ? todayIso
      : !isRangeInvalid
        ? startDate
        : (grid?.reference_date ?? null);

  return (
    <div
      className={
        isPlanningView
          ? "h-screen overflow-hidden bg-slate-50 flex flex-col"
          : "min-h-screen bg-slate-50 flex flex-col"
      }
    >
      <header className="shrink-0 relative z-40 h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2.5 text-slate-900 font-semibold shrink-0">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <CalendarClock className="h-5 w-5" aria-hidden="true" />
            </span>
            <h1 className="text-base sm:text-lg font-semibold tracking-tight">Planning</h1>
          </div>

          {user?.role === "admin" && (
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
                value={serviceFilter !== null ? String(serviceFilter) : ""}
                onChange={(event) => {
                  const val = event.target.value;
                  const parsed = val ? Number(val) : null;
                  handleServiceChange(
                    parsed !== null && Number.isInteger(parsed) && parsed > 0 ? parsed : null,
                  );
                }}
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
          )}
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

          {user && user.role !== "agent" && (
            <Link
              to="/suivi"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors"
            >
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
              <span>Suivi heures</span>
            </Link>
          )}

          <div ref={exportMenuRef} className="relative">
            <button
              type="button"
              onClick={() => setIsExportMenuOpen((prev) => !prev)}
              disabled={isExporting}
              aria-haspopup="menu"
              aria-expanded={isExportMenuOpen}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-60 disabled:cursor-not-allowed transition-colors"
            >
              {isExporting ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <FileDown className="h-4 w-4" aria-hidden="true" />
              )}
              <span>Export PDF</span>
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            </button>

            {isExportMenuOpen && (
              <div
                role="menu"
                aria-label="Options d'export PDF"
                className="absolute right-0 mt-1.5 w-52 rounded-lg border border-slate-200 bg-white py-1 shadow-lg z-50"
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => void handleExportPdf("planning")}
                  className="w-full px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:bg-slate-50 focus:outline-none"
                >
                  Planning (PDF)
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => void handleExportPdf("transport")}
                  className="w-full px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:bg-slate-50 focus:outline-none"
                >
                  Listing transport (PDF)
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => void handleExportPdf("base-vie")}
                  className="w-full px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:bg-slate-50 focus:outline-none"
                >
                  Listing base vie (PDF)
                </button>
              </div>
            )}
          </div>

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
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span>Déconnexion</span>
          </button>
        </div>
      </header>

      <main
        className={
          isPlanningView
            ? "flex-1 min-h-0 w-full px-4 sm:px-6 py-4 flex flex-col gap-3 overflow-hidden"
            : "flex-1 w-full px-4 sm:px-6 py-4 space-y-3"
        }
      >
        {exportError && (
          <div
            role="alert"
            className="shrink-0 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between gap-3"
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

        <PlanningToolbar
          periodPreset={periodPreset}
          startDate={startDate}
          endDate={endDate}
          isRangeInvalid={isRangeInvalid}
          viewMode={viewMode}
          isAdmin={user?.role === "admin"}
          canAddSlot={canAddSlot}
          showTransports={showTransports}
          onToggleShowTransports={setShowTransports}
          onOpenGenerateTransport={() => setIsGenTransportOpen(true)}
          onOpenTransportLists={() => setIsTransportListsOpen(true)}
          meta={meta}
          fallbackServiceName={displayedService?.nom ?? null}
          serviceId={serviceFilter}
          departementId={departementFilter}
          equipeId={equipeFilter}
          posteId={posteFilter}
          typeHoraireId={typeHoraireFilter}
          onSelectPreset={handleSelectPreset}
          onStartDateChange={handleStartDateChange}
          onEndDateChange={handleEndDateChange}
          onViewModeChange={setViewMode}
          onPrev={() => handleNavigatePeriod(-1)}
          onNext={() => handleNavigatePeriod(1)}
          onAddSlot={() => setIsAddSlotOpen(true)}
          onDepartementChange={handleDepartementChange}
          onEquipeChange={handleEquipeChange}
          onPosteChange={handlePosteChange}
          onTypeHoraireChange={handleTypeHoraireChange}
          onResetFilters={handleResetFilters}
        />

        {viewMode === "base_vie" ? (
          <PlanningBaseVieView
            meta={meta}
            serviceId={serviceFilter ?? grid?.service?.id ?? null}
            departementId={departementFilter}
            equipeId={equipeFilter}
            startDate={viewStartDate}
            endDate={viewEndDate}
            canEdit={canAddSlot}
            onExportPdf={() => void handleExportPdf("base-vie")}
          />
        ) : (
          <>
            {isLoading && (
              <div
                className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-600 shadow-sm"
                role="status"
                aria-label="Chargement du planning"
              >
                <Loader2 className="h-5 w-5 animate-spin text-slate-500" aria-hidden="true" />
                <span>Chargement du planning…</span>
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

            {!isLoading && !error && grid && (
              <div className="flex-1 min-h-0 flex flex-col">
                <CalendarGrid
                  grid={grid}
                  onCellClick={handleCellClick}
                  highlightTypeHoraireId={typeHoraireFilter}
                  showTransports={showTransports}
                  onTransportClick={(row, transport) =>
                    setEditingTransport({ row, transport })
                  }
                />
              </div>
            )}
          </>
        )}
      </main>

      <AssignmentEditModal
        isOpen={selectedCell !== null}
        row={selectedCell?.row ?? null}
        date={selectedCell?.date ?? null}
        demiJournee={selectedCell?.demiJournee ?? null}
        assignment={selectedCell?.assignment ?? null}
        existingCellAssignments={selectedCell?.existingCellAssignments ?? []}
        groupAssignments={selectedCell?.groupAssignments ?? []}
        shiftTypes={meta?.shift_types ?? []}
        plansJournalier={meta?.plans_journalier ?? []}
        serviceId={serviceFilter ?? grid?.service?.id ?? null}
        onClose={() => setSelectedCell(null)}
        onSaved={handleCellSaved}
        onDeleted={handleCellDeleted}
      />

      <AddSlotModal
        isOpen={isAddSlotOpen}
        agents={meta?.agents ?? []}
        shiftTypes={meta?.shift_types ?? []}
        plansJournalier={meta?.plans_journalier ?? []}
        serviceId={serviceFilter}
        defaultDate={addSlotDefaultDate}
        onClose={() => setIsAddSlotOpen(false)}
        onAdded={() => setRefreshTick((tick) => tick + 1)}
      />

      <TransportGenerateModal
        isOpen={isGenTransportOpen}
        meta={meta}
        serviceId={serviceFilter ?? grid?.service?.id ?? null}
        equipeId={equipeFilter}
        startDate={viewStartDate}
        endDate={viewEndDate}
        onClose={() => setIsGenTransportOpen(false)}
        onGenerated={() => {
          setShowTransports(true);
          setRefreshTick((tick) => tick + 1);
        }}
      />

      <TransportEditModal
        isOpen={editingTransport !== null}
        row={editingTransport?.row ?? null}
        transport={editingTransport?.transport ?? null}
        onClose={() => setEditingTransport(null)}
        onSaved={() => setRefreshTick((tick) => tick + 1)}
      />

      <TransportDailyListsModal
        isOpen={isTransportListsOpen}
        serviceId={serviceFilter ?? grid?.service?.id ?? null}
        departementId={departementFilter}
        equipeId={equipeFilter}
        posteId={posteFilter}
        startDate={viewStartDate}
        endDate={viewEndDate}
        onClose={() => setIsTransportListsOpen(false)}
      />
    </div>
  );
}
