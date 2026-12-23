import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CalendarClock, Loader2, LogOut, ShieldCheck } from "lucide-react";
import AssignmentEditModal from "../components/planning/AssignmentEditModal";
import CalendarGrid from "../components/planning/CalendarGrid";
import { useAuth } from "../context/AuthContext";
import { ApiError, type UserRole } from "../lib/api";
import {
  getPlanningGrid,
  getPlanningMeta,
  type AssignmentOut,
  type DemiJournee,
  type PlanningCellAssignment,
  type PlanningGrid,
  type PlanningGridRow,
  type PlanningMeta,
} from "../lib/planningApi";

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  cadre: "Cadre",
  manager: "Manager",
  agent: "Exécutant",
};

function formatIsoDateFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    return iso;
  }
  const date = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

interface SelectedCellState {
  row: PlanningGridRow;
  date: string;
  demiJournee: DemiJournee;
  assignment: PlanningCellAssignment | null;
}

export default function PlanningPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [meta, setMeta] = useState<PlanningMeta | null>(null);
  const [grid, setGrid] = useState<PlanningGrid | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCell, setSelectedCell] = useState<SelectedCellState | null>(null);

  useEffect(() => {
    let active = true;

    async function loadPlanning() {
      setIsLoading(true);
      setError(null);
      try {
        const metaData = await getPlanningMeta();
        if (!active) return;
        setMeta(metaData);

        const gridData = await getPlanningGrid({ period: "1m" });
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

    void loadPlanning();

    return () => {
      active = false;
    };
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const handleCellClick = (
    row: PlanningGridRow,
    date: string,
    demiJournee: DemiJournee,
    assignment: PlanningCellAssignment | null,
  ) => {
    setSelectedCell({ row, date, demiJournee, assignment });
  };

  const handleCellSaved = (targetRow: PlanningGridRow, saved: AssignmentOut) => {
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
      statut: saved.statut,
      is_manual: saved.is_manual,
      override_reason: saved.override_reason,
      poste_id: saved.poste_id,
      equipe_id: saved.equipe_id,
    };

    setGrid((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((row) => {
          if (row.equipe_id !== targetRow.equipe_id || row.user_id !== targetRow.user_id) {
            return row;
          }
          const filtered = row.assignments.filter(
            (item) =>
              item.id !== savedCell.id &&
              !(item.date === savedCell.date && item.demi_journee === savedCell.demi_journee),
          );
          const nextAssignments = [...filtered, savedCell].sort((a, b) => {
            const byDate = a.date.localeCompare(b.date);
            if (byDate !== 0) return byDate;
            return a.demi_journee.localeCompare(b.demi_journee);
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
    date: string,
    demiJournee: DemiJournee,
  ) => {
    setGrid((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((row) => {
          if (row.equipe_id !== targetRow.equipe_id || row.user_id !== targetRow.user_id) {
            return row;
          }
          return {
            ...row,
            assignments: row.assignments.filter(
              (item) => !(item.date === date && item.demi_journee === demiJournee),
            ),
          };
        }),
      };
    });
  };

  const displayedService =
    grid?.service ?? (meta && meta.services.length === 1 ? meta.services[0] : null);

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2.5 text-slate-900 font-semibold shrink-0">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <CalendarClock className="h-5 w-5" aria-hidden="true" />
            </span>
            <h1 className="text-base sm:text-lg font-semibold tracking-tight">Planning</h1>
          </div>

          {displayedService && (
            <span className="hidden sm:inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 truncate">
              {displayedService.nom}
            </span>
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

      <main className="flex-1 w-full px-4 sm:px-6 py-6 space-y-4">
        {grid && !isLoading && !error && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-slate-600">
              Période :{" "}
              <span className="font-medium text-slate-900">
                {formatIsoDateFr(grid.period_start)} → {formatIsoDateFr(grid.period_end)}
              </span>
            </p>
            {grid.departement && (
              <span className="text-xs font-medium text-slate-500">
                Département : {grid.departement.nom}
              </span>
            )}
          </div>
        )}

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
          <CalendarGrid grid={grid} onCellClick={handleCellClick} />
        )}
      </main>

      <AssignmentEditModal
        isOpen={selectedCell !== null}
        row={selectedCell?.row ?? null}
        date={selectedCell?.date ?? null}
        demiJournee={selectedCell?.demiJournee ?? null}
        assignment={selectedCell?.assignment ?? null}
        shiftTypes={meta?.shift_types ?? []}
        onClose={() => setSelectedCell(null)}
        onSaved={handleCellSaved}
        onDeleted={handleCellDeleted}
      />
    </div>
  );
}
