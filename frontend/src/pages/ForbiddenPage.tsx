import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";

export default function ForbiddenPage() {
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center px-4 py-12">
      <div className="max-w-md w-full rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600">
          <ShieldAlert className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="mt-4 text-sm font-semibold text-red-600">Erreur 403</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
          Accès non autorisé
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Vous ne disposez pas des droits nécessaires pour accéder à cette section.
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
