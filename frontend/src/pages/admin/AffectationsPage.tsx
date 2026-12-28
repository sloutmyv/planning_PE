import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  CalendarClock,
  Eye,
  Info,
  Loader2,
  Play,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import TeamMultiSelect from "../../components/admin/TeamMultiSelect";
import {
  clearPlanning,
  createAgentPosteAffectation,
  createPlanPosteAffectation,
  deleteAgentPosteAffectation,
  deletePlanPosteAffectation,
  fetchAllPages,
  generatePlanning,
  getTeamComposition,
  listAffectations,
  listAgents,
  listDepartements,
  listEquipes,
  listPlansRoulement,
  listServices,
  regeneratePlanning,
  updateAgentPosteAffectation,
  updatePlanPosteAffectation,
  type AffectationAgentPoste,
  type AffectationPlanPoste,
  type AffectationStatus,
  type Agent,
  type ClearPlanningResult,
  type Departement,
  type GeneratePlanningResult,
  type JoursFeriesMode,
  type PlanRoulement,
  type RegeneratePlanningResult,
  type Service,
  type Team,
  type TeamCompositionPoste,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

type AffectationTab = "agent_poste" | "plan_poste" | "generation";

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
  {
    id: "generation",
    label: "Génération & Régénération",
    createLabel: "",
  },
];

function firstDayOfCurrentMonthIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}-01`;
}

function lastDayOfCurrentMonthIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = now.getMonth() + 1;
  const lastDay = new Date(year, month, 0).getDate();
  return `${year}-${String(month).padStart(2, "0")}-${String(lastDay).padStart(2, "0")}`;
}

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

function buildPosteOptionLabels(
  postes: TeamCompositionPoste[],
): Map<number, string> {
  const counts = new Map<number, number>();
  for (const p of postes) {
    counts.set(p.poste_id, (counts.get(p.poste_id) ?? 0) + 1);
  }
  const seen = new Map<number, number>();
  const labels = new Map<number, string>();
  for (const p of postes) {
    const isDup = (counts.get(p.poste_id) ?? 1) > 1;
    const occupancy = isPosteOccupied(p) ? "Occupé" : "Vacant";
    if (isDup) {
      const idx = (seen.get(p.poste_id) ?? 0) + 1;
      seen.set(p.poste_id, idx);
      labels.set(p.id, `${p.nom} #${idx} (ordre ${p.ordre}) (${occupancy})`);
    } else {
      labels.set(p.id, `${p.nom} (${occupancy})`);
    }
  }
  return labels;
}

interface AgentFormState {
  service_id: string;
  user_id: string;
  equipe_id: string;
  equipe_poste_id: string;
  date_debut: string;
  date_fin: string;
}

interface PlanFormState {
  service_id: string;
  equipe_id: string;
  equipe_poste_id: string;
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
  const [refError, setRefError] = useState<string | null>(null);

  // Modale Agent -> Poste
  const [isAgentModalOpen, setIsAgentModalOpen] = useState(false);
  const [editingAgentItem, setEditingAgentItem] = useState<AffectationAgentPoste | null>(
    null,
  );
  const [agentForm, setAgentForm] = useState<AgentFormState>({
    service_id: "",
    user_id: "",
    equipe_id: "",
    equipe_poste_id: "",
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
    service_id: "",
    equipe_id: "",
    equipe_poste_id: "",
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

  // Génération planning (Bloc 3.2 / 3.4 multi-équipes)
  const [genEquipeIds, setGenEquipeIds] = useState<number[]>([]);
  const [genDateDebut, setGenDateDebut] = useState(firstDayOfCurrentMonthIso);
  const [genDateFin, setGenDateFin] = useState(lastDayOfCurrentMonthIso);
  const [genJoursFeriesMode, setGenJoursFeriesMode] = useState<JoursFeriesMode>("poste");
  const [isGenerating, setIsGenerating] = useState(false);
  const [genAction, setGenAction] = useState<"preview" | "generate" | null>(null);
  const [genError, setGenError] = useState<string | null>(null);
  const [genResult, setGenResult] = useState<GeneratePlanningResult | null>(null);

  // Régénération planning (Bloc 3.3 / 3.4 multi-équipes)
  const [regenEquipeIds, setRegenEquipeIds] = useState<number[]>([]);
  const [regenDateDebut, setRegenDateDebut] = useState(todayIso);
  const [regenDateFin, setRegenDateFin] = useState("");
  const [regenConserverModifs, setRegenConserverModifs] = useState(true);
  const [regenJoursFeriesMode, setRegenJoursFeriesMode] =
    useState<JoursFeriesMode>("poste");
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [regenAction, setRegenAction] = useState<"preview" | "apply" | null>(null);
  const [regenError, setRegenError] = useState<string | null>(null);
  const [regenResult, setRegenResult] = useState<RegeneratePlanningResult | null>(null);
  const [regenPreviewSignature, setRegenPreviewSignature] = useState<string | null>(
    null,
  );

  // Effacement planning sur une période
  const [clearEquipeIds, setClearEquipeIds] = useState<number[]>([]);
  const [clearDateDebut, setClearDateDebut] = useState(firstDayOfCurrentMonthIso);
  const [clearDateFin, setClearDateFin] = useState(lastDayOfCurrentMonthIso);
  const [clearConserverModifs, setClearConserverModifs] = useState(true);
  const [isClearing, setIsClearing] = useState(false);
  const [clearAction, setClearAction] = useState<"preview" | "apply" | null>(null);
  const [clearError, setClearError] = useState<string | null>(null);
  const [clearResult, setClearResult] = useState<ClearPlanningResult | null>(null);
  const [clearPreviewSignature, setClearPreviewSignature] = useState<string | null>(
    null,
  );

  // Chargement des référentiels (toutes pages)
  const loadReferences = useCallback(async () => {
    const [servicesRes, deptsRes, equipesRes, agentsRes, plansRes] =
      await Promise.allSettled([
        fetchAllPages(
          (pageNum, pageSize) => listServices({ page: pageNum, page_size: pageSize }),
          200,
        ),
        fetchAllPages(
          (pageNum, pageSize) =>
            listDepartements({
              page: pageNum,
              page_size: pageSize,
              include_closed: true,
            }),
          200,
        ),
        fetchAllPages(
          (pageNum, pageSize) => listEquipes({ page: pageNum, page_size: pageSize }),
          200,
        ),
        fetchAllPages(
          (pageNum, pageSize) => listAgents({ page: pageNum, page_size: pageSize }),
          200,
        ),
        fetchAllPages(
          (pageNum, pageSize) =>
            listPlansRoulement({ page: pageNum, page_size: pageSize }),
          200,
        ),
      ]);

    const failures: string[] = [];
    if (servicesRes.status === "fulfilled") {
      setServices(servicesRes.value);
    } else {
      failures.push("services");
    }
    if (deptsRes.status === "fulfilled") {
      setDepartements(deptsRes.value);
    } else {
      failures.push("départements");
    }
    if (equipesRes.status === "fulfilled") {
      setEquipes(equipesRes.value);
    } else {
      failures.push("équipes");
    }
    if (agentsRes.status === "fulfilled") {
      setAgents(agentsRes.value);
    } else {
      failures.push("agents");
    }
    if (plansRes.status === "fulfilled") {
      setPlans(plansRes.value);
    } else {
      failures.push("plans de roulement");
    }
    setRefError(
      failures.length > 0
        ? `Impossible de charger les référentiels : ${failures.join(", ")}.`
        : null,
    );
  }, []);

  useEffect(() => {
    void loadReferences();
  }, [loadReferences]);

  // Mapping departement_id -> service_id pour filtrer équipes et plans par service
  const deptToServiceMap = useMemo(() => {
    const map = new Map<number, number>();
    for (const dept of departements) {
      map.set(dept.id, dept.service_id);
    }
    return map;
  }, [departements]);

  const serviceNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const service of services) {
      map.set(service.id, service.nom);
    }
    return map;
  }, [services]);

  const equipeNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const team of equipes) {
      map.set(team.id, team.nom);
    }
    return map;
  }, [equipes]);

  const filteredEquipes = useMemo(() => {
    if (!serviceFilter) {
      return equipes;
    }
    const targetServiceId = Number(serviceFilter);
    return equipes.filter(
      (team) =>
        (team.service_id ?? deptToServiceMap.get(team.departement_id)) ===
        targetServiceId,
    );
  }, [equipes, serviceFilter, deptToServiceMap]);

  // Équipes filtrées sur le service sélectionné dans la modale Agent -> Poste
  const agentModalEquipes = useMemo(() => {
    if (!agentForm.service_id) {
      return [];
    }
    const targetServiceId = Number(agentForm.service_id);
    return equipes.filter(
      (team) =>
        (team.service_id ?? deptToServiceMap.get(team.departement_id)) ===
        targetServiceId,
    );
  }, [equipes, agentForm.service_id, deptToServiceMap]);

  // Agents groupés par service dans la modale Agent -> Poste (Poste Vacant toujours en tête)
  const groupedAgentsForModal = useMemo(() => {
    const vacantAgents = agents.filter((a) => a.is_vacant_placeholder);
    const regularAgents = agents.filter((a) => !a.is_vacant_placeholder);
    if (!agentForm.service_id) {
      return {
        vacantAgents,
        inService: regularAgents,
        otherServices: [] as Agent[],
        shouldGroup: false,
      };
    }
    const targetServiceId = Number(agentForm.service_id);
    const inService: Agent[] = [];
    const otherServices: Agent[] = [];
    for (const agent of regularAgents) {
      if (agent.service_id === targetServiceId) {
        inService.push(agent);
      } else {
        otherServices.push(agent);
      }
    }
    return {
      vacantAgents,
      inService,
      otherServices,
      shouldGroup: otherServices.length > 0,
    };
  }, [agents, agentForm.service_id]);

  // Équipes filtrées sur le service sélectionné dans la modale Plan -> Poste
  const planModalEquipes = useMemo(() => {
    if (!planForm.service_id) {
      return [];
    }
    const targetServiceId = Number(planForm.service_id);
    return equipes.filter(
      (team) =>
        (team.service_id ?? deptToServiceMap.get(team.departement_id)) ===
        targetServiceId,
    );
  }, [equipes, planForm.service_id, deptToServiceMap]);

  // Plans filtrés sur le service sélectionné dans la modale Plan -> Poste
  const availablePlansForModal = useMemo(() => {
    if (!planForm.service_id) {
      return [];
    }
    const targetServiceId = Number(planForm.service_id);
    return plans.filter((plan) => plan.service_id === targetServiceId);
  }, [plans, planForm.service_id]);

  const agentPosteLabels = useMemo(
    () => buildPosteOptionLabels(agentTeamPostes),
    [agentTeamPostes],
  );

  const planPosteLabels = useMemo(
    () => buildPosteOptionLabels(planTeamPostes),
    [planTeamPostes],
  );

  const currentPage = activeTab === "agent_poste" ? pageAgent : pagePlan;

  const fetchAffectations = useCallback(async () => {
    if (activeTab === "generation") {
      return;
    }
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

  const resolveInitialServiceId = (): string => {
    if (serviceFilter) {
      return serviceFilter;
    }
    if (equipeFilter) {
      const team = equipes.find((t) => String(t.id) === equipeFilter);
      if (team) {
        const svcId = team.service_id ?? deptToServiceMap.get(team.departement_id);
        if (svcId !== undefined && svcId !== null) {
          return String(svcId);
        }
      }
    }
    return "";
  };

  // Ouverture modales création
  const openCreateAgentModal = () => {
    void loadReferences();
    const initialServiceId = resolveInitialServiceId();
    setEditingAgentItem(null);
    setAgentForm({
      service_id: initialServiceId,
      user_id: "",
      equipe_id: initialServiceId ? equipeFilter || "" : "",
      equipe_poste_id: "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setAgentFormError(null);
    setIsAgentModalOpen(true);
  };

  const openEditAgentModal = (item: AffectationAgentPoste) => {
    void loadReferences();
    setEditingAgentItem(item);
    setAgentForm({
      service_id: String(item.service_id),
      user_id: String(item.user_id),
      equipe_id: String(item.equipe_id),
      equipe_poste_id: String(item.equipe_poste_id),
      date_debut: item.date_debut,
      date_fin: item.date_fin ?? "",
    });
    setAgentFormError(null);
    setIsAgentModalOpen(true);
  };

  const openCreatePlanModal = () => {
    void loadReferences();
    const initialServiceId = resolveInitialServiceId();
    setEditingPlanItem(null);
    setPlanForm({
      service_id: initialServiceId,
      equipe_id: initialServiceId ? equipeFilter || "" : "",
      equipe_poste_id: "",
      plan_roulement_id: "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setPlanFormError(null);
    setIsPlanModalOpen(true);
  };

  const openEditPlanModal = (item: AffectationPlanPoste) => {
    void loadReferences();
    setEditingPlanItem(item);
    setPlanForm({
      service_id: String(item.service_id),
      equipe_id: String(item.equipe_id),
      equipe_poste_id: String(item.equipe_poste_id),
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
      if (
        !agentForm.service_id ||
        !agentForm.user_id ||
        !agentForm.equipe_id ||
        !agentForm.equipe_poste_id
      ) {
        setAgentFormError(
          "Veuillez sélectionner un service, une équipe, un poste et un agent.",
        );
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
        const selectedPoste = agentTeamPostes.find(
          (p) => String(p.id) === agentForm.equipe_poste_id,
        );
        if (!selectedPoste) {
          setAgentFormError("Poste sélectionné introuvable.");
          setIsSubmittingAgent(false);
          return;
        }
        await createAgentPosteAffectation({
          user_id: Number(agentForm.user_id),
          equipe_id: Number(agentForm.equipe_id),
          equipe_poste_id: selectedPoste.id,
          poste_id: selectedPoste.poste_id,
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
      if (
        !planForm.service_id ||
        !planForm.equipe_id ||
        !planForm.equipe_poste_id ||
        !planForm.plan_roulement_id
      ) {
        setPlanFormError(
          "Veuillez sélectionner un service, une équipe, un poste et un plan de roulement.",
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
        const selectedPoste = planTeamPostes.find(
          (p) => String(p.id) === planForm.equipe_poste_id,
        );
        if (!selectedPoste) {
          setPlanFormError("Poste sélectionné introuvable.");
          setIsSubmittingPlan(false);
          return;
        }
        await createPlanPosteAffectation({
          plan_roulement_id: Number(planForm.plan_roulement_id),
          equipe_id: Number(planForm.equipe_id),
          equipe_poste_id: selectedPoste.id,
          poste_id: selectedPoste.poste_id,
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

  const validateGenerationForm = (): boolean => {
    if (genEquipeIds.length === 0) {
      setGenError("Veuillez sélectionner au moins une équipe.");
      return false;
    }
    if (!genDateDebut || !genDateFin) {
      setGenError("Les dates de début et de fin sont obligatoires.");
      return false;
    }
    if (genDateFin < genDateDebut) {
      setGenError("La date de fin doit être postérieure ou égale à la date de début.");
      return false;
    }
    return true;
  };

  const handleRunGeneration = async (dryRun: boolean) => {
    setGenError(null);
    if (!validateGenerationForm()) {
      return;
    }
    setIsGenerating(true);
    setGenAction(dryRun ? "preview" : "generate");
    try {
      const result = await generatePlanning({
        equipe_ids: genEquipeIds,
        date_debut: genDateDebut,
        date_fin: genDateFin,
        jours_feries_mode: genJoursFeriesMode,
        dry_run: dryRun,
      });
      setGenResult(result);
    } catch (err) {
      setGenError(
        getErrorMessage(
          err,
          dryRun
            ? "Impossible de lancer l'aperçu du planning."
            : "Impossible de générer le planning.",
        ),
      );
    } finally {
      setIsGenerating(false);
      setGenAction(null);
    }
  };

  const currentRegenSignature = `${[...regenEquipeIds].sort((a, b) => a - b).join(",")}|${regenDateDebut}|${regenDateFin}|${regenConserverModifs}|${regenJoursFeriesMode}`;
  const isRegenPreviewValid =
    regenPreviewSignature !== null && regenPreviewSignature === currentRegenSignature;

  const invalidateRegenPreview = () => {
    setRegenPreviewSignature(null);
    setRegenResult(null);
    setRegenError(null);
  };

  const validateRegenerationForm = (): boolean => {
    if (regenEquipeIds.length === 0) {
      setRegenError("Veuillez sélectionner au moins une équipe.");
      return false;
    }
    if (!regenDateDebut) {
      setRegenError("La date « À partir du » est obligatoire.");
      return false;
    }
    if (regenDateFin && regenDateFin < regenDateDebut) {
      setRegenError(
        "La date « Jusqu'au » doit être postérieure ou égale à la date « À partir du ».",
      );
      return false;
    }
    return true;
  };

  const handleRunRegeneration = async (dryRun: boolean) => {
    setRegenError(null);
    if (!validateRegenerationForm()) {
      return;
    }
    if (!dryRun && !isRegenPreviewValid) {
      return;
    }
    setIsRegenerating(true);
    setRegenAction(dryRun ? "preview" : "apply");
    try {
      const result = await regeneratePlanning({
        equipe_ids: regenEquipeIds,
        date_debut: regenDateDebut,
        date_fin: regenDateFin || null,
        conserver_modifications: regenConserverModifs,
        jours_feries_mode: regenJoursFeriesMode,
        dry_run: dryRun,
      });
      setRegenResult(result);
      if (dryRun) {
        setRegenPreviewSignature(currentRegenSignature);
      } else {
        setRegenPreviewSignature(null);
      }
    } catch (err) {
      if (dryRun) {
        setRegenPreviewSignature(null);
      }
      setRegenError(
        getErrorMessage(
          err,
          dryRun
            ? "Impossible de lancer l'aperçu d'impact."
            : "Impossible d'appliquer la régénération du planning.",
        ),
      );
    } finally {
      setIsRegenerating(false);
      setRegenAction(null);
    }
  };

  const currentClearSignature = `${[...clearEquipeIds].sort((a, b) => a - b).join(",")}|${clearDateDebut}|${clearDateFin}|${clearConserverModifs}`;
  const isClearPreviewValid =
    clearPreviewSignature !== null && clearPreviewSignature === currentClearSignature;

  const invalidateClearPreview = () => {
    setClearPreviewSignature(null);
    setClearResult(null);
    setClearError(null);
  };

  const validateClearForm = (): boolean => {
    if (clearEquipeIds.length === 0) {
      setClearError("Veuillez sélectionner au moins une équipe.");
      return false;
    }
    if (!clearDateDebut || !clearDateFin) {
      setClearError("Les dates de début et de fin sont obligatoires.");
      return false;
    }
    if (clearDateFin < clearDateDebut) {
      setClearError(
        "La date de fin doit être postérieure ou égale à la date de début.",
      );
      return false;
    }
    return true;
  };

  const handleRunClear = async (dryRun: boolean) => {
    setClearError(null);
    if (!validateClearForm()) {
      return;
    }
    if (!dryRun && !isClearPreviewValid) {
      return;
    }
    setIsClearing(true);
    setClearAction(dryRun ? "preview" : "apply");
    try {
      const result = await clearPlanning({
        equipe_ids: clearEquipeIds,
        date_debut: clearDateDebut,
        date_fin: clearDateFin,
        conserver_modifications: clearConserverModifs,
        dry_run: dryRun,
      });
      setClearResult(result);
      if (dryRun) {
        setClearPreviewSignature(currentClearSignature);
      } else {
        setClearPreviewSignature(null);
      }
    } catch (err) {
      if (dryRun) {
        setClearPreviewSignature(null);
      }
      setClearError(
        getErrorMessage(
          err,
          dryRun
            ? "Impossible de lancer l'aperçu avant effacement."
            : "Impossible d'effacer le planning.",
        ),
      );
    } finally {
      setIsClearing(false);
      setClearAction(null);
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

        {activeTab !== "generation" && (
          <button
            type="button"
            onClick={handlePrimaryCreateClick}
            className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>{activeTabDef.createLabel}</span>
          </button>
        )}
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
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={isActive}
                aria-controls={`panel-${tab.id}`}
                onClick={() => {
                  setActiveTab(tab.id);
                  if (tab.id === "generation") {
                    void loadReferences();
                  }
                }}
                className={`inline-flex h-10 items-center gap-2 border-b-2 px-4 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-inset ${
                  isActive
                    ? "border-blue-600 text-blue-700"
                    : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900"
                }`}
              >
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Barre de filtres commune (masquée sur l'onglet Génération) */}
      {activeTab !== "generation" && (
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
                {filteredEquipes.map((team) => {
                  const serviceId = deptToServiceMap.get(team.departement_id);
                  const serviceNom =
                    serviceId !== undefined ? serviceNameMap.get(serviceId) : undefined;
                  const label =
                    !serviceFilter && services.length > 1 && serviceNom
                      ? `${team.nom} — ${serviceNom}`
                      : team.nom;
                  return (
                    <option key={team.id} value={team.id}>
                      {label}
                    </option>
                  );
                })}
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
      )}

      {/* Erreur de référentiels */}
      {refError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
          <span>{refError}</span>
        </div>
      )}

      {/* Erreur de chargement */}
      {activeTab !== "generation" && loadError && (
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

      {/* Onglet 3 : Génération planning (Bloc 3.2) */}
      {activeTab === "generation" && (
        <div
          role="tabpanel"
          id="panel-generation"
          aria-labelledby="tab-generation"
          className="space-y-6"
        >
          <div className="rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs text-blue-900 space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-blue-950">
              <Info className="h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" />
              <span>Quelle action choisir ?</span>
            </div>
            <ul className="list-disc space-y-1 pl-6 text-blue-900">
              <li>
                <strong>Génération</strong> : initialise une période vierge en ajoutant
                uniquement les créneaux manquants (ne modifie ni ne supprime jamais
                l&apos;existant).
              </li>
              <li>
                <strong>Régénération</strong> : resynchronise une période existante avec
                les affectations et roulements actuels (crée, met à jour et supprime les
                créneaux auto-générés). Lorsqu&apos;un agent change d&apos;équipe,
                sélectionnez <strong>l&apos;ancienne et la nouvelle équipe ensemble</strong>.
              </li>
              <li>
                <strong>Effacement</strong> : supprime les créneaux d&apos;une ou plusieurs
                équipes entre deux dates (avec aperçu préalable obligatoire et option de
                conservation des modifications manuelles).
              </li>
            </ul>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
                <CalendarClock className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Générer le planning d&apos;une ou plusieurs équipes
                </h2>
                <p className="mt-0.5 text-sm text-slate-600">
                  Ajoute uniquement les créneaux manquants à partir des affectations et
                  plans de roulement actifs, sans modifier ni supprimer les créneaux déjà
                  présents.
                </p>
              </div>
            </div>

            {genError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{genError}</span>
              </div>
            )}

            <TeamMultiSelect
              idPrefix="gen-equipes"
              equipes={equipes}
              departements={departements}
              services={services}
              selectedIds={genEquipeIds}
              onChange={(ids) => {
                setGenEquipeIds(ids);
                setGenError(null);
              }}
              disabled={isGenerating}
            />

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="gen-date-debut"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Date début
                </label>
                <input
                  id="gen-date-debut"
                  type="date"
                  required
                  value={genDateDebut}
                  onChange={(e) => {
                    setGenDateDebut(e.target.value);
                    setGenError(null);
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="gen-date-fin"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Date fin
                </label>
                <input
                  id="gen-date-fin"
                  type="date"
                  required
                  value={genDateFin}
                  onChange={(e) => {
                    setGenDateFin(e.target.value);
                    setGenError(null);
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="gen-jours-feries"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Jours fériés
                </label>
                <select
                  id="gen-jours-feries"
                  value={genJoursFeriesMode}
                  onChange={(e) =>
                    setGenJoursFeriesMode(e.target.value as JoursFeriesMode)
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="poste">Postes avec jours fériés activés (recommandé)</option>
                  <option value="tous">Tous (globaux + service)</option>
                  <option value="aucun">Aucun remplacement</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={isGenerating}
                onClick={() => {
                  void handleRunGeneration(true);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isGenerating && genAction === "preview" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Aperçu</span>
              </button>

              <button
                type="button"
                disabled={isGenerating}
                onClick={() => {
                  void handleRunGeneration(false);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isGenerating && genAction === "generate" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Play className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Générer le planning</span>
              </button>
            </div>
          </div>

          {/* Carte résultat */}
          {genResult && (
            <div
              aria-label="Résultat de la génération"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                      genResult.dry_run
                        ? "border-amber-200 bg-amber-50 text-amber-800"
                        : "border-emerald-200 bg-emerald-50 text-emerald-700"
                    }`}
                  >
                    {genResult.dry_run
                      ? "Aperçu (aucune écriture)"
                      : "Génération effectuée"}
                  </span>
                  <span className="text-xs text-slate-500">
                    {formatDate(genResult.date_debut)} →{" "}
                    {formatDate(genResult.date_fin)}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="text-xs font-medium text-slate-500">
                    Créneaux générés
                  </div>
                  <div className="mt-1 text-2xl font-bold text-slate-900">
                    {genResult.generated}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="text-xs font-medium text-slate-500">
                    Jours fériés appliqués
                  </div>
                  <div className="mt-1 text-2xl font-bold text-blue-700">
                    {genResult.holidays_applied}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="text-xs font-medium text-slate-500">
                    Déjà existants ignorés
                  </div>
                  <div className="mt-1 text-2xl font-bold text-slate-700">
                    {genResult.skipped_existing}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="text-xs font-medium text-slate-500">Conflits</div>
                  <div
                    className={`mt-1 text-2xl font-bold ${
                      genResult.conflicts.length > 0
                        ? "text-amber-700"
                        : "text-emerald-700"
                    }`}
                  >
                    {genResult.conflicts.length}
                  </div>
                </div>
              </div>

              {genResult.per_team.length > 1 && (
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Équipe</th>
                        <th className="px-3 py-2 text-right">Générés</th>
                        <th className="px-3 py-2 text-right">Jours fériés</th>
                        <th className="px-3 py-2 text-right">Ignorés</th>
                        <th className="px-3 py-2 text-right">Conflits</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {genResult.per_team.map((teamSummary) => (
                        <tr key={teamSummary.equipe_id}>
                          <td className="px-3 py-2 font-medium text-slate-900">
                            {teamSummary.equipe_nom}
                          </td>
                          <td className="px-3 py-2 text-right text-slate-700">
                            {teamSummary.generated}
                          </td>
                          <td className="px-3 py-2 text-right text-blue-700">
                            {teamSummary.holidays_applied}
                          </td>
                          <td className="px-3 py-2 text-right text-slate-600">
                            {teamSummary.skipped_existing}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-medium ${
                              teamSummary.conflicts_count > 0
                                ? "text-amber-700"
                                : "text-emerald-700"
                            }`}
                          >
                            {teamSummary.conflicts_count}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {genResult.conflicts.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3 space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                    Conflits détectés
                  </h3>
                  <ul className="space-y-1.5 text-xs text-amber-900">
                    {genResult.conflicts.slice(0, 20).map((conflict, index) => {
                      const conflictTeamName =
                        conflict.equipe_id != null
                          ? equipeNameMap.get(conflict.equipe_id)
                          : undefined;
                      return (
                        <li
                          key={`${conflict.code}-${conflict.date ?? "na"}-${conflict.user_id ?? "na"}-${conflict.equipe_id ?? "na"}-${index}`}
                          className="flex flex-wrap items-baseline gap-x-2"
                        >
                          <span className="font-mono font-semibold text-amber-800">
                            {conflict.code}
                          </span>
                          {conflictTeamName && (
                            <span className="font-medium text-amber-800">
                              [{conflictTeamName}]
                            </span>
                          )}
                          {conflict.date && (
                            <span className="text-amber-700">
                              {formatDate(conflict.date)}
                            </span>
                          )}
                          {conflict.demi_journee && (
                            <span className="text-amber-700">
                              ({conflict.demi_journee})
                            </span>
                          )}
                          <span>{conflict.detail}</span>
                        </li>
                      );
                    })}
                  </ul>
                  {genResult.conflicts.length > 20 && (
                    <p className="text-xs font-medium text-amber-800">
                      … et {genResult.conflicts.length - 20} autre(s) conflit(s) non
                      affiché(s).
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Régénération à partir d'une date (Bloc 3.3) */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
                <RefreshCw className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Régénération à partir d&apos;une date
                </h2>
                <p className="mt-0.5 text-sm text-slate-600">
                  Resynchronise le planning (création, mise à jour et suppression des
                  créneaux auto-générés) à partir d&apos;une date d&apos;effet. Pour
                  déplacer un agent, sélectionnez son ancienne et sa nouvelle équipe en
                  même temps.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-2.5 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-800">
              <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Les affectations antérieures à la date « À partir du » ne sont jamais
                modifiées.
              </span>
            </div>

            {regenError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{regenError}</span>
              </div>
            )}

            <TeamMultiSelect
              idPrefix="regen-equipes"
              equipes={equipes}
              departements={departements}
              services={services}
              selectedIds={regenEquipeIds}
              onChange={(ids) => {
                setRegenEquipeIds(ids);
                invalidateRegenPreview();
              }}
              disabled={isRegenerating}
            />

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="regen-date-debut"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  À partir du
                </label>
                <input
                  id="regen-date-debut"
                  type="date"
                  required
                  value={regenDateDebut}
                  onChange={(e) => {
                    setRegenDateDebut(e.target.value);
                    invalidateRegenPreview();
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="regen-date-fin"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Jusqu&apos;au (optionnel)
                </label>
                <input
                  id="regen-date-fin"
                  type="date"
                  value={regenDateFin}
                  onChange={(e) => {
                    setRegenDateFin(e.target.value);
                    invalidateRegenPreview();
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="regen-jours-feries"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Jours fériés
                </label>
                <select
                  id="regen-jours-feries"
                  value={regenJoursFeriesMode}
                  onChange={(e) => {
                    setRegenJoursFeriesMode(e.target.value as JoursFeriesMode);
                    invalidateRegenPreview();
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="poste">Postes avec jours fériés activés (recommandé)</option>
                  <option value="tous">Tous (globaux + service)</option>
                  <option value="aucun">Aucun remplacement</option>
                </select>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <input
                id="regen-conserver-modifications"
                type="checkbox"
                checked={regenConserverModifs}
                onChange={(e) => {
                  setRegenConserverModifs(e.target.checked);
                  invalidateRegenPreview();
                }}
                className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-2 focus:ring-blue-600"
              />
              <label
                htmlFor="regen-conserver-modifications"
                className="text-sm font-medium text-slate-700"
              >
                Conserver les modifications manuelles
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={isRegenerating}
                onClick={() => {
                  void handleRunRegeneration(true);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isRegenerating && regenAction === "preview" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Aperçu de l&apos;impact</span>
              </button>

              <button
                type="button"
                disabled={isRegenerating || !isRegenPreviewValid}
                onClick={() => {
                  void handleRunRegeneration(false);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 text-sm font-semibold text-white shadow-sm hover:bg-amber-700 focus:outline-none focus:ring-2 focus:ring-amber-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isRegenerating && regenAction === "apply" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Appliquer la régénération</span>
              </button>
              {!isRegenPreviewValid && (
                <span className="text-xs text-slate-500">
                  Lancez d&apos;abord « Aperçu de l&apos;impact » pour activer
                  l&apos;application.
                </span>
              )}
            </div>

            {regenResult && (
              <div
                aria-label="Résultat de la régénération"
                className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                        regenResult.dry_run
                          ? "border-amber-200 bg-amber-50 text-amber-800"
                          : "border-emerald-200 bg-emerald-50 text-emerald-700"
                      }`}
                    >
                      {regenResult.dry_run
                        ? "Aperçu de l'impact (aucune écriture)"
                        : "Régénération appliquée"}
                    </span>
                    <span className="text-xs text-slate-600">
                      {formatDate(regenResult.date_debut)} →{" "}
                      {formatDate(regenResult.date_fin)}
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">À créer</div>
                    <div className="mt-1 text-2xl font-bold text-emerald-700">
                      {regenResult.to_create}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      À mettre à jour
                    </div>
                    <div className="mt-1 text-2xl font-bold text-blue-700">
                      {regenResult.to_update}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      À supprimer
                    </div>
                    <div className="mt-1 text-2xl font-bold text-red-700">
                      {regenResult.to_delete}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      Modifications manuelles préservées
                    </div>
                    <div className="mt-1 text-2xl font-bold text-slate-700">
                      {regenResult.preserved}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      Jours fériés
                    </div>
                    <div className="mt-1 text-2xl font-bold text-blue-700">
                      {regenResult.holidays_applied}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">Conflits</div>
                    <div
                      className={`mt-1 text-2xl font-bold ${
                        regenResult.conflicts.length > 0
                          ? "text-amber-700"
                          : "text-emerald-700"
                      }`}
                    >
                      {regenResult.conflicts.length}
                    </div>
                  </div>
                </div>

                {regenResult.per_team.length > 1 && (
                  <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Équipe</th>
                          <th className="px-3 py-2 text-right">À créer</th>
                          <th className="px-3 py-2 text-right">À maj</th>
                          <th className="px-3 py-2 text-right">À suppr.</th>
                          <th className="px-3 py-2 text-right">Préservés</th>
                          <th className="px-3 py-2 text-right">Jours fériés</th>
                          <th className="px-3 py-2 text-right">Conflits</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {regenResult.per_team.map((teamSummary) => (
                          <tr key={teamSummary.equipe_id}>
                            <td className="px-3 py-2 font-medium text-slate-900">
                              {teamSummary.equipe_nom}
                            </td>
                            <td className="px-3 py-2 text-right text-emerald-700">
                              {teamSummary.to_create}
                            </td>
                            <td className="px-3 py-2 text-right text-blue-700">
                              {teamSummary.to_update}
                            </td>
                            <td className="px-3 py-2 text-right text-red-700">
                              {teamSummary.to_delete}
                            </td>
                            <td className="px-3 py-2 text-right text-slate-600">
                              {teamSummary.preserved}
                            </td>
                            <td className="px-3 py-2 text-right text-blue-700">
                              {teamSummary.holidays_applied}
                            </td>
                            <td
                              className={`px-3 py-2 text-right font-medium ${
                                teamSummary.conflicts_count > 0
                                  ? "text-amber-700"
                                  : "text-emerald-700"
                              }`}
                            >
                              {teamSummary.conflicts_count}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {regenResult.conflicts.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3 space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                      Conflits détectés
                    </h3>
                    <ul className="space-y-1.5 text-xs text-amber-900">
                      {regenResult.conflicts.slice(0, 20).map((conflict, index) => {
                        const conflictTeamName =
                          conflict.equipe_id != null
                            ? equipeNameMap.get(conflict.equipe_id)
                            : undefined;
                        return (
                          <li
                            key={`${conflict.code}-${conflict.date ?? "na"}-${conflict.user_id ?? "na"}-${conflict.equipe_id ?? "na"}-${index}`}
                            className="flex flex-wrap items-baseline gap-x-2"
                          >
                            <span className="font-mono font-semibold text-amber-800">
                              {conflict.code}
                            </span>
                            {conflictTeamName && (
                              <span className="font-medium text-amber-800">
                                [{conflictTeamName}]
                              </span>
                            )}
                            {conflict.date && (
                              <span className="text-amber-700">
                                {formatDate(conflict.date)}
                              </span>
                            )}
                            {conflict.demi_journee && (
                              <span className="text-amber-700">
                                ({conflict.demi_journee})
                              </span>
                            )}
                            <span>{conflict.detail}</span>
                          </li>
                        );
                      })}
                    </ul>
                    {regenResult.conflicts.length > 20 && (
                      <p className="text-xs font-medium text-amber-800">
                        … et {regenResult.conflicts.length - 20} autre(s) conflit(s) non
                        affiché(s).
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Effacement du planning sur une période */}
          <div className="rounded-xl border border-red-200/80 bg-white p-5 shadow-sm space-y-5">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-red-50 text-red-700">
                <Trash2 className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Effacer le planning sur une période
                </h2>
                <p className="mt-0.5 text-sm text-slate-600">
                  Supprime les créneaux d&apos;une ou plusieurs équipes entre deux dates
                  (aperçu préalable obligatoire).
                </p>
              </div>
            </div>

            {clearError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{clearError}</span>
              </div>
            )}

            <TeamMultiSelect
              idPrefix="clear-equipes"
              equipes={equipes}
              departements={departements}
              services={services}
              selectedIds={clearEquipeIds}
              onChange={(ids) => {
                setClearEquipeIds(ids);
                invalidateClearPreview();
              }}
              disabled={isClearing}
            />

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="clear-date-debut"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Effacer du
                </label>
                <input
                  id="clear-date-debut"
                  type="date"
                  required
                  value={clearDateDebut}
                  onChange={(e) => {
                    setClearDateDebut(e.target.value);
                    invalidateClearPreview();
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="clear-date-fin"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Effacer au
                </label>
                <input
                  id="clear-date-fin"
                  type="date"
                  required
                  value={clearDateFin}
                  onChange={(e) => {
                    setClearDateFin(e.target.value);
                    invalidateClearPreview();
                  }}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <input
                id="clear-conserver-modifications"
                type="checkbox"
                checked={clearConserverModifs}
                onChange={(e) => {
                  setClearConserverModifs(e.target.checked);
                  invalidateClearPreview();
                }}
                className="h-4 w-4 rounded border-slate-300 text-red-600 focus:ring-2 focus:ring-red-600"
              />
              <label
                htmlFor="clear-conserver-modifications"
                className="text-sm font-medium text-slate-700"
              >
                Conserver les modifications manuelles lors de l&apos;effacement
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={isClearing}
                onClick={() => {
                  void handleRunClear(true);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-red-600 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isClearing && clearAction === "preview" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Aperçu avant effacement</span>
              </button>

              <button
                type="button"
                disabled={isClearing || !isClearPreviewValid}
                onClick={() => {
                  void handleRunClear(false);
                }}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-red-600 px-4 text-sm font-semibold text-white shadow-sm hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isClearing && clearAction === "apply" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Effacer le planning</span>
              </button>
              {!isClearPreviewValid && (
                <span className="text-xs text-slate-500">
                  Lancez d&apos;abord « Aperçu avant effacement » pour activer la
                  suppression.
                </span>
              )}
            </div>

            {clearResult && (
              <div
                aria-label="Résultat de l'effacement"
                className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-4"
              >
                <div className="flex flex-wrap items-center gap-2.5">
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                      clearResult.dry_run
                        ? "border-amber-200 bg-amber-50 text-amber-800"
                        : "border-red-200 bg-red-50 text-red-700"
                    }`}
                  >
                    {clearResult.dry_run
                      ? "Aperçu avant effacement (aucune suppression)"
                      : "Effacement effectué"}
                  </span>
                  <span className="text-xs text-slate-600">
                    {formatDate(clearResult.date_debut)} →{" "}
                    {formatDate(clearResult.date_fin)}
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      {clearResult.dry_run
                        ? "Créneaux à supprimer"
                        : "Créneaux supprimés"}
                    </div>
                    <div className="mt-1 text-2xl font-bold text-red-700">
                      {clearResult.deleted}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-3">
                    <div className="text-xs font-medium text-slate-500">
                      Modifications manuelles préservées
                    </div>
                    <div className="mt-1 text-2xl font-bold text-slate-700">
                      {clearResult.preserved}
                    </div>
                  </div>
                </div>

                {clearResult.per_team.length > 1 && (
                  <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Équipe</th>
                          <th className="px-3 py-2 text-right">
                            {clearResult.dry_run ? "À suppr." : "Supprimés"}
                          </th>
                          <th className="px-3 py-2 text-right">Préservés</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {clearResult.per_team.map((teamSummary) => (
                          <tr key={teamSummary.equipe_id}>
                            <td className="px-3 py-2 font-medium text-slate-900">
                              {teamSummary.equipe_nom}
                            </td>
                            <td className="px-3 py-2 text-right text-red-700">
                              {teamSummary.deleted}
                            </td>
                            <td className="px-3 py-2 text-right text-slate-600">
                              {teamSummary.preserved}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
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
                <span className="font-medium text-slate-500">Service : </span>
                <span className="text-slate-900">{editingAgentItem.service_nom}</span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Équipe : </span>
                <span className="text-slate-900">
                  {editingAgentItem.departement_nom} · {editingAgentItem.equipe_nom}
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
                  htmlFor="agent-affectation-service"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Service
                </label>
                <select
                  id="agent-affectation-service"
                  required
                  value={agentForm.service_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({
                      ...prev,
                      service_id: e.target.value,
                      equipe_id: "",
                      equipe_poste_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Sélectionner un service</option>
                  {services.map((service) => (
                    <option key={service.id} value={service.id}>
                      {service.nom}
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
                  disabled={!agentForm.service_id}
                  value={agentForm.equipe_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({
                      ...prev,
                      equipe_id: e.target.value,
                      equipe_poste_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
                >
                  <option value="">
                    {!agentForm.service_id
                      ? "Sélectionnez d'abord un service"
                      : agentModalEquipes.length === 0
                        ? "Aucune équipe pour ce service"
                        : "Sélectionner une équipe"}
                  </option>
                  {agentModalEquipes.map((team) => (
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
                  value={agentForm.equipe_poste_id}
                  onChange={(e) =>
                    setAgentForm((prev) => ({
                      ...prev,
                      equipe_poste_id: e.target.value,
                    }))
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
                    <option key={poste.id} value={poste.id}>
                      {agentPosteLabels.get(poste.id) ?? poste.nom}
                    </option>
                  ))}
                </select>
              </div>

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
                  {groupedAgentsForModal.vacantAgents.map((agent) => (
                    <option key={agent.id} value={agent.id}>
                      Poste Vacant (spécial — multi-postes)
                    </option>
                  ))}
                  {groupedAgentsForModal.shouldGroup ? (
                    <>
                      {groupedAgentsForModal.inService.length > 0 && (
                        <optgroup label="Agents du service">
                          {groupedAgentsForModal.inService.map((agent) => (
                            <option key={agent.id} value={agent.id}>
                              {agent.matricule} — {agent.prenom} {agent.nom}
                            </option>
                          ))}
                        </optgroup>
                      )}
                      <optgroup label="Autres services / sans service">
                        {groupedAgentsForModal.otherServices.map((agent) => (
                          <option key={agent.id} value={agent.id}>
                            {agent.matricule} — {agent.prenom} {agent.nom}
                          </option>
                        ))}
                      </optgroup>
                    </>
                  ) : (
                    groupedAgentsForModal.inService.map((agent) => (
                      <option key={agent.id} value={agent.id}>
                        {agent.matricule} — {agent.prenom} {agent.nom}
                      </option>
                    ))
                  )}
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
                <span className="font-medium text-slate-500">Service : </span>
                <span className="text-slate-900">{editingPlanItem.service_nom}</span>
              </div>
              <div>
                <span className="font-medium text-slate-500">Équipe : </span>
                <span className="text-slate-900">
                  {editingPlanItem.departement_nom} · {editingPlanItem.equipe_nom}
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
                  htmlFor="plan-affectation-service"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Service
                </label>
                <select
                  id="plan-affectation-service"
                  required
                  value={planForm.service_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({
                      ...prev,
                      service_id: e.target.value,
                      equipe_id: "",
                      equipe_poste_id: "",
                      plan_roulement_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">Sélectionner un service</option>
                  {services.map((service) => (
                    <option key={service.id} value={service.id}>
                      {service.nom}
                    </option>
                  ))}
                </select>
              </div>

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
                  disabled={!planForm.service_id}
                  value={planForm.equipe_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({
                      ...prev,
                      equipe_id: e.target.value,
                      equipe_poste_id: "",
                    }))
                  }
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
                >
                  <option value="">
                    {!planForm.service_id
                      ? "Sélectionnez d'abord un service"
                      : planModalEquipes.length === 0
                        ? "Aucune équipe pour ce service"
                        : "Sélectionner une équipe"}
                  </option>
                  {planModalEquipes.map((team) => (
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
                  value={planForm.equipe_poste_id}
                  onChange={(e) =>
                    setPlanForm((prev) => ({
                      ...prev,
                      equipe_poste_id: e.target.value,
                    }))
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
                    <option key={poste.id} value={poste.id}>
                      {planPosteLabels.get(poste.id) ?? poste.nom}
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
                  disabled={!planForm.service_id}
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
                    {!planForm.service_id
                      ? "Sélectionnez d'abord un service"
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
