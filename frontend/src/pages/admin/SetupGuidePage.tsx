import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowRight, CheckCircle2, Circle, Loader2, Lock } from "lucide-react";
import { getSetupStatus, type SetupStatus } from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

interface StepConfig {
  id: string;
  title: string;
  description: string;
  count: number;
  done: boolean;
  prerequisiteMet: boolean;
  prerequisiteHint?: string;
  links: Array<{ label: string; to: string }>;
}

function StepRow({ step }: { step: StepConfig }) {
  const statusBadge = step.done ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20 whitespace-nowrap">
      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
      <span>Fait ({step.count})</span>
    </span>
  ) : step.prerequisiteMet ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20 whitespace-nowrap">
      <Circle className="h-3.5 w-3.5" aria-hidden="true" />
      <span>À faire</span>
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-inset ring-slate-500/15 whitespace-nowrap">
      <Lock className="h-3.5 w-3.5" aria-hidden="true" />
      <span>Prérequis manquant</span>
    </span>
  );

  return (
    <li className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 py-4">
      <div className="space-y-1 min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-slate-900">{step.title}</h3>
          {statusBadge}
        </div>
        <p className="text-sm text-slate-600">{step.description}</p>
        {!step.prerequisiteMet && step.prerequisiteHint && (
          <p className="text-xs text-slate-500">{step.prerequisiteHint}</p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 shrink-0">
        {step.links.map((link) =>
          step.prerequisiteMet ? (
            <Link
              key={link.to + link.label}
              to={link.to}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600 whitespace-nowrap"
            >
              <span>{link.label}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          ) : (
            <button
              key={link.to + link.label}
              type="button"
              disabled
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-400 cursor-not-allowed whitespace-nowrap"
            >
              <span>{link.label}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ),
        )}
      </div>
    </li>
  );
}

export default function SetupGuidePage() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const result = await getSetupStatus();
        if (active) {
          setStatus(result);
        }
      } catch (err) {
        if (!active) {
          return;
        }
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Impossible de charger l'avancement du parcours de démarrage.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, []);

  const orgSteps: StepConfig[] = status
    ? [
        {
          id: "services",
          title: "1.1 Services",
          description: "Créez au moins un service d'exploitation et son fuseau horaire.",
          count: status.services,
          done: status.services > 0,
          prerequisiteMet: true,
          links: [{ label: "Gérer les services", to: "/admin/services" }],
        },
        {
          id: "departements",
          title: "1.2 Départements",
          description: "Rattachez vos départements à un service existant.",
          count: status.departements,
          done: status.departements > 0,
          prerequisiteMet: status.services > 0,
          prerequisiteHint: "Prérequis : créer au moins un service.",
          links: [{ label: "Gérer les départements", to: "/admin/departements" }],
        },
        {
          id: "equipes",
          title: "1.3 Équipes",
          description: "Structurez vos équipes au sein de chaque département.",
          count: status.equipes,
          done: status.equipes > 0,
          prerequisiteMet: status.departements > 0,
          prerequisiteHint: "Prérequis : créer au moins un département.",
          links: [{ label: "Gérer les équipes", to: "/admin/equipes" }],
        },
        {
          id: "postes",
          title: "1.4 Postes & association aux équipes",
          description:
            "Définissez les postes réutilisables puis associez-les depuis la composition de chaque équipe.",
          count: status.equipe_postes,
          done: status.equipe_postes > 0,
          prerequisiteMet: status.equipes > 0 && status.postes > 0,
          prerequisiteHint:
            "Prérequis : disposer d'au moins une équipe et d'au moins un poste.",
          links: [
            { label: "Gérer les postes", to: "/admin/postes" },
            { label: "Composer les équipes", to: "/admin/equipes" },
          ],
        },
        {
          id: "agents",
          title: "1.5 Agents & affectations",
          description:
            "Renseignez les collaborateurs puis affectez-les aux postes de leurs équipes.",
          count: status.affectations_agent_poste,
          done: status.affectations_agent_poste > 0,
          prerequisiteMet: status.equipe_postes > 0 && status.agents > 0,
          prerequisiteHint:
            "Prérequis : associer au moins un poste à une équipe et créer au moins un agent.",
          links: [
            { label: "Gérer les agents", to: "/admin/agents" },
            { label: "Affecter dans les équipes", to: "/admin/equipes" },
          ],
        },
      ]
    : [];

  const planSteps: StepConfig[] = status
    ? [
        {
          id: "types-horaire",
          title: "2.1 Types d'horaire",
          description:
            "Vérifiez les codes horaires disponibles (28 types sont pré-chargés par défaut).",
          count: status.types_horaire,
          done: status.types_horaire > 0,
          prerequisiteMet: true,
          links: [{ label: "Voir les types horaire", to: "/admin/types-horaire" }],
        },
        {
          id: "plans-journalier",
          title: "2.2 Roulements journaliers",
          description:
            "Créez des modèles de journée en combinant un service, un type d'horaire et des horaires.",
          count: status.plans_journalier,
          done: status.plans_journalier > 0,
          prerequisiteMet: status.services > 0 && status.types_horaire > 0,
          prerequisiteHint:
            "Prérequis : disposer d'au moins un service et d'au moins un type d'horaire.",
          links: [{ label: "Gérer les roulements journaliers", to: "/admin/plans-journalier" }],
        },
        {
          id: "plans-roulement",
          title: "2.3 Plans de roulement",
          description:
            "Assemblez les roulements journaliers éligibles en cycles hebdomadaires de 1 à 52 semaines.",
          count: status.plans_roulement,
          done: status.plans_roulement > 0,
          prerequisiteMet: status.services > 0 && status.plans_journalier_roulement > 0,
          prerequisiteHint:
            "Prérequis : disposer d'au moins un service et d'un roulement journalier utilisable en roulement.",
          links: [{ label: "Gérer les plans de roulement", to: "/admin/plans-roulement" }],
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Parcours de démarrage
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Ordre recommandé pour configurer les référentiels de Planning.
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
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 shadow-sm">
          <span className="inline-flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Chargement du parcours...</span>
          </span>
        </div>
      ) : (
        status && (
          <div className="space-y-6">
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">
                1. Structure organisationnelle
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Services, départements, équipes, postes et affectations des agents.
              </p>
              <ul className="mt-4 divide-y divide-slate-200">
                {orgSteps.map((step) => (
                  <StepRow key={step.id} step={step} />
                ))}
              </ul>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">
                2. Plans de roulement
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Types d&apos;horaire, roulements journaliers et cycles hebdomadaires de roulement.
              </p>
              <ul className="mt-4 divide-y divide-slate-200">
                {planSteps.map((step) => (
                  <StepRow key={step.id} step={step} />
                ))}
              </ul>
            </section>
          </div>
        )
      )}
    </div>
  );
}
