import { useEffect, useState, type ComponentType } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  CheckCircle2,
  ClipboardList,
  Clock,
  Layers,
  UserCheck,
  Users,
} from "lucide-react";
import { apiFetch, ApiError, type AdminDashboardData } from "../../lib/api";

interface SummaryCardConfig {
  key: keyof AdminDashboardData["counts"];
  label: string;
  icon: ComponentType<{ className?: string }>;
  iconColor: string;
  bgColor: string;
}

const SUMMARY_CARDS: SummaryCardConfig[] = [
  {
    key: "services",
    label: "Services",
    icon: Building2,
    iconColor: "text-blue-700",
    bgColor: "bg-blue-50",
  },
  {
    key: "departements",
    label: "Départements",
    icon: Layers,
    iconColor: "text-indigo-700",
    bgColor: "bg-indigo-50",
  },
  {
    key: "teams",
    label: "Équipes",
    icon: Users,
    iconColor: "text-emerald-700",
    bgColor: "bg-emerald-50",
  },
  {
    key: "postes",
    label: "Postes",
    icon: ClipboardList,
    iconColor: "text-amber-700",
    bgColor: "bg-amber-50",
  },
  {
    key: "users",
    label: "Agents",
    icon: UserCheck,
    iconColor: "text-slate-700",
    bgColor: "bg-slate-100",
  },
  {
    key: "shift_types",
    label: "Types d'horaire",
    icon: Clock,
    iconColor: "text-cyan-700",
    bgColor: "bg-cyan-50",
  },
];

export default function AdminDashboardPage() {
  const [data, setData] = useState<AdminDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function loadDashboard() {
      setLoading(true);
      setError(null);
      try {
        const result = await apiFetch<AdminDashboardData>("/admin/dashboard");
        if (!active) {
          return;
        }
        setData(result);
      } catch (err) {
        if (!active) {
          return;
        }
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Impossible de charger les données du tableau de bord.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadDashboard();

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Tableau de bord administration
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {data?.admin
            ? `Bienvenue, ${data.admin.prenom} ${data.admin.nom} (${data.admin.matricule}).`
            : "Vue synthétique des référentiels Planning PE."}
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4" aria-label="Chargement des compteurs">
          {SUMMARY_CARDS.map((card) => (
            <div
              key={card.key}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm animate-pulse"
            >
              <div className="flex items-center justify-between">
                <div className="h-4 w-24 rounded bg-slate-200" />
                <div className="h-9 w-9 rounded-lg bg-slate-200" />
              </div>
              <div className="mt-4 h-8 w-16 rounded bg-slate-200" />
            </div>
          ))}
        </div>
      ) : (
        data && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {SUMMARY_CARDS.map((card) => {
              const Icon = card.icon;
              const value = data.counts[card.key];
              return (
                <section
                  key={card.key}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex items-center justify-between gap-3">
                    <h2 className="text-sm font-medium text-slate-600">{card.label}</h2>
                    <span
                      className={`inline-flex h-9 w-9 items-center justify-center rounded-lg ${card.bgColor} ${card.iconColor}`}
                    >
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                  </div>
                  <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
                    {value}
                  </p>
                </section>
              );
            })}
          </div>
        )
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="h-5 w-5 mt-0.5 shrink-0 text-emerald-600" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Configuration guidée des référentiels
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Suivez l&apos;ordre recommandé pour initialiser la structure organisationnelle
                et les plans de roulement sans blocage.
              </p>
            </div>
          </div>
          <Link
            to="/admin/parcours"
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600"
          >
            <span>Ouvrir le parcours de démarrage</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>
    </div>
  );
}
