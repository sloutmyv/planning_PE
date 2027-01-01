import { Fragment, useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Loader2,
  Plus,
  Search,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ColorPickerField from "../../components/admin/ColorPickerField";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  assignAgentToTeamPoste,
  assignPlanToTeamPoste,
  attachPosteToTeam,
  createEquipe,
  deleteEquipe,
  detachEquipeLinks,
  detachPosteFromTeam,
  extractDeletionBlockContext,
  fetchAllPages,
  getTeamComposition,
  listAgents,
  listDepartements,
  listEquipes,
  listPlansRoulement,
  listPostes,
  listTeamManagers,
  removeAgentAssignment,
  removePlanAssignment,
  updateAgentAssignment,
  updateEquipe,
  updatePlanAssignment,
  updateTeamPoste,
  type Agent,
  type DeletionBlockContext,
  type Departement,
  type ManagerOption,
  type PlanRoulement,
  type Poste,
  type Team,
  type TeamComposition,
  type TeamCompositionPoste,
  type TeamPayload,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

interface TeamFormState {
  nom: string;
  description: string;
  departement_id: string;
  manager_ids: number[];
  effectif_cible: string;
  ordre: string;
  couleur: string | null;
}

const INITIAL_FORM_STATE: TeamFormState = {
  nom: "",
  description: "",
  departement_id: "",
  manager_ids: [],
  effectif_cible: "",
  ordre: "10",
  couleur: null,
};

function getTodayIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

interface AssignmentStatusBadge {
  label: string;
  className: string;
}

function getAssignmentStatusBadge(
  item: { active: boolean; date_debut: string; date_fin: string | null },
  today: string,
): AssignmentStatusBadge | null {
  if (item.active && !item.date_fin) {
    return {
      label: "En cours",
      className: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
    };
  }
  if (item.active && item.date_fin === today) {
    return {
      label: "Se termine aujourd'hui",
      className: "bg-amber-50 text-amber-800 ring-amber-600/20",
    };
  }
  if (item.active && item.date_fin && item.date_fin > today) {
    return {
      label: `Jusqu'au ${item.date_fin}`,
      className: "bg-slate-100 text-slate-700 ring-slate-500/20",
    };
  }
  if (!item.active && item.date_debut > today) {
    return {
      label: "À venir",
      className: "bg-blue-50 text-blue-700 ring-blue-600/20",
    };
  }
  return null;
}

interface InlineEditAssignmentState {
  affectation_id: number;
  date_debut: string;
  date_fin: string;
}

interface TeamDetailCacheEntry {
  loading: boolean;
  error: string | null;
  data: TeamComposition | null;
}

function getNextOrdre(items: ReadonlyArray<{ ordre: number }>): number {
  if (items.length === 0) {
    return 10;
  }
  const maxOrdre = items.reduce((max, item) => (item.ordre > max ? item.ordre : max), 0);
  return maxOrdre + 10;
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

interface AssignFormState {
  user_id: string;
  date_debut: string;
  date_fin: string;
}

interface PlanAssignFormState {
  plan_roulement_id: string;
  date_debut: string;
  date_fin: string;
}

export default function EquipesPage() {
  const [equipes, setEquipes] = useState<Team[]>([]);
  const [allEquipes, setAllEquipes] = useState<Team[]>([]);
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [deptsLoaded, setDeptsLoaded] = useState(false);
  const [managers, setManagers] = useState<ManagerOption[]>([]);
  const [fallbackManagersById, setFallbackManagersById] = useState<Record<number, ManagerOption>>(
    {},
  );
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [departementFilter, setDepartementFilter] = useState<string>("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refError, setRefError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingTeam, setEditingTeam] = useState<Team | null>(null);
  const [form, setForm] = useState<TeamFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingTeam, setDeletingTeam] = useState<Team | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Composition modal state
  const [compositionTeam, setCompositionTeam] = useState<Team | null>(null);
  const [composition, setComposition] = useState<TeamComposition | null>(null);
  const [compositionLoading, setCompositionLoading] = useState(false);
  const [compositionError, setCompositionError] = useState<string | null>(null);
  const [compositionBusy, setCompositionBusy] = useState(false);
  const [allPostes, setAllPostes] = useState<Poste[]>([]);
  const [allAgents, setAllAgents] = useState<Agent[]>([]);
  const [allPlans, setAllPlans] = useState<PlanRoulement[]>([]);
  const [selectedPosteId, setSelectedPosteId] = useState("");
  const [newPosteOrdre, setNewPosteOrdre] = useState("10");
  const [newPosteAppliquerJf, setNewPosteAppliquerJf] = useState(false);
  const [posteOrdreInputs, setPosteOrdreInputs] = useState<Record<number, string>>({});
  const [assignForms, setAssignForms] = useState<Record<number, AssignFormState>>({});
  const [planForms, setPlanForms] = useState<Record<number, PlanAssignFormState>>({});
  const [togglingJfByEpId, setTogglingJfByEpId] = useState<Record<number, boolean>>({});
  const [jfNoticeByEpId, setJfNoticeByEpId] = useState<Record<number, string>>({});
  const [editingAgentAssignment, setEditingAgentAssignment] =
    useState<InlineEditAssignmentState | null>(null);
  const [editingPlanAssignment, setEditingPlanAssignment] =
    useState<InlineEditAssignmentState | null>(null);
  const [expandedPosteIds, setExpandedPosteIds] = useState<Record<number, boolean>>({});

  // Expanded rows cache
  const [expandedTeamIds, setExpandedTeamIds] = useState<Set<number>>(() => new Set());
  const [teamDetailsCache, setTeamDetailsCache] = useState<Record<number, TeamDetailCacheEntry>>(
    {},
  );

  const loadAllEquipes = useCallback(async () => {
    try {
      const items = await fetchAllPages(
        (pageNum, pageSize) => listEquipes({ page: pageNum, page_size: pageSize }),
        200,
      );
      setAllEquipes(items);
    } catch {
      // Utilisé uniquement pour la réaffectation lors d'une suppression bloquée
    }
  }, []);

  const loadReferences = useCallback(async () => {
    const [deptRes, managerRes] = await Promise.allSettled([
      fetchAllPages(
        (pageNum, pageSize) => listDepartements({ page: pageNum, page_size: pageSize }),
        200,
      ),
      listTeamManagers(),
    ]);
    const failures: string[] = [];
    if (deptRes.status === "fulfilled") {
      setDepartements(deptRes.value);
    } else {
      failures.push("départements");
    }
    if (managerRes.status === "fulfilled") {
      setManagers(managerRes.value);
    } else {
      failures.push("managers");
    }
    setRefError(
      failures.length > 0
        ? `Impossible de charger les référentiels : ${failures.join(", ")}.`
        : null,
    );
    setDeptsLoaded(true);
  }, []);

  useEffect(() => {
    void loadReferences();
    void loadAllEquipes();
  }, [loadReferences, loadAllEquipes]);

  const fetchEquipes = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listEquipes({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        departement_id: departementFilter ? Number(departementFilter) : undefined,
      });
      setEquipes(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des équipes."));
    } finally {
      setLoading(false);
    }
  }, [page, search, departementFilter]);

  useEffect(() => {
    void fetchEquipes();
  }, [fetchEquipes]);

  const departementsById = useMemo(() => {
    const map = new Map<number, Departement>();
    for (const dept of departements) {
      map.set(dept.id, dept);
    }
    return map;
  }, [departements]);

  const missingDeptPrerequisite = deptsLoaded && !refError && departements.length === 0;

  const reassignOptions = useMemo(() => {
    if (!deletingTeam) {
      return [];
    }
    const source = allEquipes.length > 0 ? allEquipes : equipes;
    return source
      .filter((item) => item.id !== deletingTeam.id)
      .map((item) => ({ id: item.id, label: item.nom }));
  }, [allEquipes, equipes, deletingTeam]);

  const availablePostesToAttach = allPostes;

  const sortedCompositionPostes = useMemo(() => {
    if (!composition) {
      return [];
    }
    return [...composition.postes].sort((a, b) => a.ordre - b.ordre || a.id - b.id);
  }, [composition]);

  const posteInstanceLabels = useMemo(() => {
    const counts = new Map<number, number>();
    for (const poste of sortedCompositionPostes) {
      counts.set(poste.poste_id, (counts.get(poste.poste_id) ?? 0) + 1);
    }
    const seen = new Map<number, number>();
    const labels = new Map<number, string>();
    for (const poste of sortedCompositionPostes) {
      const totalForPoste = counts.get(poste.poste_id) ?? 1;
      if (totalForPoste > 1) {
        const idx = (seen.get(poste.poste_id) ?? 0) + 1;
        seen.set(poste.poste_id, idx);
        labels.set(poste.id, `${poste.nom} #${idx}`);
      } else {
        labels.set(poste.id, poste.nom);
      }
    }
    return labels;
  }, [sortedCompositionPostes]);

  const getPosteDisplayLabel = (poste: TeamCompositionPoste): string =>
    posteInstanceLabels.get(poste.id) ?? poste.nom;

  const syncPosteOrderState = useCallback((comp: TeamComposition) => {
    const ordreMap: Record<number, string> = {};
    for (const poste of comp.postes) {
      ordreMap[poste.id] = String(poste.ordre);
    }
    setPosteOrdreInputs(ordreMap);
    setNewPosteOrdre(String(getNextOrdre(comp.postes)));
  }, []);

  const loadCompositionData = useCallback(
    async (team: Team) => {
      setCompositionLoading(true);
      setCompositionError(null);
      const teamServiceId =
        team.service_id ?? departementsById.get(team.departement_id)?.service_id ?? undefined;
      try {
        const [comp, postesRes, agentsRes, plansRes] = await Promise.allSettled([
          getTeamComposition(team.id),
          fetchAllPages(
            (pageNum, pageSize) => listPostes({ page: pageNum, page_size: pageSize }),
            200,
          ),
          fetchAllPages(
            (pageNum, pageSize) => listAgents({ page: pageNum, page_size: pageSize }),
            200,
          ),
          fetchAllPages(
            (pageNum, pageSize) =>
              listPlansRoulement({
                service_id: teamServiceId,
                page: pageNum,
                page_size: pageSize,
              }),
            200,
          ),
        ]);
        if (comp.status === "rejected") {
          throw comp.reason;
        }
        setComposition(comp.value);
        syncPosteOrderState(comp.value);
        const failures: string[] = [];
        if (postesRes.status === "fulfilled") {
          setAllPostes(postesRes.value);
        } else {
          failures.push("postes");
        }
        if (agentsRes.status === "fulfilled") {
          setAllAgents(agentsRes.value);
        } else {
          failures.push("agents");
        }
        if (plansRes.status === "fulfilled") {
          setAllPlans(plansRes.value);
        } else {
          failures.push("plans de roulement");
        }
        if (failures.length > 0) {
          setCompositionError(
            `Certaines listes n'ont pas pu être actualisées : ${failures.join(", ")}.`,
          );
        }
      } catch (err) {
        setCompositionError(
          getErrorMessage(err, "Impossible de charger la composition de l'équipe."),
        );
      } finally {
        setCompositionLoading(false);
      }
    },
    [departementsById, syncPosteOrderState],
  );

  const toggleTeamExpand = useCallback(
    async (teamId: number) => {
      const willExpand = !expandedTeamIds.has(teamId);
      setExpandedTeamIds((prev) => {
        const next = new Set(prev);
        if (next.has(teamId)) {
          next.delete(teamId);
        } else {
          next.add(teamId);
        }
        return next;
      });

      if (!willExpand) {
        return;
      }

      const existing = teamDetailsCache[teamId];
      if (existing && (existing.data || existing.loading)) {
        return;
      }

      setTeamDetailsCache((prev) => ({
        ...prev,
        [teamId]: { loading: true, error: null, data: null },
      }));
      try {
        const data = await getTeamComposition(teamId);
        setTeamDetailsCache((prev) => ({
          ...prev,
          [teamId]: { loading: false, error: null, data },
        }));
      } catch (err) {
        setTeamDetailsCache((prev) => ({
          ...prev,
          [teamId]: {
            loading: false,
            error: getErrorMessage(err, "Impossible de charger le détail de l'équipe."),
            data: null,
          },
        }));
      }
    },
    [expandedTeamIds, teamDetailsCache],
  );

  const refreshComposition = useCallback(
    async (teamId: number) => {
      try {
        const comp = await getTeamComposition(teamId);
        setComposition(comp);
        syncPosteOrderState(comp);
        setTeamDetailsCache((prev) =>
          prev[teamId] ? { ...prev, [teamId]: { loading: false, error: null, data: comp } } : prev,
        );
        await fetchEquipes();
      } catch (err) {
        setCompositionError(
          getErrorMessage(err, "Impossible d'actualiser la composition de l'équipe."),
        );
      }
    },
    [fetchEquipes, syncPosteOrderState],
  );

  const openCompositionModal = (team: Team) => {
    setCompositionTeam(team);
    setComposition(null);
    setSelectedPosteId("");
    setNewPosteOrdre("10");
    setNewPosteAppliquerJf(false);
    setPosteOrdreInputs({});
    setAssignForms({});
    setPlanForms({});
    setTogglingJfByEpId({});
    setJfNoticeByEpId({});
    setEditingAgentAssignment(null);
    setEditingPlanAssignment(null);
    setExpandedPosteIds({});
    void loadCompositionData(team);
  };

  const closeCompositionModal = () => {
    if (compositionBusy) {
      return;
    }
    setCompositionTeam(null);
    setComposition(null);
    setCompositionError(null);
    setSelectedPosteId("");
    setNewPosteOrdre("10");
    setNewPosteAppliquerJf(false);
    setPosteOrdreInputs({});
    setAssignForms({});
    setPlanForms({});
    setTogglingJfByEpId({});
    setJfNoticeByEpId({});
    setEditingAgentAssignment(null);
    setEditingPlanAssignment(null);
    setExpandedPosteIds({});
  };

  const handleAttachPoste = async () => {
    if (!compositionTeam || !selectedPosteId) {
      return;
    }
    const posteId = Number(selectedPosteId);
    const parsedOrdre = Number(newPosteOrdre);
    if (Number.isNaN(posteId)) {
      return;
    }
    if (newPosteOrdre.trim() === "" || !Number.isInteger(parsedOrdre) || parsedOrdre < 0) {
      setCompositionError("L'ordre du poste doit être un entier positif ou nul.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      const created = (await attachPosteToTeam(compositionTeam.id, {
        poste_id: posteId,
        ordre: parsedOrdre,
        appliquer_jours_feries: newPosteAppliquerJf,
      })) as { id?: number } | null;
      setSelectedPosteId("");
      setNewPosteAppliquerJf(false);
      if (created && typeof created.id === "number") {
        setExpandedPosteIds((prev) => ({ ...prev, [created.id as number]: true }));
      }
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'associer ce poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleUpdatePosteOrder = async (equipePosteId: number) => {
    if (!compositionTeam) {
      return;
    }
    const rawValue = posteOrdreInputs[equipePosteId] ?? "";
    const parsedOrdre = Number(rawValue);
    if (rawValue.trim() === "" || !Number.isInteger(parsedOrdre) || parsedOrdre < 0) {
      setCompositionError("L'ordre du poste doit être un entier positif ou nul.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updateTeamPoste(compositionTeam.id, equipePosteId, { ordre: parsedOrdre });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de modifier l'ordre du poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleToggleAppliquerJoursFeries = async (
    equipePosteId: number,
    checked: boolean,
  ) => {
    if (!compositionTeam) {
      return;
    }
    setTogglingJfByEpId((prev) => ({ ...prev, [equipePosteId]: true }));
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      const res = await updateTeamPoste(compositionTeam.id, equipePosteId, {
        appliquer_jours_feries: checked,
      });
      setJfNoticeByEpId((prev) => ({
        ...prev,
        [equipePosteId]:
          res.synced_assignments > 0
            ? `Planning mis à jour (${res.synced_assignments} créneau(x)).`
            : checked
              ? "Jours fériés activés pour ce poste."
              : "Jours fériés désactivés pour ce poste.",
      }));
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(
        getErrorMessage(err, "Impossible de mettre à jour l'option jours fériés."),
      );
    } finally {
      setTogglingJfByEpId((prev) => ({ ...prev, [equipePosteId]: false }));
      setCompositionBusy(false);
    }
  };

  const handleDetachPoste = async (equipePosteId: number) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await detachPosteFromTeam(compositionTeam.id, equipePosteId);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de retirer ce poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const getAssignForm = (equipePosteId: number): AssignFormState => {
    return (
      assignForms[equipePosteId] ?? {
        user_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      }
    );
  };

  const updateAssignForm = (equipePosteId: number, patch: Partial<AssignFormState>) => {
    setAssignForms((prev) => {
      const current = prev[equipePosteId] ?? {
        user_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      };
      return {
        ...prev,
        [equipePosteId]: { ...current, ...patch },
      };
    });
  };

  const handleAssignAgent = async (
    event: FormEvent<HTMLFormElement>,
    equipePosteId: number,
  ) => {
    event.preventDefault();
    if (!compositionTeam) {
      return;
    }
    const state = getAssignForm(equipePosteId);
    const userId = Number(state.user_id);
    if (!state.user_id || Number.isNaN(userId)) {
      setCompositionError("Veuillez sélectionner un agent.");
      return;
    }
    if (!state.date_debut) {
      setCompositionError("Veuillez renseigner une date de début.");
      return;
    }

    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await assignAgentToTeamPoste(compositionTeam.id, equipePosteId, {
        user_id: userId,
        date_debut: state.date_debut,
        date_fin: state.date_fin.trim() === "" ? null : state.date_fin.trim(),
      });
      updateAssignForm(equipePosteId, { user_id: "", date_fin: "" });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'affecter cet agent."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleSaveAgentAssignment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!compositionTeam || !editingAgentAssignment) {
      return;
    }
    if (!editingAgentAssignment.date_debut) {
      setCompositionError("Veuillez renseigner une date de début.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updateAgentAssignment(compositionTeam.id, editingAgentAssignment.affectation_id, {
        date_debut: editingAgentAssignment.date_debut,
        date_fin:
          editingAgentAssignment.date_fin.trim() === ""
            ? null
            : editingAgentAssignment.date_fin.trim(),
      });
      setEditingAgentAssignment(null);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de modifier cette affectation."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleRemoveAssignment = async (affectationId: number) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await removeAgentAssignment(compositionTeam.id, affectationId);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de détacher cet agent."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const getPlanForm = (equipePosteId: number): PlanAssignFormState => {
    return (
      planForms[equipePosteId] ?? {
        plan_roulement_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      }
    );
  };

  const updatePlanForm = (equipePosteId: number, patch: Partial<PlanAssignFormState>) => {
    setPlanForms((prev) => {
      const current = prev[equipePosteId] ?? {
        plan_roulement_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      };
      return {
        ...prev,
        [equipePosteId]: { ...current, ...patch },
      };
    });
  };

  const handleAssignPlan = async (
    event: FormEvent<HTMLFormElement>,
    equipePosteId: number,
  ) => {
    event.preventDefault();
    if (!compositionTeam) {
      return;
    }
    const state = getPlanForm(equipePosteId);
    const planId = Number(state.plan_roulement_id);
    if (!state.plan_roulement_id || Number.isNaN(planId)) {
      setCompositionError("Veuillez sélectionner un plan de roulement.");
      return;
    }
    if (!state.date_debut) {
      setCompositionError("Veuillez renseigner une date de début.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await assignPlanToTeamPoste(compositionTeam.id, equipePosteId, {
        plan_roulement_id: planId,
        date_debut: state.date_debut,
        date_fin: state.date_fin.trim() === "" ? null : state.date_fin.trim(),
      });
      updatePlanForm(equipePosteId, { plan_roulement_id: "", date_fin: "" });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'associer ce plan de roulement."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleSavePlanAssignment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!compositionTeam || !editingPlanAssignment) {
      return;
    }
    if (!editingPlanAssignment.date_debut) {
      setCompositionError("Veuillez renseigner une date de début.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updatePlanAssignment(compositionTeam.id, editingPlanAssignment.affectation_id, {
        date_debut: editingPlanAssignment.date_debut,
        date_fin:
          editingPlanAssignment.date_fin.trim() === ""
            ? null
            : editingPlanAssignment.date_fin.trim(),
      });
      setEditingPlanAssignment(null);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(
        getErrorMessage(err, "Impossible de modifier ce plan de roulement."),
      );
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleRemovePlanAssignment = async (affectationId: number) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await removePlanAssignment(compositionTeam.id, affectationId);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(
        getErrorMessage(err, "Impossible de retirer ce plan de roulement."),
      );
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleDepartementFilterChange = (value: string) => {
    setDepartementFilter(value);
    setPage(1);
  };

  const openCreateModal = () => {
    if (missingDeptPrerequisite) {
      return;
    }
    void loadReferences();
    const source = allEquipes.length > 0 ? allEquipes : equipes;
    setEditingTeam(null);
    setFallbackManagersById({});
    setForm({
      ...INITIAL_FORM_STATE,
      departement_id: departementFilter || "",
      ordre: String(getNextOrdre(source)),
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (team: Team) => {
    void loadReferences();
    setEditingTeam(team);
    const initialManagerIds =
      team.manager_ids && team.manager_ids.length > 0
        ? [...team.manager_ids]
        : team.manager_id !== null
          ? [team.manager_id]
          : [];
    const fallbacks: Record<number, ManagerOption> = {};
    if (team.managers && team.managers.length > 0) {
      for (const m of team.managers) {
        fallbacks[m.id] = m;
      }
    } else if (team.manager_id !== null && team.manager_nom) {
      fallbacks[team.manager_id] = {
        id: team.manager_id,
        matricule: "",
        nom: team.manager_nom,
        prenom: "",
      };
    }
    setFallbackManagersById(fallbacks);
    setForm({
      nom: team.nom,
      description: team.description ?? "",
      departement_id: String(team.departement_id),
      manager_ids: initialManagerIds,
      effectif_cible: team.effectif_cible !== null ? String(team.effectif_cible) : "",
      ordre: String(team.ordre),
      couleur: team.couleur,
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingTeam(null);
    setFallbackManagersById({});
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedNom = form.nom.trim();
    const departementId = Number(form.departement_id);

    if (!trimmedNom || !form.departement_id || Number.isNaN(departementId)) {
      setFormError("Veuillez renseigner le nom et le département.");
      return;
    }

    const managerIds = form.manager_ids;

    let effectifCible: number | null = null;
    if (form.effectif_cible.trim() !== "") {
      const parsedEffectif = Number(form.effectif_cible);
      if (!Number.isInteger(parsedEffectif) || parsedEffectif < 0) {
        setFormError("L'effectif cible doit être un entier positif ou nul.");
        return;
      }
      effectifCible = parsedEffectif;
    }

    const parsedOrdre = Number(form.ordre);
    if (form.ordre.trim() === "" || !Number.isInteger(parsedOrdre) || parsedOrdre < 0) {
      setFormError("L'ordre doit être un entier positif ou nul.");
      return;
    }

    const payload: TeamPayload = {
      nom: trimmedNom,
      description: form.description.trim() === "" ? null : form.description.trim(),
      departement_id: departementId,
      ordre: parsedOrdre,
      couleur: form.couleur && form.couleur.trim() !== "" ? form.couleur.trim() : null,
      manager_id: managerIds[0] ?? null,
      manager_ids: managerIds,
      effectif_cible: effectifCible,
    };

    setIsSubmitting(true);
    try {
      if (editingTeam) {
        await updateEquipe(editingTeam.id, payload);
      } else {
        await createEquipe(payload);
      }
      setIsModalOpen(false);
      setEditingTeam(null);
      await Promise.all([fetchEquipes(), loadAllEquipes()]);
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (team: Team) => {
    setDeletingTeam(team);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingTeam(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleAfterDelete = async () => {
    setDeletingTeam(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (equipes.length === 1 && page > 1) {
      setPage(page - 1);
      await loadAllEquipes();
    } else {
      await Promise.all([fetchEquipes(), loadAllEquipes()]);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingTeam) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteEquipe(deletingTeam.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer cette équipe."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (targetId: number | null) => {
    if (!deletingTeam) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachEquipeLinks(deletingTeam.id, targetId);
      await deleteEquipe(deletingTeam.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(
        getErrorMessage(err, "Impossible de détacher les éléments liés et supprimer cette équipe."),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Équipes</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des équipes rattachées aux départements d&apos;exploitation.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          disabled={missingDeptPrerequisite}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouvelle équipe</span>
        </button>
      </div>

      {missingDeptPrerequisite && (
        <div
          role="alert"
          className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle
              className="h-4 w-4 mt-0.5 shrink-0 text-amber-600"
              aria-hidden="true"
            />
            <span>
              Aucun département n&apos;est encore configuré. Créez d&apos;abord un département
              avant d&apos;ajouter une équipe.
            </span>
          </div>
          <Link
            to="/admin/departements"
            className="shrink-0 font-semibold text-amber-950 underline hover:text-amber-700"
          >
            Créer un département
          </Link>
        </div>
      )}

      {/* Barre de filtres */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center gap-3">
          <div className="relative flex-1 max-w-md">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(event) => handleSearchChange(event.target.value)}
              placeholder="Rechercher par nom..."
              aria-label="Rechercher une équipe"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <select
            value={departementFilter}
            onChange={(event) => handleDepartementFilterChange(event.target.value)}
            aria-label="Filtrer par département"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les départements</option>
            {departements.map((dept) => (
              <option key={dept.id} value={dept.id}>
                {dept.service_nom ? `${dept.service_nom} — ` : ""}
                {dept.nom} ({dept.code})
              </option>
            ))}
          </select>
        </div>
      </div>

      {refError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-amber-600" aria-hidden="true" />
          <span>{refError}</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Tableau */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50">
              <tr>
                <th scope="col" className="w-10 px-2 py-3">
                  <span className="sr-only">Détail</span>
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Nom
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Ordre
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Couleur
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Département
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Manager(s)
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Effectif cible
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-right font-semibold text-slate-700 whitespace-nowrap"
                >
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des équipes...</span>
                    </span>
                  </td>
                </tr>
              ) : equipes.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    Aucune équipe trouvée.
                  </td>
                </tr>
              ) : (
                equipes.map((team) => {
                  const isExpanded = expandedTeamIds.has(team.id);
                  const detailEntry = teamDetailsCache[team.id];
                  const detailPostes = detailEntry?.data
                    ? [...detailEntry.data.postes].sort((a, b) => a.ordre - b.ordre)
                    : [];

                  return (
                    <Fragment key={team.id}>
                      <tr className="hover:bg-slate-50/80 transition-colors">
                        <td className="w-10 px-2 py-3 text-center">
                          <button
                            type="button"
                            onClick={() => void toggleTeamExpand(team.id)}
                            aria-expanded={isExpanded}
                            aria-label={`Afficher le détail de l'équipe ${team.nom}`}
                            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-4 w-4" aria-hidden="true" />
                            ) : (
                              <ChevronRight className="h-4 w-4" aria-hidden="true" />
                            )}
                          </button>
                        </td>
                        <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                          <span className="inline-flex items-center gap-2">
                            {team.couleur && (
                              <span
                                className="inline-block h-3 w-3 rounded-full border border-slate-300 shrink-0"
                                style={{ backgroundColor: team.couleur }}
                                aria-hidden="true"
                              />
                            )}
                            <span>{team.nom}</span>
                          </span>
                        </td>
                        <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                          <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
                            {team.ordre}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {team.couleur ? (
                            <span className="inline-flex items-center gap-2 text-slate-700">
                              <span
                                className="inline-block h-4 w-4 rounded-full border border-slate-300 shrink-0"
                                style={{ backgroundColor: team.couleur }}
                                aria-hidden="true"
                              />
                              <span className="font-mono text-xs">{team.couleur}</span>
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                          <div className="text-slate-900">
                            {team.departement_nom ?? `Département #${team.departement_id}`}
                          </div>
                          {(team.service_nom ??
                            departementsById.get(team.departement_id)?.service_nom) && (
                            <div className="text-xs text-slate-500">
                              {team.service_nom ??
                                departementsById.get(team.departement_id)?.service_nom}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 text-slate-600">
                          {team.managers && team.managers.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {team.managers.map((m) => (
                                <span
                                  key={m.id}
                                  className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700"
                                >
                                  {`${m.prenom} ${m.nom}`.trim()}
                                </span>
                              ))}
                            </div>
                          ) : (
                            (team.manager_nom ?? "—")
                          )}
                        </td>
                        <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                          {team.effectif_cible !== null ? team.effectif_cible : "—"}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => openCompositionModal(team)}
                              className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-600 mr-1"
                            >
                              <Users className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Composition</span>
                            </button>
                            <EditIconButton onClick={() => openEditModal(team)} />
                            <DeleteIconButton onClick={() => openDeleteDialog(team)} />
                          </div>
                        </td>
                      </tr>

                      {isExpanded && (
                        <tr className="bg-slate-50/70">
                          <td colSpan={8} className="px-6 py-3">
                            {!detailEntry || detailEntry.loading ? (
                              <span className="inline-flex items-center gap-2 text-xs text-slate-500">
                                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                                <span>Chargement du détail de l&apos;équipe...</span>
                              </span>
                            ) : detailEntry.error ? (
                              <p className="text-xs text-red-700">{detailEntry.error}</p>
                            ) : detailPostes.length === 0 ? (
                              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                                <span>Aucun poste rattaché à cette équipe.</span>
                                <button
                                  type="button"
                                  onClick={() => openCompositionModal(team)}
                                  className="font-semibold text-blue-700 underline hover:text-blue-800"
                                >
                                  Ouvrir la composition
                                </button>
                              </div>
                            ) : (
                              <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                                <table className="min-w-full divide-y divide-slate-200 text-xs">
                                  <thead className="bg-slate-50">
                                    <tr>
                                      <th
                                        scope="col"
                                        className="px-3 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                                      >
                                        Poste
                                      </th>
                                      <th
                                        scope="col"
                                        className="px-3 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                                      >
                                        Agents en cours
                                      </th>
                                      <th
                                        scope="col"
                                        className="px-3 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                                      >
                                        Plan de roulement en cours
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-100">
                                    {detailPostes.map((poste) => {
                                      const activeAgents = poste.agents.filter((a) => a.active);
                                      const activePlans = poste.plans_roulement.filter(
                                        (p) => p.active,
                                      );
                                      return (
                                        <tr key={poste.id}>
                                          <td className="px-3 py-2 align-top whitespace-nowrap">
                                            <span className="inline-flex items-center gap-2">
                                              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                                                {poste.ordre}
                                              </span>
                                              <span className="font-medium text-slate-900">
                                                {poste.nom}
                                              </span>
                                              {poste.appliquer_jours_feries && (
                                                <span className="inline-flex items-center rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20">
                                                  JF
                                                </span>
                                              )}
                                            </span>
                                          </td>
                                          <td className="px-3 py-2 align-top text-slate-700">
                                            {activeAgents.length === 0 ? (
                                              <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
                                                Non affecté
                                              </span>
                                            ) : (
                                              <ul className="space-y-0.5">
                                                {activeAgents.map((ag) => (
                                                  <li key={ag.affectation_id}>
                                                    <span className="font-medium text-slate-900">
                                                      {ag.prenom} {ag.nom}
                                                    </span>{" "}
                                                    <span className="font-mono text-[11px] text-slate-500">
                                                      ({ag.matricule})
                                                    </span>
                                                  </li>
                                                ))}
                                              </ul>
                                            )}
                                          </td>
                                          <td className="px-3 py-2 align-top text-slate-700">
                                            {activePlans.length === 0 ? (
                                              <span className="text-slate-400">—</span>
                                            ) : (
                                              <ul className="space-y-0.5">
                                                {activePlans.map((pl) => (
                                                  <li key={pl.affectation_id}>
                                                    <span className="font-medium text-slate-900">
                                                      {pl.nom}
                                                    </span>{" "}
                                                    <span className="text-slate-500">
                                                      ({pl.duree_semaines} sem.)
                                                    </span>
                                                  </li>
                                                ))}
                                              </ul>
                                            )}
                                          </td>
                                        </tr>
                                      );
                                    })}
                                  </tbody>
                                </table>
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <Pagination
          page={page}
          pages={pages}
          total={total}
          pageSize={PAGE_SIZE}
          onPageChange={setPage}
        />
      </div>

      {/* Modal création / édition */}
      <Modal
        isOpen={isModalOpen}
        onClose={closeModal}
        title={editingTeam ? "Modifier l'équipe" : "Nouvelle équipe"}
        size="lg"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{formError}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="team-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="team-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder="Ex. Équipe Quart A"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label
                htmlFor="team-departement"
                className="block text-sm font-medium text-slate-700"
              >
                Département <span className="text-red-600">*</span>
              </label>
              <select
                id="team-departement"
                required
                value={form.departement_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, departement_id: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un département...</option>
                {departements.map((dept) => (
                  <option key={dept.id} value={dept.id}>
                    {dept.service_nom ? `${dept.service_nom} — ` : ""}
                    {dept.nom} ({dept.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-manager" className="block text-sm font-medium text-slate-700">
                Manager(s)
              </label>
              {form.manager_ids.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mb-1.5">
                  {form.manager_ids.map((mid) => {
                    const mgr =
                      managers.find((m) => m.id === mid) ?? fallbackManagersById[mid];
                    const label = mgr
                      ? `${mgr.prenom} ${mgr.nom}`.trim()
                      : `Utilisateur #${mid}`;
                    return (
                      <span
                        key={mid}
                        className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-800 ring-1 ring-inset ring-blue-600/20"
                      >
                        <span>{label}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setForm((prev) => ({
                              ...prev,
                              manager_ids: prev.manager_ids.filter((id) => id !== mid),
                            }))
                          }
                          aria-label={`Retirer ${label}`}
                          className="inline-flex h-4 w-4 items-center justify-center rounded-full text-blue-700 hover:bg-blue-200/70 focus:outline-none focus:ring-1 focus:ring-blue-600"
                        >
                          <X className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </span>
                    );
                  })}
                </div>
              )}
              {(() => {
                const availableManagers = managers.filter(
                  (m) => !form.manager_ids.includes(m.id),
                );
                return (
                  <select
                    id="team-manager"
                    value=""
                    onChange={(event) => {
                      const raw = event.target.value;
                      if (!raw) {
                        return;
                      }
                      const parsed = Number(raw);
                      if (!Number.isNaN(parsed)) {
                        setForm((prev) =>
                          prev.manager_ids.includes(parsed)
                            ? prev
                            : { ...prev, manager_ids: [...prev.manager_ids, parsed] },
                        );
                      }
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">
                      {availableManagers.length > 0
                        ? "— Ajouter un manager —"
                        : "— Aucun autre manager disponible —"}
                    </option>
                    {availableManagers.map((manager) => (
                      <option key={manager.id} value={manager.id}>
                        {manager.prenom} {manager.nom} ({manager.matricule})
                      </option>
                    ))}
                  </select>
                );
              })()}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-ordre" className="block text-sm font-medium text-slate-700">
                Ordre <span className="text-red-600">*</span>
              </label>
              <input
                id="team-ordre"
                type="number"
                required
                min={0}
                step={1}
                value={form.ordre}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, ordre: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
              <p className="text-xs text-slate-500">Entier ≥ 0 (ex. 10, 20, 30…).</p>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-effectif" className="block text-sm font-medium text-slate-700">
                Effectif cible
              </label>
              <input
                id="team-effectif"
                type="number"
                min={0}
                step={1}
                value={form.effectif_cible}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, effectif_cible: event.target.value }))
                }
                placeholder="Ex. 6"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <ColorPickerField
            id="team-couleur"
            label="Couleur"
            value={form.couleur}
            onChange={(value) => setForm((prev) => ({ ...prev, couleur: value }))}
          />

          <div className="space-y-1.5">
            <label htmlFor="team-description" className="block text-sm font-medium text-slate-700">
              Description
            </label>
            <textarea
              id="team-description"
              rows={3}
              value={form.description}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, description: event.target.value }))
              }
              placeholder="Informations complémentaires sur l'équipe..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={closeModal}
              disabled={isSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>{editingTeam ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal Composition de l'équipe */}
      <Modal
        isOpen={compositionTeam !== null}
        onClose={closeCompositionModal}
        title={
          compositionTeam
            ? `Composition de l'équipe — ${compositionTeam.nom}`
            : "Composition de l'équipe"
        }
        size="xl"
      >
        <div className="space-y-5">
          {compositionError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{compositionError}</span>
            </div>
          )}

          {compositionLoading ? (
            <div className="py-10 text-center text-sm text-slate-500">
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Chargement de la composition...</span>
              </span>
            </div>
          ) : (
            composition && (
              <div className="space-y-5">
                {/* Associer un poste */}
                <section className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-900">+ Associer un poste</h3>
                  {availablePostesToAttach.length === 0 ? (
                    <p className="text-xs text-slate-600">
                      Aucun poste disponible.{" "}
                      <Link
                        to="/admin/postes"
                        onClick={closeCompositionModal}
                        className="font-semibold text-blue-700 underline hover:text-blue-800"
                      >
                        Gérer les postes
                      </Link>
                    </p>
                  ) : (
                    <div className="space-y-2">
                      <div className="flex flex-col sm:flex-row gap-2">
                        <select
                          value={selectedPosteId}
                          onChange={(event) => setSelectedPosteId(event.target.value)}
                          aria-label="Sélectionner un poste à associer"
                          disabled={compositionBusy}
                          className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                        >
                          <option value="">Choisir un poste...</option>
                          {availablePostesToAttach.map((poste) => (
                            <option key={poste.id} value={poste.id}>
                              {poste.nom}
                            </option>
                          ))}
                        </select>
                        <div className="flex items-center gap-1.5">
                          <label
                            htmlFor="new-poste-ordre"
                            className="text-xs font-medium text-slate-700 whitespace-nowrap"
                          >
                            Ordre
                          </label>
                          <input
                            id="new-poste-ordre"
                            type="number"
                            min={0}
                            step={1}
                            value={newPosteOrdre}
                            onChange={(event) => setNewPosteOrdre(event.target.value)}
                            disabled={compositionBusy}
                            aria-label="Ordre du poste à associer"
                            className="w-20 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleAttachPoste()}
                          disabled={compositionBusy || !selectedPosteId}
                          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-60 whitespace-nowrap"
                        >
                          <Plus className="h-4 w-4" aria-hidden="true" />
                          <span>Associer</span>
                        </button>
                      </div>
                      <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={newPosteAppliquerJf}
                          onChange={(event) => setNewPosteAppliquerJf(event.target.checked)}
                          disabled={compositionBusy}
                          className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                        />
                        <span>Intégrer automatiquement les jours fériés au planning</span>
                      </label>
                    </div>
                  )}
                </section>

                {/* Poste(s) de l'équipe */}
                <section className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Poste(s) de l&apos;équipe
                    </h3>
                    {sortedCompositionPostes.length > 1 && (
                      <button
                        type="button"
                        onClick={() => {
                          const allExpanded = sortedCompositionPostes.every(
                            (p) => expandedPosteIds[p.id],
                          );
                          if (allExpanded) {
                            setExpandedPosteIds({});
                          } else {
                            const next: Record<number, boolean> = {};
                            for (const p of sortedCompositionPostes) {
                              next[p.id] = true;
                            }
                            setExpandedPosteIds(next);
                          }
                        }}
                        className="text-xs font-medium text-slate-500 hover:text-slate-800 underline-offset-2 hover:underline"
                      >
                        {sortedCompositionPostes.every((p) => expandedPosteIds[p.id])
                          ? "Tout replier"
                          : "Tout déplier"}
                      </button>
                    )}
                  </div>

                  {sortedCompositionPostes.length === 0 ? (
                    <p className="rounded-lg border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">
                      Aucun poste n&apos;est encore associé à cette équipe.
                    </p>
                  ) : (
                    <div className="space-y-2.5 max-h-[520px] overflow-y-auto pr-1">
                      {sortedCompositionPostes.map((poste) => {
                        const displayLabel = getPosteDisplayLabel(poste);
                        const isPosteExpanded = Boolean(expandedPosteIds[poste.id]);
                        const activeAgents = poste.agents.filter((a) => a.active);
                        const activePlans = poste.plans_roulement.filter((p) => p.active);
                        const assignState = getAssignForm(poste.id);
                        const planState = getPlanForm(poste.id);
                        const today = getTodayIso();
                        const orderInputValue =
                          posteOrdreInputs[poste.id] ?? String(poste.ordre);
                        const isTogglingJf = Boolean(togglingJfByEpId[poste.id]);
                        const jfNotice = jfNoticeByEpId[poste.id];

                        const togglePosteAccordion = () => {
                          setExpandedPosteIds((prev) => ({
                            ...prev,
                            [poste.id]: !prev[poste.id],
                          }));
                        };

                        return (
                          <div
                            key={poste.id}
                            className="rounded-lg border border-slate-200 bg-white overflow-hidden"
                          >
                            {/* En-tête accordéon compact */}
                            <div
                              onClick={togglePosteAccordion}
                              className="flex items-center justify-between gap-2 px-3 py-2.5 cursor-pointer hover:bg-slate-50/80 transition-colors"
                            >
                              <div className="flex flex-wrap items-center gap-2 min-w-0">
                                <button
                                  type="button"
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    togglePosteAccordion();
                                  }}
                                  aria-expanded={isPosteExpanded}
                                  aria-label={`Afficher le détail du poste ${displayLabel}`}
                                  className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-slate-500 hover:bg-slate-200/70 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
                                >
                                  {isPosteExpanded ? (
                                    <ChevronDown className="h-4 w-4" aria-hidden="true" />
                                  ) : (
                                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                                  )}
                                </button>
                                <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-medium text-slate-600 shrink-0">
                                  #{poste.ordre}
                                </span>
                                <span className="font-semibold text-sm text-slate-900 truncate">
                                  {displayLabel}
                                </span>
                                {poste.appliquer_jours_feries && (
                                  <span className="inline-flex items-center rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20 shrink-0">
                                    Jours fériés
                                  </span>
                                )}
                                <span className="text-slate-300 text-xs hidden sm:inline">·</span>
                                <span className="text-xs text-slate-600 inline-flex items-center gap-1.5 truncate">
                                  {activeAgents.length === 0 ? (
                                    <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
                                      Non affecté
                                    </span>
                                  ) : (
                                    <span className="truncate">
                                      {activeAgents
                                        .map((ag) => `${ag.prenom} ${ag.nom}`)
                                        .join(", ")}
                                    </span>
                                  )}
                                  <span className="text-slate-300">·</span>
                                  <span className="truncate text-slate-500">
                                    {activePlans.length === 0
                                      ? "—"
                                      : activePlans.map((pl) => pl.nom).join(", ")}
                                  </span>
                                </span>
                              </div>
                              <div
                                className="shrink-0"
                                onClick={(event) => event.stopPropagation()}
                              >
                                <DeleteIconButton
                                  onClick={() => void handleDetachPoste(poste.id)}
                                  disabled={compositionBusy}
                                  label={`Retirer le poste ${displayLabel}`}
                                />
                              </div>
                            </div>

                            {isPosteExpanded && (
                              <div className="border-t border-slate-100 bg-slate-50/40 px-4 py-3.5 space-y-4">
                                {/* Édition compacte de l'ordre */}
                                <div className="flex items-center gap-2">
                                  <label
                                    htmlFor={`poste-ordre-${poste.id}`}
                                    className="text-xs font-medium text-slate-600"
                                  >
                                    Ordre
                                  </label>
                                  <input
                                    id={`poste-ordre-${poste.id}`}
                                    type="number"
                                    min={0}
                                    step={1}
                                    value={orderInputValue}
                                    onChange={(event) =>
                                      setPosteOrdreInputs((prev) => ({
                                        ...prev,
                                        [poste.id]: event.target.value,
                                      }))
                                    }
                                    disabled={compositionBusy}
                                    aria-label={`Modifier l'ordre du poste ${displayLabel}`}
                                    className="h-8 w-16 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => void handleUpdatePosteOrder(poste.id)}
                                    disabled={compositionBusy}
                                    className="h-8 rounded border border-slate-300 bg-white px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    OK
                                  </button>
                                </div>

                                {/* Bloc Agent(s) */}
                                <div className="space-y-2.5">
                                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                    Agent(s)
                                  </h4>

                                  {poste.agents.length === 0 ? (
                                    <p className="text-xs text-slate-500">
                                      Aucun agent actif ou à venir sur ce poste.
                                    </p>
                                  ) : (
                                    <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
                                      {poste.agents.map((ag) => {
                                        const badge = getAssignmentStatusBadge(ag, today);
                                        const isEditingThis =
                                          editingAgentAssignment?.affectation_id ===
                                          ag.affectation_id;
                                        return (
                                          <li
                                            key={ag.affectation_id}
                                            className="px-3 py-2 text-xs space-y-2"
                                          >
                                            <div className="flex items-center justify-between gap-2">
                                              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0">
                                                <span className="font-mono text-slate-500">
                                                  {ag.matricule}
                                                </span>
                                                <span className="font-medium text-slate-900">
                                                  {ag.prenom} {ag.nom}
                                                </span>
                                                <span className="text-slate-300" aria-hidden="true">
                                                  ·
                                                </span>
                                                <span className="text-[11px] text-slate-500 whitespace-nowrap">
                                                  {ag.date_debut} → {ag.date_fin ?? "en cours"}
                                                </span>
                                                {badge && (
                                                  <span
                                                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${badge.className}`}
                                                  >
                                                    {badge.label}
                                                  </span>
                                                )}
                                              </div>
                                              <div className="flex items-center gap-1 shrink-0">
                                                <EditIconButton
                                                  onClick={() =>
                                                    setEditingAgentAssignment({
                                                      affectation_id: ag.affectation_id,
                                                      date_debut: ag.date_debut,
                                                      date_fin: ag.date_fin ?? "",
                                                    })
                                                  }
                                                  disabled={compositionBusy}
                                                />
                                                <DeleteIconButton
                                                  onClick={() =>
                                                    void handleRemoveAssignment(ag.affectation_id)
                                                  }
                                                  disabled={compositionBusy}
                                                />
                                              </div>
                                            </div>

                                        {isEditingThis && editingAgentAssignment && (
                                          <form
                                            onSubmit={(event) =>
                                              void handleSaveAgentAssignment(event)
                                            }
                                            className="flex flex-wrap items-end gap-2 rounded border border-slate-200 bg-slate-50 p-2"
                                          >
                                            <div>
                                              <label
                                                htmlFor={`edit-agent-debut-${ag.affectation_id}`}
                                                className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                              >
                                                Début
                                              </label>
                                              <input
                                                id={`edit-agent-debut-${ag.affectation_id}`}
                                                type="date"
                                                required
                                                value={editingAgentAssignment.date_debut}
                                                onChange={(event) =>
                                                  setEditingAgentAssignment((prev) =>
                                                    prev
                                                      ? { ...prev, date_debut: event.target.value }
                                                      : null,
                                                  )
                                                }
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                              />
                                            </div>
                                            <div>
                                              <label
                                                htmlFor={`edit-agent-fin-${ag.affectation_id}`}
                                                className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                              >
                                                Fin (opt.)
                                              </label>
                                              <input
                                                id={`edit-agent-fin-${ag.affectation_id}`}
                                                type="date"
                                                value={editingAgentAssignment.date_fin}
                                                onChange={(event) =>
                                                  setEditingAgentAssignment((prev) =>
                                                    prev
                                                      ? { ...prev, date_fin: event.target.value }
                                                      : null,
                                                  )
                                                }
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                              />
                                            </div>
                                            <button
                                              type="submit"
                                              disabled={compositionBusy}
                                              className="h-8 rounded bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                            >
                                              Enregistrer
                                            </button>
                                            <button
                                              type="button"
                                              onClick={() => setEditingAgentAssignment(null)}
                                              disabled={compositionBusy}
                                              className="h-8 rounded border border-slate-300 bg-white px-3 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                            >
                                              Annuler
                                            </button>
                                          </form>
                                        )}
                                      </li>
                                    );
                                  })}
                                </ul>
                              )}

                              {/* Formulaire inline + Affecter un agent */}
                              <form
                                onSubmit={(event) => void handleAssignAgent(event, poste.id)}
                                className="flex flex-col sm:flex-row sm:items-end gap-2 pt-1"
                              >
                                <div className="flex-1 min-w-0">
                                  <label
                                    htmlFor={`assign-agent-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    + Affecter un agent
                                  </label>
                                  <select
                                    id={`assign-agent-${poste.id}`}
                                    value={assignState.user_id}
                                    onChange={(event) =>
                                      updateAssignForm(poste.id, {
                                        user_id: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 w-full rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  >
                                    <option value="">Choisir un agent...</option>
                                    {[...allAgents]
                                      .sort(
                                        (a, b) =>
                                          Number(Boolean(b.is_vacant_placeholder)) -
                                          Number(Boolean(a.is_vacant_placeholder)),
                                      )
                                      .map((agent) => (
                                        <option key={agent.id} value={agent.id}>
                                          {agent.is_vacant_placeholder
                                            ? "Poste Vacant (spécial — multi-postes)"
                                            : `${agent.matricule} — ${agent.prenom} ${agent.nom}${agent.equipe_nom ? ` (${agent.equipe_nom})` : ""}`}
                                        </option>
                                      ))}
                                  </select>
                                </div>

                                <div>
                                  <label
                                    htmlFor={`assign-debut-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Début
                                  </label>
                                  <input
                                    id={`assign-debut-${poste.id}`}
                                    type="date"
                                    required
                                    value={assignState.date_debut}
                                    onChange={(event) =>
                                      updateAssignForm(poste.id, {
                                        date_debut: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <div>
                                  <label
                                    htmlFor={`assign-fin-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Fin (opt.)
                                  </label>
                                  <input
                                    id={`assign-fin-${poste.id}`}
                                    type="date"
                                    value={assignState.date_fin}
                                    onChange={(event) =>
                                      updateAssignForm(poste.id, {
                                        date_fin: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <button
                                  type="submit"
                                  disabled={compositionBusy || !assignState.user_id}
                                  className="h-8 inline-flex items-center justify-center gap-1 rounded bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                >
                                  <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Affecter</span>
                                </button>
                              </form>

                              {/* Historique agents */}
                              {poste.agents_historique.length > 0 && (
                                <div className="rounded-md border border-slate-200 bg-white/70 p-2.5 space-y-1.5">
                                  <p className="text-[11px] font-semibold text-slate-500">
                                    Historique
                                  </p>
                                  <ul className="divide-y divide-slate-200/70">
                                    {poste.agents_historique.map((ag) => {
                                      const isEditingThis =
                                        editingAgentAssignment?.affectation_id ===
                                        ag.affectation_id;
                                      return (
                                        <li
                                          key={ag.affectation_id}
                                          className="py-1.5 text-[11px] text-slate-500 space-y-2"
                                        >
                                          <div className="flex items-center justify-between gap-2">
                                            <span className="min-w-0 truncate">
                                              <span className="font-mono">{ag.matricule}</span>{" "}
                                              <span className="font-medium text-slate-600">
                                                {ag.prenom} {ag.nom}
                                              </span>{" "}
                                              — du {ag.date_debut} au {ag.date_fin ?? "—"}
                                            </span>
                                            <div className="flex items-center gap-1 shrink-0">
                                              <EditIconButton
                                                onClick={() =>
                                                  setEditingAgentAssignment({
                                                    affectation_id: ag.affectation_id,
                                                    date_debut: ag.date_debut,
                                                    date_fin: ag.date_fin ?? "",
                                                  })
                                                }
                                                disabled={compositionBusy}
                                              />
                                              <DeleteIconButton
                                                onClick={() =>
                                                  void handleRemoveAssignment(ag.affectation_id)
                                                }
                                                disabled={compositionBusy}
                                              />
                                            </div>
                                          </div>

                                          {isEditingThis && editingAgentAssignment && (
                                            <form
                                              onSubmit={(event) =>
                                                void handleSaveAgentAssignment(event)
                                              }
                                              className="flex flex-wrap items-end gap-2 rounded border border-slate-200 bg-white p-2"
                                            >
                                              <div>
                                                <label
                                                  htmlFor={`edit-agent-debut-${ag.affectation_id}`}
                                                  className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                                >
                                                  Début
                                                </label>
                                                <input
                                                  id={`edit-agent-debut-${ag.affectation_id}`}
                                                  type="date"
                                                  required
                                                  value={editingAgentAssignment.date_debut}
                                                  onChange={(event) =>
                                                    setEditingAgentAssignment((prev) =>
                                                      prev
                                                        ? { ...prev, date_debut: event.target.value }
                                                        : null,
                                                    )
                                                  }
                                                  disabled={compositionBusy}
                                                  className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                                />
                                              </div>
                                              <div>
                                                <label
                                                  htmlFor={`edit-agent-fin-${ag.affectation_id}`}
                                                  className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                                >
                                                  Fin (opt.)
                                                </label>
                                                <input
                                                  id={`edit-agent-fin-${ag.affectation_id}`}
                                                  type="date"
                                                  value={editingAgentAssignment.date_fin}
                                                  onChange={(event) =>
                                                    setEditingAgentAssignment((prev) =>
                                                      prev
                                                        ? { ...prev, date_fin: event.target.value }
                                                        : null,
                                                    )
                                                  }
                                                  disabled={compositionBusy}
                                                  className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                                />
                                              </div>
                                              <button
                                                type="submit"
                                                disabled={compositionBusy}
                                                className="h-8 rounded bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                              >
                                                Enregistrer
                                              </button>
                                              <button
                                                type="button"
                                                onClick={() => setEditingAgentAssignment(null)}
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-3 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                              >
                                                Annuler
                                              </button>
                                            </form>
                                          )}
                                        </li>
                                      );
                                    })}
                                  </ul>
                                </div>
                              )}
                            </div>

                            {/* Bloc Plan(s) de roulement */}
                            <div className="space-y-2.5 border-t border-slate-200/70 pt-3">
                              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                Plan(s) de roulement
                              </h4>

                              {poste.plans_roulement.length === 0 ? (
                                <p className="text-xs text-slate-500">
                                  Aucun plan de roulement associé.
                                </p>
                              ) : (
                                <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
                                  {poste.plans_roulement.map((plan) => {
                                    const badge = getAssignmentStatusBadge(plan, today);
                                    const isEditingThis =
                                      editingPlanAssignment?.affectation_id ===
                                      plan.affectation_id;
                                    return (
                                      <li
                                        key={plan.affectation_id}
                                        className="px-3 py-2 text-xs space-y-2"
                                      >
                                        <div className="flex items-center justify-between gap-2">
                                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0">
                                            <span className="font-medium text-slate-900">
                                              {plan.nom}
                                            </span>
                                            <span className="text-slate-500">
                                              ({plan.duree_semaines} sem.)
                                            </span>
                                            <span className="text-slate-300" aria-hidden="true">
                                              ·
                                            </span>
                                            <span className="text-[11px] text-slate-500 whitespace-nowrap">
                                              {plan.date_debut} → {plan.date_fin ?? "en cours"}
                                            </span>
                                            {badge && (
                                              <span
                                                className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ring-1 ring-inset ${badge.className}`}
                                              >
                                                {badge.label}
                                              </span>
                                            )}
                                          </div>
                                          <div className="flex items-center gap-1 shrink-0">
                                            <EditIconButton
                                              onClick={() =>
                                                setEditingPlanAssignment({
                                                  affectation_id: plan.affectation_id,
                                                  date_debut: plan.date_debut,
                                                  date_fin: plan.date_fin ?? "",
                                                })
                                              }
                                              disabled={compositionBusy}
                                            />
                                            <DeleteIconButton
                                              onClick={() =>
                                                void handleRemovePlanAssignment(plan.affectation_id)
                                              }
                                              disabled={compositionBusy}
                                            />
                                          </div>
                                        </div>

                                        {isEditingThis && editingPlanAssignment && (
                                          <form
                                            onSubmit={(event) =>
                                              void handleSavePlanAssignment(event)
                                            }
                                            className="flex flex-wrap items-end gap-2 rounded border border-slate-200 bg-slate-50 p-2"
                                          >
                                            <div>
                                              <label
                                                htmlFor={`edit-plan-debut-${plan.affectation_id}`}
                                                className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                              >
                                                Début
                                              </label>
                                              <input
                                                id={`edit-plan-debut-${plan.affectation_id}`}
                                                type="date"
                                                required
                                                value={editingPlanAssignment.date_debut}
                                                onChange={(event) =>
                                                  setEditingPlanAssignment((prev) =>
                                                    prev
                                                      ? { ...prev, date_debut: event.target.value }
                                                      : null,
                                                  )
                                                }
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                              />
                                            </div>
                                            <div>
                                              <label
                                                htmlFor={`edit-plan-fin-${plan.affectation_id}`}
                                                className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                              >
                                                Fin (opt.)
                                              </label>
                                              <input
                                                id={`edit-plan-fin-${plan.affectation_id}`}
                                                type="date"
                                                value={editingPlanAssignment.date_fin}
                                                onChange={(event) =>
                                                  setEditingPlanAssignment((prev) =>
                                                    prev
                                                      ? { ...prev, date_fin: event.target.value }
                                                      : null,
                                                  )
                                                }
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                              />
                                            </div>
                                            <button
                                              type="submit"
                                              disabled={compositionBusy}
                                              className="h-8 rounded bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                            >
                                              Enregistrer
                                            </button>
                                            <button
                                              type="button"
                                              onClick={() => setEditingPlanAssignment(null)}
                                              disabled={compositionBusy}
                                              className="h-8 rounded border border-slate-300 bg-white px-3 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                            >
                                              Annuler
                                            </button>
                                          </form>
                                        )}
                                      </li>
                                    );
                                  })}
                                </ul>
                              )}

                              <form
                                onSubmit={(event) => void handleAssignPlan(event, poste.id)}
                                className="flex flex-col sm:flex-row sm:items-end gap-2 pt-1"
                              >
                                <div className="flex-1 min-w-0">
                                  <label
                                    htmlFor={`assign-plan-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    + Associer un plan de roulement
                                  </label>
                                  <select
                                    id={`assign-plan-${poste.id}`}
                                    value={planState.plan_roulement_id}
                                    onChange={(event) =>
                                      updatePlanForm(poste.id, {
                                        plan_roulement_id: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 w-full rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  >
                                    <option value="">Choisir un plan...</option>
                                    {allPlans.map((plan) => (
                                      <option key={plan.id} value={plan.id}>
                                        {plan.nom} ({plan.duree_semaines} sem.)
                                      </option>
                                    ))}
                                  </select>
                                </div>

                                <div>
                                  <label
                                    htmlFor={`plan-debut-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Début
                                  </label>
                                  <input
                                    id={`plan-debut-${poste.id}`}
                                    type="date"
                                    required
                                    value={planState.date_debut}
                                    onChange={(event) =>
                                      updatePlanForm(poste.id, {
                                        date_debut: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <div>
                                  <label
                                    htmlFor={`plan-fin-${poste.id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Fin (opt.)
                                  </label>
                                  <input
                                    id={`plan-fin-${poste.id}`}
                                    type="date"
                                    value={planState.date_fin}
                                    onChange={(event) =>
                                      updatePlanForm(poste.id, {
                                        date_fin: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <button
                                  type="submit"
                                  disabled={compositionBusy || !planState.plan_roulement_id}
                                  className="h-8 inline-flex items-center justify-center gap-1 rounded bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                >
                                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Associer</span>
                                </button>
                              </form>

                              {poste.plans_roulement_historique.length > 0 && (
                                <div className="rounded-md border border-slate-200 bg-white/70 p-2.5 space-y-1.5">
                                  <p className="text-[11px] font-semibold text-slate-500">
                                    Historique
                                  </p>
                                  <ul className="divide-y divide-slate-200/70">
                                    {poste.plans_roulement_historique.map((plan) => {
                                      const isEditingThis =
                                        editingPlanAssignment?.affectation_id ===
                                        plan.affectation_id;
                                      return (
                                        <li
                                          key={plan.affectation_id}
                                          className="py-1.5 text-[11px] text-slate-500 space-y-2"
                                        >
                                          <div className="flex items-center justify-between gap-2">
                                            <span className="min-w-0 truncate">
                                              <span className="font-medium text-slate-600">
                                                {plan.nom}
                                              </span>{" "}
                                              — du {plan.date_debut} au {plan.date_fin ?? "—"}
                                            </span>
                                            <div className="flex items-center gap-1 shrink-0">
                                              <EditIconButton
                                                onClick={() =>
                                                  setEditingPlanAssignment({
                                                    affectation_id: plan.affectation_id,
                                                    date_debut: plan.date_debut,
                                                    date_fin: plan.date_fin ?? "",
                                                  })
                                                }
                                                disabled={compositionBusy}
                                              />
                                              <DeleteIconButton
                                                onClick={() =>
                                                  void handleRemovePlanAssignment(
                                                    plan.affectation_id,
                                                  )
                                                }
                                                disabled={compositionBusy}
                                              />
                                            </div>
                                          </div>

                                          {isEditingThis && editingPlanAssignment && (
                                            <form
                                              onSubmit={(event) =>
                                                void handleSavePlanAssignment(event)
                                              }
                                              className="flex flex-wrap items-end gap-2 rounded border border-slate-200 bg-white p-2"
                                            >
                                              <div>
                                                <label
                                                  htmlFor={`edit-plan-debut-${plan.affectation_id}`}
                                                  className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                                >
                                                  Début
                                                </label>
                                                <input
                                                  id={`edit-plan-debut-${plan.affectation_id}`}
                                                  type="date"
                                                  required
                                                  value={editingPlanAssignment.date_debut}
                                                  onChange={(event) =>
                                                    setEditingPlanAssignment((prev) =>
                                                      prev
                                                        ? { ...prev, date_debut: event.target.value }
                                                        : null,
                                                    )
                                                  }
                                                  disabled={compositionBusy}
                                                  className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                                />
                                              </div>
                                              <div>
                                                <label
                                                  htmlFor={`edit-plan-fin-${plan.affectation_id}`}
                                                  className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                                >
                                                  Fin (opt.)
                                                </label>
                                                <input
                                                  id={`edit-plan-fin-${plan.affectation_id}`}
                                                  type="date"
                                                  value={editingPlanAssignment.date_fin}
                                                  onChange={(event) =>
                                                    setEditingPlanAssignment((prev) =>
                                                      prev
                                                        ? { ...prev, date_fin: event.target.value }
                                                        : null,
                                                    )
                                                  }
                                                  disabled={compositionBusy}
                                                  className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                                />
                                              </div>
                                              <button
                                                type="submit"
                                                disabled={compositionBusy}
                                                className="h-8 rounded bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                              >
                                                Enregistrer
                                              </button>
                                              <button
                                                type="button"
                                                onClick={() => setEditingPlanAssignment(null)}
                                                disabled={compositionBusy}
                                                className="h-8 rounded border border-slate-300 bg-white px-3 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                              >
                                                Annuler
                                              </button>
                                            </form>
                                          )}
                                        </li>
                                      );
                                    })}
                                  </ul>
                                </div>
                              )}
                            </div>

                            {/* Option Jours fériés */}
                            <div className="space-y-1.5 border-t border-slate-200/70 pt-3">
                              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                Jours fériés
                              </h4>
                              <label
                                htmlFor={`appliquer-jf-${poste.id}`}
                                className="flex items-start gap-2.5 cursor-pointer"
                              >
                                <input
                                  id={`appliquer-jf-${poste.id}`}
                                  type="checkbox"
                                  checked={poste.appliquer_jours_feries}
                                  disabled={compositionBusy || isTogglingJf}
                                  onChange={(event) =>
                                    void handleToggleAppliquerJoursFeries(
                                      poste.id,
                                      event.target.checked,
                                    )
                                  }
                                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600 disabled:opacity-50"
                                />
                                <span className="space-y-0.5">
                                  <span className="block text-xs font-medium text-slate-800">
                                    Intégrer automatiquement les jours fériés au planning
                                  </span>
                                  <span className="block text-[11px] text-slate-500">
                                    Tous les jours fériés globaux et du service remplacent
                                    automatiquement les créneaux travaillés par « Jour férié »
                                    (FERIE) sur ce poste.{" "}
                                    <Link
                                      to="/admin/jours-feries"
                                      onClick={closeCompositionModal}
                                      className="font-medium text-blue-700 underline hover:text-blue-800"
                                    >
                                      Gérer les jours fériés
                                    </Link>
                                  </span>
                                </span>
                              </label>
                              {jfNotice && (
                                <p className="text-[11px] font-medium text-emerald-700 pl-6">
                                  {jfNotice}
                                </p>
                              )}
                            </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>
              </div>
            )
          )}

          <div className="flex justify-end pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={closeCompositionModal}
              disabled={compositionBusy}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Fermer
            </button>
          </div>
        </div>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingTeam !== null}
        title="Supprimer l'équipe"
        message={
          deletingTeam
            ? `Voulez-vous vraiment supprimer l'équipe « ${deletingTeam.nom} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        reassignOptions={reassignOptions}
        reassignLabel="Réaffecter les éléments liés vers une autre équipe"
        allowDetachWithoutTarget
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
