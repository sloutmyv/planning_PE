import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Plus, Search } from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createAgentPosteAffectation,
  createPlanPosteAffectation,
  deleteAgentPosteAffectation,
  deletePlanPosteAffectation,
  getTeamComposition,
  listAffectations,
  listAgents,
  listDepartements,
  listEquipes,
  listPlansRoulement,
  listServices,
  updateAgentPosteAffectation,
  updatePlanPosteAffectation,
  type AffectationAgentPoste,
  type AffectationPlanPoste,
  type AffectationStatus,
  type Agent,
  type Departement,
  type PlanRoulement,
  type Service,
  type Team,
  type TeamCompositionPoste,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

type AffectationTab = "agent_poste" | "plan_poste";

interface TabDefinition {
  id: AffectationTab;
  label: string;
  createLabel: string;
}

const AFFECTATION_TABS: TabDefinition[] = [
  {
    id: "agent_poste",
    label: "Agents → Postes",
    createLabel: "Nouvelle affectation agent",
  },
  {
    id: "plan_poste",
    label: "Plans → Postes",
    createLabel: "Nouvelle affectation plan",
  },
];

const STATUS_BADGE_CONFIG: Record<
  AffectationStatus,
  { label: string; className: string }
> = {
  active: {
    label: "En cours",
    className: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  upcoming: {
    label: "À venir",
    className: "bg-blue-50 text-blue-700 border-blue-200",
  },
  past: {
    label: "Historique",
    className: "bg-slate-100 text-slate-600 border-slate-200",
  },
};

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

function formatDate(value: string): string {
  const parts = value.split("-");
  if (parts.length !== 3) {
    return value;
  }
  const [year, month, day] = parts;
  return `${day}/${month}/${year}`;
}

function StatusBadge({ status }: { status: AffectationStatus }) {
  const config = STATUS_BADGE_CONFIG[status];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${config.className}`}
    >
      {config.label}
    </span>
  );
}

function isPosteOccupied(poste: TeamCompositionPoste): boolean {
  return poste.agents.some((agent) => agent.active);
}

interface AgentFormState {
  user_id: string;
  equipe_id: string;
  poste_id: string;
  date_debut: string;
  date_fin: string;
}

interface PlanFormState {
  equipe_id: string;
  poste_id: string;
  plan_roulement_id: string;
  date_debut: string;
  date_fin: string;
}

type DeletingTarget =
  | { kind: "agent_poste"; item: AffectationAgentPoste }
  | { kind: "plan_poste"; item: AffectationPlanPoste };

export default function AffectationsPage() {
  const [activeTab, setActiveTab] = useState<AffectationTab>("agent_poste");

  // Référentiels
  const [services, setServices] = useState<Service[]>([]);
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [equipes, setEquipes] = useState<Team[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [plans, setPlans] = useState<PlanRoulement[]>([]);

  // Filtres communs
  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [equipeFilter, setEquipeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"" | AffectationStatus>("");

  // Pagination par onglet
  const [pageAgent, setPageAgent] = useState(1);
  const [pagePlan, setPagePlan] = useState(1);

  // Données
  const [agentItems, setAgentItems] = useState<AffectationAgentPoste[]>([]);
  const [agentTotal, setAgentTotal] = useState(0);
  const [agentPages, setAgentPages] = useState(1);

  const [planItems, setPlanItems] = useState<AffectationPlanPoste[]>([]);
  const [planTotal, setPlanTotal] = useState(0);
  const [planPages, setPlanPages] = useState(1);

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Modale Agent -> Poste
  const [isAgentModalOpen, setIsAgentModalOpen] = useState(false);
  const [editingAgentItem, setEditingAgentItem] = useState<AffectationAgentPoste | null>(
    null,
  );
  const [agentForm, setAgentForm] = useState<AgentFormState>({
    user_id: "",
    equipe_id: "",
    poste_id: "",
    date_debut: todayIso(),
    date_fin: "",
  });
  const [agentTeamPostes, setAgentTeamPostes] = useState<TeamCompositionPoste[]>([]);
  const [loadingAgentPostes, setLoadingAgentPostes] = useState(false);
  const [agentFormError, setAgentFormError] = useState<string | null>(null);
  const [isSubmittingAgent, setIsSubmittingAgent] = useState(false);

  // Modale Plan -> Poste
  const [isPlanModalOpen, setIsPlanModalOpen] = useState(false);
  const [editingPlanItem, setEditingPlanItem] = useState<AffectationPlanPoste | null>(
    null,
  );
  const [planForm, setPlanForm] = useState<PlanFormState>({
    equipe_id: "",
    poste_id: "",
    plan_roulement_id: "",
    date_debut: todayIso(),
    date_fin: "",
  });
  const [planTeamPostes, setPlanTeamPostes] = useState<TeamCompositionPoste[]>([]);
  const [loadingPlanPostes, setLoadingPlanPostes] = useState(false);
  const [planFormError, setPlanFormError] = useState<string | null>(null);
  const [isSubmittingPlan, setIsSubmittingPlan] = useState(false);

  // Suppression
  const [deletingTarget, setDeletingTarget] = useState<DeletingTarget | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Chargement initial des référentiels
  useEffect(() => {
    let active = true;

    async function loadReferences() {
      const [servicesRes, deptsRes, equipesRes, agentsRes, plansRes] =
        await Promise.allSettled([
          listServices({ page: 1, page_size: 200 }),
          listDepartements({ page: 1, page_size: 200, include_closed: true }),
          listEquipes({ page: 1, page_size: 200 }),
          listAgents({ page: 1, page_size: 200 }),
          listPlansRoulement({ page: 1, page_size: 200 }),
        ]);

      if (!active) {
        return;
      }

      if (servicesRes.status === "fulfilled") {
        setServices(servicesRes.value.items);
      }
      if (deptsRes.status === "fulfilled") {
        setDepartements(deptsRes.value.items);
      }
      if (equipesRes.status === "fulfilled") {
        setEquipes(equipesRes.value.items);
      }
      if (agentsRes.status === "fulfilled") {
        setAgents(agentsRes.value.items);
      }
      if (plansRes.status === "fulfilled") {
        setPlans(plansRes.value.items);
      }
    }

    void loadReferences();

    return () => {
      active = false;
    };
  }, []);

  // Mapping departement_id -> service_id pour filtrer équipes et plans par service
  const deptToServiceMap = useMemo(() => {
    const map = new Map<number, number>();
    for (const dept of departements) {
      map.set(dept.id, dept.service_id);
    }
    return map;
  }, [departements]);

  const filteredEquipes = useMemo(() => {
    if (!serviceFilter) {
      return equipes;
    }
    const targetServiceId = Number(serviceFilter);
    return equipes.filter(
      (team) => deptToServiceMap.get(team.departement_id) === targetServiceId,
    );
  }, [equipes, serviceFilter, deptToServiceMap]);

  // Plans filtrés sur le service de l'équipe sélectionnée dans la modale plan->poste
  const selectedPlanTeamServiceId = useMemo(() => {
    if (!planForm.equipe_id) {
      return null;
    }
    const team = equipes.find((t) => String(t.id) === planForm.equipe_id);
    if (!team) {
      return null;
    }
    return deptToServiceMap.get(team.departement_id) ?? null;
  }, [planForm.equipe_id, equipes, deptToServiceMap]);

  const availablePlansForModal = useMemo(() => {
    if (selectedPlanTeamServiceId === null) {
      return plans;
    }
    return plans.filter((plan) => plan.service_id === selectedPlanTeamServiceId);
  }, [plans, selectedPlanTeamServiceId]);

  const currentPage = activeTab === "agent_poste" ? pageAgent : pagePlan;

  const fetchAffectations = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const response = await listAffectations({
        kind: activeTab,
        service_id: serviceFilter ? Number(serviceFilter) : undefined,
        equipe_id: equipeFilter ? Number(equipeFilter) : undefined,
        status: statusFilter || undefined,
        search: search.trim() || undefined,
        page: currentPage,
        page_size: PAGE_SIZE,
      });
      setAgentItems(response.agent_postes.items);
      setAgentTotal(response.agent_postes.total);
      setAgentPages(response.agent_postes.pages);

      setPlanItems(response.plan_postes.items);
      setPlanTotal(response.plan_postes.total);
      setPlanPages(response.plan_postes.pages);
    } catch (err) {
      setLoadError(getErrorMessage(err, "Impossible de charger les affectations."));
    } finally {
      setIsLoading(false);
    }
  }, [activeTab, serviceFilter, equipeFilter, statusFilter, search, currentPage]);

  useEffect(() => {
    void fetchAffectations();
  }, [fetchAffectations]);

  // Chargement des postes de l'équipe sélectionnée dans la modale Agent -> Poste
  useEffect(() => {
    if (!isAgentModalOpen || editingAgentItem || !agentForm.equipe_id) {
      setAgentTeamPostes([]);
      return;
    }

    let active = true;
    setLoadingAgentPostes(true);
    void getTeamComposition(Number(agentForm.equipe_id))
      .then((comp) => {
        if (active) {
          setAgentTeamPostes(comp.postes);
        }
      })
      .catch(() => {
        if (active) {
          setAgentTeamPostes([]);
        }
      })
      .finally(() => {
        if (active) {
          setLoadingAgentPostes(false);
        }
      });

    return () => {
      active = false;
    };
  }, [isAgentModalOpen, editingAgentItem, agentForm.equipe_id]);

  // Chargement des postes de l'équipe sélectionnée dans la modale Plan -> Poste
  useEffect(() => {
    if (!isPlanModalOpen || editingPlanItem || !planForm.equipe_id) {
      setPlanTeamPostes([]);
      return;
    }

    let active = true;
    setLoadingPlanPostes(true);
    void getTeamComposition(Number(planForm.equipe_id))
      .then((comp) => {
        if (active) {
          setPlanTeamPostes(comp.postes);
        }
      })
      .catch(() => {
        if (active) {
          setPlanTeamPostes([]);
        }
      })
      .finally(() => {
        if (active) {
          setLoadingPlanPostes(false);
        }
      });

    return () => {
      active = false;
    };
  }, [isPlanModalOpen, editingPlanItem, planForm.equipe_id]);

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setEquipeFilter("");
    setPageAgent(1);
    setPagePlan(1);
  };

  const handleEquipeFilterChange = (value: string) => {
    setEquipeFilter(value);
    setPageAgent(1);
    setPagePlan(1);
  };

  const handleStatusFilterChange = (value: string) => {
    setStatusFilter(value as "" | AffectationStatus);
    setPageAgent(1);
    setPagePlan(1);
  };

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPageAgent(1);
    setPagePlan(1);
  };

  // Ouverture modales création
  const openCreateAgentModal = () => {
    setEditingAgentItem(null);
    setAgentForm({
      user_id: "",
      equipe_id: equipeFilter || "",
      poste_id: "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setAgentFormError(null);
    setIsAgentModalOpen(true);
  };

  const openEditAgentModal = (item: AffectationAgentPoste) => {
    setEditingAgentItem(item);
    setAgentForm({
      user_id: String(item.user_id),
      equipe_id: String(item.equipe_id),
      poste_id: String(item.poste_id),
      date_debut: item.date_debut,
      date_fin: item.date_fin ?? "",
    });
    setAgentFormError(null);
    setIsAgentModalOpen(true);
  };

  const openCreatePlanModal = () => {
    setEditingPlanItem(null);
    setPlanForm({
      equipe_id: equipeFilter || "",
      poste_id: "",
      plan_roulement_id: "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setPlanFormError(null);
    setIsPlanModalOpen(true);
  };

  const openEditPlanModal = (item: AffectationPlanPoste) => {
    setEditingPlanItem(item);
    setPlanForm({
      equipe_id: String(item.equipe_id),
      poste_id: String(item.poste_id),
      plan_roulement_id: String(item.plan_roulement_id),
      date_debut: item.date_debut,
      date_fin: item.date_fin ?? "",
    });
    setPlanFormError(null);
    setIsPlanModalOpen(true);
  };

  const handlePrimaryCreateClick = () => {
    if (activeTab === "agent_poste") {
      openCreateAgentModal();
    } else {
      openCreatePlanModal();
    }
  };

  const handleAgentSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAgentFormError(null);

    if (!agentForm.date_debut) {
      setAgentFormError("La date de début est obligatoire.");
      return;
    }
    if (agentForm.date_fin && agentForm.date_fin < agentForm.date_debut) {
      setAgentFormError("La date de fin doit être postérieure ou égale à la date de début.");
      return;
    }

    if (!editingAgentItem) {
      if (!agentForm.user_id || !agentForm.equipe_id || !agentForm.poste_id) {
        setAgentFormError("Veuillez sélectionner un agent, une équipe et un poste.");
        return;
      }
    }

    setIsSubmittingAgent(true);
    try {
      if (editingAgentItem) {
        await updateAgentPosteAffectation(editingAgentItem.id, {
          date_debut: agentForm.date_debut,
          date_fin: agentForm.date_fin || null,
        });
      } else {
        await createAgentPosteAffectation({
          user_id: Number(agentForm.user_id),
          equipe_id: Number(agentForm.equipe_id),
          poste_id: Number(agentForm.poste_id),
          date_debut: agentForm.date_debut,
          date_fin: agentForm.date_fin || null,
        });
      }
      setIsAgentModalOpen(false);
      await fetchAffectations();
    } catch (err) {
      setAgentFormError(
        getErrorMessage(err, "Impossible d'enregistrer l'affectation agent."),
      );
    } finally {
      setIsSubmittingAgent(false);
    }
  };

  const handlePlanSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPlanFormError(null);

    if (!planForm.date_debut) {
      setPlanFormError("La date de début est obligatoire.");
      return;
    }
    if (planForm.date_fin && planForm.date_fin < planForm.date_debut) {
      setPlanFormError("La date de fin doit être postérieure ou égale à la date de début.");
      return;
    }

    if (!editingPlanItem) {
      if (!planForm.equipe_id || !planForm.poste_id || !planForm.plan_roulement_id) {
        setPlanFormError(
          "Veuillez sélectionner une équipe, un poste et un plan de roulement.",
        );
        return;
      }
    }

    setIsSubmittingPlan(true);
    try {
      if (editingPlanItem) {
        await updatePlanPosteAffectation(editingPlanItem.id, {
          date_debut: planForm.date_debut,
          date_fin: planForm.date_fin || null,
        });
      } else {
        await createPlanPosteAffectation({
          plan_roulement_id: Number(planForm.plan_roulement_id),
          equipe_id: Number(planForm.equipe_id),
          poste_id: Number(planForm.poste_id),
          date_debut: planForm.date_debut,
          date_fin: planForm.date_fin || null,
        });
      }
      setIsPlanModalOpen(false);
      await fetchAffectations();
    } catch (err) {
      setPlanFormError(
        getErrorMessage(err, "Impossible d'enregistrer l'affectation plan."),
      );
    } finally {
      setIsSubmittingPlan(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingTarget) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      if (deletingTarget.kind === "agent_poste") {
        await deleteAgentPosteAffectation(deletingTarget.item.id);
      } else {
        await deletePlanPosteAffectation(deletingTarget.item.id);
      }
      setDeletingTarget(null);
      await fetchAffectations();
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de supprimer cette affectation."));
    } finally {
      setIsDeleting(false);
    }
  };

  const activeTabDef =
    AFFECTATION_TABS.find((t) => t.id === activeTab) ?? AFFECTATION_TABS[0];

  return (
    <div className="space-y-6">
      {/* En-tête */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Affectations
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion centralisée des affectations périodiques d&apos;agents et de plans de
            roulement aux postes d&apos;équipe.
          </p>
        </div>

        <button
          type="button"
          onClick={handlePrimaryCreateClick}
          className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>{activeTabDef.createLabel}</span>
        </button>
      </div>

      {/* Onglets */}
      <div className="border-b border-slate-200">
        <div
          role="tablist"
          aria-label="Types d'affectations"
          className="flex flex-wrap gap-2"
        >
          {AFFECTATION_TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            const count = tab.id === "agent_poste" ? agentTotal : planTotal;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={isActive}
                aria-controls={`panel-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex h-10 items-center gap-2 border-b-2 px-4 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-inset ${
                  isActive
                    ? "border-blue-600 text-blue-700"
                    : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900"
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                    isActive
                      ? "bg-blue-50 text-blue-700"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Barre de filtres commune */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label htmlFor="affectations-search" className="sr-only">
              Rechercher
            </label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="affectations-search"
                type="search"
                value={search}
                onChange={(e) => handleSearchChange(e.target.value)}
                placeholder="Rechercher agent, plan, poste..."
                className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div>
            <label htmlFor="affectations-service-filter" className="sr-only">
              Filtrer par service
            </label>
            <select
              id="affectations-service-filter"
              aria-label="Service"
              value={serviceFilter}
              onChange={(e) => handleServiceFilterChange(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Tous les services</option>
              {services.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.nom}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="affectations-equipe-filter" className="sr-only">
              Filtrer par équipe
            </label>
            <select
              id="affectations-equipe-filter"
              aria-label="Équipe"
              value={equipeFilter}
              onChange={(e) => handleEquipeFilterChange(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Toutes les équipes</option>
              {filteredEquipes.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.nom}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="affectations-status-filter" className="sr-only">
              Filtrer par statut
            </label>
            <select
              id="affectations-status-filter"
              aria-label="Statut"
              value={statusFilter}
              onChange={(e) => handleStatusFilterChange(e.target.value)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Tous les statuts</option>
              <option value="active">En cours</option>
              <option value="upcoming">À venir</option>
              <option value="past">Historique</option>
            </select>
          </div>
        </div>
      </div>

      {/* Erreur de chargement */}
      {loadError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{loadError}</span>
        </div>
      )}

      {/* Tableau Onglet 1 : Agents → Postes */}
      {activeTab === "agent_poste" && (
        <div
          role="tabpanel"
          id="panel-agent_poste"
          aria-labelledby="tab-agent_poste"
          className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Agent</th>
                  <th className="px-4 py-3">Rattachement</th>
                  <th className="px-4 py-3">Poste</th>
                  <th className="px-4 py-3">Période</th>
                  <th className="px-4 py-3">Statut</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {isLoading ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Chargement des affectations...</span>
                      </span>
                    </td>
                  </tr>
                ) : agentItems.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                      Aucune affectation d&apos;agent trouvée.
                    </td>
                  </tr>
                ) : (
                  agentItems.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {item.user_prenom} {item.user_nom}
                        </div>
                        <div className="text-xs text-slate-500">
                          {item.user_matricule}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-800">
                          {item.service_nom}
                        </div>
                        <div className="text-xs text-slate-500">
                          {item.departement_nom} · {item.equipe_nom}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-800">{item.poste_nom}</td>
                      <td className="px-4 py-3 whitespace-nowrap text-slate-700">
                        {formatDate(item.date_debut)} →{" "}
                        {item.date_fin ? formatDate(item.date_fin) : "en cours"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <EditIconButton
                            onClick={() => openEditAgentModal(item)}
                            label={`Modifier l'affectation de ${item.user_prenom} ${item.user_nom}`}
                          />
                          <DeleteIconButton
                            onClick={() => {
                              setDeleteError(null);
                              setDeletingTarget({ kind: "agent_poste", item });
                            }}
                            label={`Supprimer l'affectation de ${item.user_prenom} ${item.user_nom}`}
                          />
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <Pagination
            page={pageAgent}
            pages={agentPages}
            total={agentTotal}
            pageSize={PAGE_SIZE}
            onPageChange={setPageAgent}
          />
        </div>
      )}

      {/* Tableau Onglet 2 : Plans → Postes */}
      {activeTab === "plan_poste" && (
        <div
          role="tabpanel"
          id="panel-plan_poste"
          aria-labelledby="tab-plan_poste"
          className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Plan de roulement</th>
                  <th className="px-4 py-3">Rattachement</th>
                  <th className="px-4 py-3">Poste</th>
                  <th className="px-4 py-3">Période</th>
                  <th className="px-4 py-3">Statut</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {isLoading ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Chargement des affectations...</span>
                      </span>
                    </td>
                  </tr>
                ) : planItems.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                      Aucune affectation de plan de roulement trouvée.
                    </td>
                  </tr>
                ) : (
                  planItems.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {item.plan_roulement_nom}
                        </div>
                        <div className="text-xs text-slate-500">
                          ({item.plan_duree_semaines} sem.)
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-800">
                          {item.service_nom}
                        </div>
                        <div className="text-xs text-slate-500">
                          {item.departement_nom} · {item.equipe_nom}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-800">{item.poste_nom}</td>
                      <td className="px-4 py-3 whitespace-nowrap text-slate-700">
                        {formatDate(item.date_debut)} →{" "}
                        {item.date_fin ? formatDate(item.date_fin) : "en cours"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <EditIconButton
                            onClick={() => openEditPlanModal(item)}
                            label={`Modifier l'affectation du plan ${item.plan_roulement_nom}`}
                          />
                          <DeleteIconButton
                            onClick={() => {
                              setDeleteError(null);
                              setDeletingTarget({ kind: "plan_poste", item });
                            }}
                            label={`Supprimer l'affectation du plan ${item.plan_roulement_nom}`}
                          />
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <Pagination
            page={pagePlan}
            pages={planPages}
            total={planTotal}
            pageSize={PAGE_SIZE}
            onPageChange={setPagePlan}
          />
        </div>
      )}

      {/* Modale Création / Édition : Agent → Poste */}
      <Modal
        isOpen={isAgentModalOpen}
        onClose={() => setIsAgentModalOpen(false)}
        title={
          editingAgentItem
            ? "Modifier l'affectation agent"
            : "Nouvelle affectation agent"
        }
        size="md"
      >
        <form onSubmit={handleAgentSubmit} className="space-y-4">
          {agentFormError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{agentFormError}</span>
            </div>
          )}

          {editingAgentItem ? (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div>
                <span className="font-medium text-slate-500">Agent : </span>
                <span className="font-semibold text-slate-900">
                  {editingAgentItem.user_matricule} — {editingAgentItem.user_prenom}{" "}
                  {editingAgentItem.user_nom}
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Équipe : </span>
                <span className="text-slate-900">
                  {editingAgentItem.service_nom} · {editingAgentItem.departement_nom} ·{" "}
                  {editingAgentItem.equipe_nom}
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Poste : </span>
                <span className="text-slate-900">{editingAgentItem.poste_nom}</span>
              </div>
            </div>
          ) : (
            <>
              <div>
                <label
                  htmlFor="agent-affectation-user"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Agent
                </label>
                <select
                  id="agent-affectation-user"
                  required
                  value={agentForm.user_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({ ...prev, user_id: e.target.value }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Sélectionner un agent</option>
                  {agents.map((agent) => (
                    <option key={agent.id} value={agent.id}>
                      {agent.matricule} — {agent.prenom} {agent.nom}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="agent-affectation-equipe"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Équipe
                </label>
                <select
                  id="agent-affectation-equipe"
                  required
                  value={agentForm.equipe_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({
                      ...prev,
                      equipe_id: e.target.value,
                      poste_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Sélectionner une équipe</option>
                  {equipes.map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.nom}
                      {team.departement_nom ? ` (${team.departement_nom})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="agent-affectation-poste"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Poste
                </label>
                <select
                  id="agent-affectation-poste"
                  required
                  disabled={!agentForm.equipe_id || loadingAgentPostes}
                  value={agentForm.poste_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({ ...prev, poste_id: e.target.value }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
                >
                  <option value="">
                    {loadingAgentPostes
                      ? "Chargement des postes..."
                      : !agentForm.equipe_id
                        ? "Sélectionnez d'abord une équipe"
                        : "Sélectionner un poste"}
                  </option>
                  {agentTeamPostes.map((poste) => (
                    <option key={poste.poste_id} value={poste.poste_id}>
                      {poste.nom} ({isPosteOccupied(poste) ? "Occupé" : "Vacant"})
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="agent-affectation-date-debut"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Date début
              </label>
              <input
                id="agent-affectation-date-debut"
                type="date"
                required
                value={agentForm.date_debut}
                onChange={(e) =>
                  setAgentForm((prev) => ({ ...prev, date_debut: e.target.value }))
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div>
              <label
                htmlFor="agent-affectation-date-fin"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Date fin (optionnelle)
              </label>
              <input
                id="agent-affectation-date-fin"
                type="date"
                value={agentForm.date_fin}
                onChange={(e) =>
                  setAgentForm((prev) => ({ ...prev, date_fin: e.target.value }))
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={() => setIsAgentModalOpen(false)}
              className="inline-flex h-10 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={isSubmittingAgent}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmittingAgent && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>{editingAgentItem ? "Enregistrer" : "Créer l'affectation"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modale Création / Édition : Plan → Poste */}
      <Modal
        isOpen={isPlanModalOpen}
        onClose={() => setIsPlanModalOpen(false)}
        title={
          editingPlanItem
            ? "Modifier l'affectation plan"
            : "Nouvelle affectation plan"
        }
        size="md"
      >
        <form onSubmit={handlePlanSubmit} className="space-y-4">
          {planFormError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{planFormError}</span>
            </div>
          )}

          {editingPlanItem ? (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div>
                <span className="font-medium text-slate-500">Plan de roulement : </span>
                <span className="font-semibold text-slate-900">
                  {editingPlanItem.plan_roulement_nom} (
                  {editingPlanItem.plan_duree_semaines} sem.)
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Équipe : </span>
                <span className="text-slate-900">
                  {editingPlanItem.service_nom} · {editingPlanItem.departement_nom} ·{" "}
                  {editingPlanItem.equipe_nom}
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Poste : </span>
                <span className="text-slate-900">{editingPlanItem.poste_nom}</span>
              </div>
            </div>
          ) : (
            <>
              <div>
                <label
                  htmlFor="plan-affectation-equipe"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Équipe
                </label>
                <select
                  id="plan-affectation-equipe"
                  required
                  value={planForm.equipe_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({
                      ...prev,
                      equipe_id: e.target.value,
                      poste_id: "",
                      plan_roulement_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Sélectionner une équipe</option>
                  {equipes.map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.nom}
                      {team.departement_nom ? ` (${team.departement_nom})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="plan-affectation-poste"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Poste
                </label>
                <select
                  id="plan-affectation-poste"
                  required
                  disabled={!planForm.equipe_id || loadingPlanPostes}
                  value={planForm.poste_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({ ...prev, poste_id: e.target.value }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
                >
                  <option value="">
                    {loadingPlanPostes
                      ? "Chargement des postes..."
                      : !planForm.equipe_id
                        ? "Sélectionnez d'abord une équipe"
                        : "Sélectionner un poste"}
                  </option>
                  {planTeamPostes.map((poste) => (
                    <option key={poste.poste_id} value={poste.poste_id}>
                      {poste.nom} ({isPosteOccupied(poste) ? "Occupé" : "Vacant"})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="plan-affectation-plan"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Plan de roulement
                </label>
                <select
                  id="plan-affectation-plan"
                  required
                  disabled={!planForm.equipe_id}
                  value={planForm.plan_roulement_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({
                      ...prev,
                      plan_roulement_id: e.target.value,
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
                >
                  <option value="">
                    {!planForm.equipe_id
                      ? "Sélectionnez d'abord une équipe"
                      : availablePlansForModal.length === 0
                        ? "Aucun plan pour ce service"
                        : "Sélectionner un plan de roulement"}
                  </option>
                  {availablePlansForModal.map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.nom} ({plan.duree_semaines} sem.)
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="plan-affectation-date-debut"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Date début
              </label>
              <input
                id="plan-affectation-date-debut"
                type="date"
                required
                value={planForm.date_debut}
                onChange={(e) =>
                  setPlanForm((prev) => ({ ...prev, date_debut: e.target.value }))
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div>
              <label
                htmlFor="plan-affectation-date-fin"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Date fin (optionnelle)
              </label>
              <input
                id="plan-affectation-date-fin"
                type="date"
                value={planForm.date_fin}
                onChange={(e) =>
                  setPlanForm((prev) => ({ ...prev, date_fin: e.target.value }))
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={() => setIsPlanModalOpen(false)}
              className="inline-flex h-10 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={isSubmittingPlan}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmittingPlan && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>{editingPlanItem ? "Enregistrer" : "Créer l'affectation"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de suppression */}
      <ConfirmDialog
        isOpen={Boolean(deletingTarget)}
        title="Supprimer l'affectation"
        message={
          deletingTarget?.kind === "agent_poste"
            ? `Voulez-vous vraiment supprimer l'affectation de ${deletingTarget.item.user_prenom} ${deletingTarget.item.user_nom} au poste ${deletingTarget.item.poste_nom} (${deletingTarget.item.equipe_nom}) ?`
            : deletingTarget?.kind === "plan_poste"
              ? `Voulez-vous vraiment supprimer l'affectation du plan ${deletingTarget.item.plan_roulement_nom} au poste ${deletingTarget.item.poste_nom} (${deletingTarget.item.equipe_nom}) ?`
              : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        onConfirm={() => {
          void handleConfirmDelete();
        }}
        onCancel={() => {
          setDeletingTarget(null);
          setDeleteError(null);
        }}
      />
    </div>
  );
}
