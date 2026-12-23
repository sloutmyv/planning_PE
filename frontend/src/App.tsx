import type { ReactNode } from "react";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { Loader2 } from "lucide-react";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AdminLayout from "./components/AdminLayout";
import AdminDashboardPage from "./pages/admin/AdminDashboardPage";
import AffectationsPage from "./pages/admin/AffectationsPage";
import AgentsPage from "./pages/admin/AgentsPage";
import BaseVieAdminPage from "./pages/admin/BaseVieAdminPage";
import DepartementsPage from "./pages/admin/DepartementsPage";
import EquipesPage from "./pages/admin/EquipesPage";
import JoursFeriesPage from "./pages/admin/JoursFeriesPage";
import PlansJournalierPage from "./pages/admin/PlansJournalierPage";
import PlansRoulementPage from "./pages/admin/PlansRoulementPage";
import PostesPage from "./pages/admin/PostesPage";
import SauvegardePage from "./pages/admin/SauvegardePage";
import ServicesPage from "./pages/admin/ServicesPage";
import SetupGuidePage from "./pages/admin/SetupGuidePage";
import TransportAdminPage from "./pages/admin/TransportAdminPage";
import TypesHorairePage from "./pages/admin/TypesHorairePage";
import BaseViePage from "./pages/BaseViePage";
import ForbiddenPage from "./pages/ForbiddenPage";
import LoginPage from "./pages/LoginPage";
import PlanningPage from "./pages/PlanningPage";
import SuiviHeuresPage from "./pages/SuiviHeuresPage";
import TransportPage from "./pages/TransportPage";

function LoadingScreen() {
  return (
    <div
      className="min-h-screen bg-slate-50 flex items-center justify-center"
      role="status"
      aria-label="Chargement de la session"
    >
      <Loader2 className="h-6 w-6 animate-spin text-slate-600" aria-hidden="true" />
    </div>
  );
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <LoadingScreen />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}

function RequireSuiviAccess({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <LoadingScreen />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (user.role !== "admin" && user.role !== "cadre" && user.role !== "manager") {
    return <ForbiddenPage />;
  }

  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <LoadingScreen />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (user.role !== "admin") {
    return <ForbiddenPage />;
  }

  return <>{children}</>;
}

function NotFoundPage() {
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center px-4 py-12">
      <div className="max-w-md w-full rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <p className="text-sm font-semibold text-slate-500">Erreur 404</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
          Page introuvable
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          La page que vous recherchez n&apos;existe pas ou a été déplacée.
        </p>
        <div className="mt-6">
          <Link
            to="/planning"
            className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
          >
            Retour au planning
          </Link>
        </div>
      </div>
    </main>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/planning" replace />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/403" element={<ForbiddenPage />} />
      <Route
        path="/planning"
        element={
          <RequireAuth>
            <PlanningPage />
          </RequireAuth>
        }
      />
      <Route
        path="/transport"
        element={
          <RequireAuth>
            <TransportPage />
          </RequireAuth>
        }
      />
      <Route
        path="/base-vie"
        element={
          <RequireAuth>
            <BaseViePage />
          </RequireAuth>
        }
      />
      <Route
        path="/suivi"
        element={
          <RequireSuiviAccess>
            <SuiviHeuresPage />
          </RequireSuiviAccess>
        }
      />
      <Route
        path="/admin"
        element={
          <RequireAdmin>
            <AdminLayout />
          </RequireAdmin>
        }
      >
        <Route index element={<AdminDashboardPage />} />
        <Route path="parcours" element={<SetupGuidePage />} />
        <Route path="services" element={<ServicesPage />} />
        <Route path="departements" element={<DepartementsPage />} />
        <Route path="equipes" element={<EquipesPage />} />
        <Route path="postes" element={<PostesPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="types-horaire" element={<TypesHorairePage />} />
        <Route path="plans-journalier" element={<PlansJournalierPage />} />
        <Route path="plans-roulement" element={<PlansRoulementPage />} />
        <Route path="affectations" element={<AffectationsPage />} />
        <Route path="jours-feries" element={<JoursFeriesPage />} />
        <Route path="transport" element={<TransportAdminPage />} />
        <Route path="base-vie" element={<BaseVieAdminPage />} />
        <Route path="sauvegarde" element={<SauvegardePage />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
