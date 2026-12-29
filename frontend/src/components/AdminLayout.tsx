import { useState, type ComponentType } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  BedDouble,
  Building2,
  Bus,
  CalendarDays,
  CalendarRange,
  ClipboardList,
  Clock,
  Compass,
  Database,
  FileText,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Repeat,
  Rocket,
  Settings,
  ShieldCheck,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { APP_VERSION } from "../lib/version";

interface NavItem {
  label: string;
  to?: string;
  icon: ComponentType<{ className?: string }>;
  disabled?: boolean;
}

const ADMIN_NAV_ITEMS: NavItem[] = [
  { label: "Tableau de bord", to: "/admin", icon: LayoutDashboard },
  { label: "Parcours démarrage", to: "/admin/parcours", icon: Compass },
  { label: "Services", to: "/admin/services", icon: Building2 },
  { label: "Départements", to: "/admin/departements", icon: Layers },
  { label: "Équipes", to: "/admin/equipes", icon: Users },
  { label: "Postes", to: "/admin/postes", icon: ClipboardList },
  { label: "Agents", to: "/admin/agents", icon: UserCheck },
  { label: "Types horaire", to: "/admin/types-horaire", icon: Clock },
  { label: "Roulements journaliers", to: "/admin/plans-journalier", icon: CalendarDays },
  { label: "Plans roulement", to: "/admin/plans-roulement", icon: Repeat },
  { label: "Affectations", to: "/admin/affectations", icon: CalendarRange },
  { label: "Jours fériés", to: "/admin/jours-feries", icon: CalendarDays },
  { label: "Transport", to: "/admin/transport", icon: Bus },
  { label: "Base Vie", to: "/admin/base-vie", icon: BedDouble },
  { label: "Exports & Sauvegarde", to: "/admin/sauvegarde", icon: Database },
  { label: "Paramètres", icon: Settings, disabled: true },
  { label: "Journal", icon: FileText, disabled: true },
];

export default function AdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-100 flex">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Dark Admin Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 text-slate-100 flex flex-col transform transition-transform duration-200 ease-in-out lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        aria-label="Navigation administration"
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800">
          <Link to="/admin" className="flex items-center gap-2.5 text-white font-semibold tracking-tight">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="text-sm">Planning - Admin</span>
          </Link>
          <button
            type="button"
            className="lg:hidden p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
            onClick={() => setSidebarOpen(false)}
            aria-label="Fermer le menu"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {ADMIN_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            if (item.disabled || !item.to) {
              return (
                <div
                  key={item.label}
                  className="flex items-center justify-between px-3 py-2 rounded-md text-sm text-slate-400/80 cursor-not-allowed select-none"
                  aria-disabled="true"
                >
                  <span className="flex items-center gap-3 min-w-0">
                    <Icon className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span className="ml-2 shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-400">
                    Bientôt
                  </span>
                </div>
              );
            }

            return (
              <NavLink
                key={item.label}
                to={item.to}
                end
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-blue-600 text-white"
                      : "text-slate-200 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <footer className="px-4 py-3 border-t border-slate-800 text-xs text-slate-400">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-medium tracking-wide">
              <Rocket className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
              <span>CCORP 2026</span>
            </span>
            <span className="font-mono text-xs text-slate-400">v{APP_VERSION}</span>
          </div>
        </footer>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="lg:hidden p-2 rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
              onClick={() => setSidebarOpen(true)}
              aria-label="Ouvrir le menu"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <Link
              to="/planning"
              className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-700 hover:text-blue-700 transition-colors"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Retour Planning</span>
            </Link>
          </div>

          <div className="flex items-center gap-4">
            {user && (
              <div className="text-right hidden sm:block">
                <p className="text-sm font-medium text-slate-900 leading-tight">
                  {user.prenom} {user.nom}
                </p>
                <p className="text-xs text-slate-500 leading-tight">{user.matricule}</p>
              </div>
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

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
