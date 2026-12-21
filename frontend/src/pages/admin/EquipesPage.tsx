import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Loader2,
  Pencil,
  Plus,
  Search,
  Trash2,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import ColorPickerField from "../../components/admin/ColorPickerField";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  assignAgentToTeamPoste,
  assignPlanToTeamPoste,
  attachJourFerieToTeamPoste,
  attachPosteToTeam,
  createEquipe,
  deleteEquipe,
  detachEquipeLinks,
  detachJourFerieFromTeamPoste,
  detachPosteFromTeam,
  extractDeletionBlockContext,
  getTeamComposition,
  listAgents,
  listDepartements,
  listEquipes,
  listJoursFeries,
  listPlansRoulement,
  listPostes,
  listTeamManagers,
  removeAgentAssignment,
  removePlanAssignment,
  updateAgentAssignment,
  updateEquipe,
  updatePlanAssignment,
  updateTeamPosteOrder,
  type Agent,
  type DeletionBlockContext,
  type Departement,
  type JourFerie,
  type ManagerOption,
  type PlanRoulement,
  type Poste,
  type Team,
  type TeamComposition,
  type TeamPayload,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

interface TeamFormState {
  code: string;
  nom: string;
  description: string;
  departement_id: string;
  manager_id: string;
  effectif_cible: string;
  ordre: string;
  couleur: string | null;
  date_cloture: string;
}

const INITIAL_FORM_STATE: TeamFormState = {
  code: "",
  nom: "",
  description: "",
  departement_id: "",
  manager_id: "",
  effectif_cible: "",
  ordre: "10",
  couleur: null,
  date_cloture: "",
};

function getTodayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function getYesterdayIso(): string {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return d.toISOString().slice(0, 10);
}

function getCloseDate(dateDebut: string): string {
  const yesterday = getYesterdayIso();
  return dateDebut > yesterday ? dateDebut : yesterday;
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
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [departementFilter, setDepartementFilter] = useState<string>("");
  const [includeClosed, setIncludeClosed] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
  const [allJoursFeries, setAllJoursFeries] = useState<JourFerie[]>([]);
  const [selectedPosteId, setSelectedPosteId] = useState("");
  const [newPosteOrdre, setNewPosteOrdre] = useState("10");
  const [posteOrdreInputs, setPosteOrdreInputs] = useState<Record<number, string>>({});
  const [assignForms, setAssignForms] = useState<Record<number, AssignFormState>>({});
  const [planForms, setPlanForms] = useState<Record<number, PlanAssignFormState>>({});
  const [selectedJourFerieByPoste, setSelectedJourFerieByPoste] = useState<Record<number, string>>(
    {},
  );

  const loadAllEquipes = useCallback(async () => {
    try {
      const response = await listEquipes({ page: 1, page_size: 200 });
      setAllEquipes(response.items);
    } catch {
      // Utilisé uniquement pour la réaffectation lors d'une suppression bloquée
    }
  }, []);

  useEffect(() => {
    let active = true;

    async function loadReferences() {
      try {
        const [deptResponse, managerList] = await Promise.all([
          listDepartements({ page: 1, page_size: 200 }),
          listTeamManagers(),
        ]);
        if (active) {
          setDepartements(deptResponse.items);
          setManagers(managerList);
        }
      } catch {
        // Les erreurs de liste principale sont gérées séparément
      } finally {
        if (active) {
          setDeptsLoaded(true);
        }
      }
    }

    void loadReferences();
    void loadAllEquipes();

    return () => {
      active = false;
    };
  }, [loadAllEquipes]);

  const fetchEquipes = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listEquipes({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        departement_id: departementFilter ? Number(departementFilter) : undefined,
        include_closed: includeClosed,
      });
      setEquipes(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des équipes."));
    } finally {
      setLoading(false);
    }
  }, [page, search, departementFilter, includeClosed]);

  useEffect(() => {
    void fetchEquipes();
  }, [fetchEquipes]);

  const missingDeptPrerequisite = deptsLoaded && departements.length === 0;

  const reassignOptions = useMemo(() => {
    if (!deletingTeam) {
      return [];
    }
    const source = allEquipes.length > 0 ? allEquipes : equipes;
    return source
      .filter((item) => item.id !== deletingTeam.id)
      .map((item) => ({ id: item.id, label: `${item.nom} (${item.code})` }));
  }, [allEquipes, equipes, deletingTeam]);

  const availablePostesToAttach = useMemo(() => {
    const attachedIds = new Set(composition?.postes.map((p) => p.poste_id) ?? []);
    return allPostes.filter((p) => !attachedIds.has(p.id));
  }, [allPostes, composition]);

  const sortedCompositionPostes = useMemo(() => {
    if (!composition) {
      return [];
    }
    return [...composition.postes].sort((a, b) => a.ordre - b.ordre);
  }, [composition]);

  const syncPosteOrderState = useCallback((comp: TeamComposition) => {
    const ordreMap: Record<number, string> = {};
    for (const poste of comp.postes) {
      ordreMap[poste.poste_id] = String(poste.ordre);
    }
    setPosteOrdreInputs(ordreMap);
    setNewPosteOrdre(String(getNextOrdre(comp.postes)));
  }, []);

  const loadCompositionData = useCallback(
    async (team: Team) => {
      setCompositionLoading(true);
      setCompositionError(null);
      const teamServiceId = departements.find((d) => d.id === team.departement_id)?.service_id;
      try {
        const [comp, postesRes, agentsRes, plansRes, jfRes] = await Promise.all([
          getTeamComposition(team.id),
          listPostes({ page: 1, page_size: 200 }),
          listAgents({ page: 1, page_size: 200 }),
          listPlansRoulement({ service_id: teamServiceId, page: 1, page_size: 200 }),
          listJoursFeries({
            service_id: teamServiceId,
            include_global: true,
            page: 1,
            page_size: 200,
          }),
        ]);
        setComposition(comp);
        syncPosteOrderState(comp);
        setAllPostes(postesRes.items);
        setAllAgents(agentsRes.items);
        setAllPlans(plansRes.items);
        setAllJoursFeries(jfRes.items);
      } catch (err) {
        setCompositionError(
          getErrorMessage(err, "Impossible de charger la composition de l'équipe."),
        );
      } finally {
        setCompositionLoading(false);
      }
    },
    [departements, syncPosteOrderState],
  );

  const refreshComposition = useCallback(
    async (teamId: number) => {
      try {
        const comp = await getTeamComposition(teamId);
        setComposition(comp);
        syncPosteOrderState(comp);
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
    setPosteOrdreInputs({});
    setAssignForms({});
    setPlanForms({});
    setSelectedJourFerieByPoste({});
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
    setPosteOrdreInputs({});
    setAssignForms({});
    setPlanForms({});
    setSelectedJourFerieByPoste({});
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
      await attachPosteToTeam(compositionTeam.id, { poste_id: posteId, ordre: parsedOrdre });
      setSelectedPosteId("");
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'associer ce poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleUpdatePosteOrder = async (posteId: number) => {
    if (!compositionTeam) {
      return;
    }
    const rawValue = posteOrdreInputs[posteId] ?? "";
    const parsedOrdre = Number(rawValue);
    if (rawValue.trim() === "" || !Number.isInteger(parsedOrdre) || parsedOrdre < 0) {
      setCompositionError("L'ordre du poste doit être un entier positif ou nul.");
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updateTeamPosteOrder(compositionTeam.id, posteId, parsedOrdre);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de modifier l'ordre du poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleDetachPoste = async (posteId: number) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await detachPosteFromTeam(compositionTeam.id, posteId);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de retirer ce poste."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const getAssignForm = (posteId: number): AssignFormState => {
    return (
      assignForms[posteId] ?? {
        user_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      }
    );
  };

  const updateAssignForm = (posteId: number, patch: Partial<AssignFormState>) => {
    setAssignForms((prev) => {
      const current = prev[posteId] ?? {
        user_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      };
      return {
        ...prev,
        [posteId]: { ...current, ...patch },
      };
    });
  };

  const handleAssignAgent = async (event: FormEvent<HTMLFormElement>, posteId: number) => {
    event.preventDefault();
    if (!compositionTeam) {
      return;
    }
    const state = getAssignForm(posteId);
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
      await assignAgentToTeamPoste(compositionTeam.id, posteId, {
        user_id: userId,
        date_debut: state.date_debut,
        date_fin: state.date_fin.trim() === "" ? null : state.date_fin.trim(),
      });
      updateAssignForm(posteId, { user_id: "", date_fin: "" });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'affecter cet agent."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleCloseAgentAssignment = async (affectationId: number, dateDebut: string) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updateAgentAssignment(compositionTeam.id, affectationId, {
        date_fin: getCloseDate(dateDebut),
      });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de clôturer cette affectation."));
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

  const getPlanForm = (posteId: number): PlanAssignFormState => {
    return (
      planForms[posteId] ?? {
        plan_roulement_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      }
    );
  };

  const updatePlanForm = (posteId: number, patch: Partial<PlanAssignFormState>) => {
    setPlanForms((prev) => {
      const current = prev[posteId] ?? {
        plan_roulement_id: "",
        date_debut: getTodayIso(),
        date_fin: "",
      };
      return {
        ...prev,
        [posteId]: { ...current, ...patch },
      };
    });
  };

  const handleAssignPlan = async (event: FormEvent<HTMLFormElement>, posteId: number) => {
    event.preventDefault();
    if (!compositionTeam) {
      return;
    }
    const state = getPlanForm(posteId);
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
      await assignPlanToTeamPoste(compositionTeam.id, posteId, {
        plan_roulement_id: planId,
        date_debut: state.date_debut,
        date_fin: state.date_fin.trim() === "" ? null : state.date_fin.trim(),
      });
      updatePlanForm(posteId, { plan_roulement_id: "", date_fin: "" });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'associer ce plan de roulement."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleClosePlanAssignment = async (affectationId: number, dateDebut: string) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await updatePlanAssignment(compositionTeam.id, affectationId, {
        date_fin: getCloseDate(dateDebut),
      });
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(
        getErrorMessage(err, "Impossible de clôturer ce plan de roulement."),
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

  const handleAttachJourFerie = async (posteId: number) => {
    if (!compositionTeam) {
      return;
    }
    const rawId = selectedJourFerieByPoste[posteId] ?? "";
    const jfId = Number(rawId);
    if (!rawId || Number.isNaN(jfId)) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await attachJourFerieToTeamPoste(compositionTeam.id, posteId, jfId);
      setSelectedJourFerieByPoste((prev) => ({ ...prev, [posteId]: "" }));
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible d'associer ce jour férié."));
    } finally {
      setCompositionBusy(false);
    }
  };

  const handleDetachJourFerie = async (posteId: number, jourFerieId: number) => {
    if (!compositionTeam) {
      return;
    }
    setCompositionBusy(true);
    setCompositionError(null);
    try {
      await detachJourFerieFromTeamPoste(compositionTeam.id, posteId, jourFerieId);
      await refreshComposition(compositionTeam.id);
    } catch (err) {
      setCompositionError(getErrorMessage(err, "Impossible de dissocier ce jour férié."));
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

  const handleIncludeClosedChange = (checked: boolean) => {
    setIncludeClosed(checked);
    setPage(1);
  };

  const openCreateModal = () => {
    if (missingDeptPrerequisite) {
      return;
    }
    const source = allEquipes.length > 0 ? allEquipes : equipes;
    setEditingTeam(null);
    setForm({
      ...INITIAL_FORM_STATE,
      departement_id: departementFilter || "",
      ordre: String(getNextOrdre(source)),
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (team: Team) => {
    setEditingTeam(team);
    setForm({
      code: team.code,
      nom: team.nom,
      description: team.description ?? "",
      departement_id: String(team.departement_id),
      manager_id: team.manager_id !== null ? String(team.manager_id) : "",
      effectif_cible: team.effectif_cible !== null ? String(team.effectif_cible) : "",
      ordre: String(team.ordre),
      couleur: team.couleur,
      date_cloture: team.date_cloture ?? "",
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
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedCode = form.code.trim();
    const trimmedNom = form.nom.trim();
    const departementId = Number(form.departement_id);

    if (!trimmedCode || !trimmedNom || !form.departement_id || Number.isNaN(departementId)) {
      setFormError("Veuillez renseigner le code, le nom et le département.");
      return;
    }

    let managerId: number | null = null;
    if (form.manager_id.trim() !== "") {
      const parsedManagerId = Number(form.manager_id);
      if (Number.isNaN(parsedManagerId)) {
        setFormError("Le manager sélectionné est invalide.");
        return;
      }
      managerId = parsedManagerId;
    }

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
      code: trimmedCode,
      nom: trimmedNom,
      description: form.description.trim() === "" ? null : form.description.trim(),
      departement_id: departementId,
      ordre: parsedOrdre,
      couleur: form.couleur && form.couleur.trim() !== "" ? form.couleur.trim() : null,
      date_cloture: form.date_cloture.trim() === "" ? null : form.date_cloture.trim(),
      manager_id: managerId,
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

  const handleCloseEquipe = async () => {
    if (!deletingTeam) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await updateEquipe(deletingTeam.id, {
        code: deletingTeam.code,
        nom: deletingTeam.nom,
        description: deletingTeam.description,
        departement_id: deletingTeam.departement_id,
        ordre: deletingTeam.ordre,
        couleur: deletingTeam.couleur,
        date_cloture: getTodayIso(),
        manager_id: deletingTeam.manager_id,
        effectif_cible: deletingTeam.effectif_cible,
      });
      await handleAfterDelete();
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de clôturer cette équipe."));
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
              placeholder="Rechercher par code ou nom..."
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
                {dept.nom} ({dept.code})
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={includeClosed}
              onChange={(event) => handleIncludeClosedChange(event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Inclure clôturées</span>
          </label>
        </div>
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

      {/* Tableau */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50">
              <tr>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Code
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
                  Manager
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Postes / Agents
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Effectif cible
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Date clôture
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
                  <td colSpan={10} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des équipes...</span>
                    </span>
                  </td>
                </tr>
              ) : equipes.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-4 py-10 text-center text-slate-500">
                    Aucune équipe trouvée.
                  </td>
                </tr>
              ) : (
                equipes.map((team) => (
                  <tr key={team.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      <span className="inline-flex items-center gap-2">
                        {team.couleur && (
                          <span
                            className="inline-block h-3 w-3 rounded-full border border-slate-300 shrink-0"
                            style={{ backgroundColor: team.couleur }}
                            aria-hidden="true"
                          />
                        )}
                        <span>{team.code}</span>
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-900 whitespace-nowrap">{team.nom}</td>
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
                      {team.departement_nom ?? `Département #${team.departement_id}`}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.manager_nom ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                      {team.postes_count} poste(s) · {team.agents_count} agent(s)
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.effectif_cible !== null ? team.effectif_cible : "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.date_cloture ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openCompositionModal(team)}
                          className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Users className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Composition</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditModal(team)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Modifier</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteDialog(team)}
                          className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-white px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Supprimer</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-code" className="block text-sm font-medium text-slate-700">
                Code <span className="text-red-600">*</span>
              </label>
              <input
                id="team-code"
                type="text"
                required
                maxLength={20}
                value={form.code}
                onChange={(event) => setForm((prev) => ({ ...prev, code: event.target.value }))}
                placeholder="Ex. EQ-A"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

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
                    {dept.nom} ({dept.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-manager" className="block text-sm font-medium text-slate-700">
                Manager
              </label>
              <select
                id="team-manager"
                value={form.manager_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, manager_id: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">— Aucun manager —</option>
                {managers.map((manager) => (
                  <option key={manager.id} value={manager.id}>
                    {manager.prenom} {manager.nom} ({manager.matricule})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-ordre" className="block text-sm font-medium text-slate-700">
                Ordre <span className="text-red-600">*</span>
              </label>
              <input
                id="team-ordre"
                type="number"
                required
                min={0}
                step={10}
                value={form.ordre}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, ordre: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
              <p className="text-xs text-slate-500">Ex. 10, 20, 30…</p>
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

            <div className="space-y-1.5">
              <label htmlFor="team-cloture" className="block text-sm font-medium text-slate-700">
                Date de clôture
              </label>
              <input
                id="team-cloture"
                type="date"
                value={form.date_cloture}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, date_cloture: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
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
        size="lg"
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
                      Aucun poste supplémentaire disponible.{" "}
                      <Link
                        to="/admin/postes"
                        onClick={closeCompositionModal}
                        className="font-semibold text-blue-700 underline hover:text-blue-800"
                      >
                        Gérer les postes
                      </Link>
                    </p>
                  ) : (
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
                            {poste.code} — {poste.nom}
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
                          step={10}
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
                  )}
                </section>

                {/* Postes associés */}
                <section className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Postes associés ({sortedCompositionPostes.length})
                  </h3>

                  {sortedCompositionPostes.length === 0 ? (
                    <p className="rounded-lg border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">
                      Aucun poste n&apos;est encore associé à cette équipe.
                    </p>
                  ) : (
                    <div className="space-y-4 max-h-[460px] overflow-y-auto pr-1">
                      {sortedCompositionPostes.map((poste) => {
                        const assignState = getAssignForm(poste.poste_id);
                        const planState = getPlanForm(poste.poste_id);
                        const attachedJfIds = new Set(poste.jours_feries.map((jf) => jf.id));
                        const availableJfs = allJoursFeries.filter(
                          (jf) => !attachedJfIds.has(jf.id),
                        );
                        const orderInputValue =
                          posteOrdreInputs[poste.poste_id] ?? String(poste.ordre);

                        return (
                          <div
                            key={poste.poste_id}
                            className="rounded-lg border border-slate-200 bg-white p-4 space-y-4"
                          >
                            {/* En-tête poste */}
                            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                              <div className="flex flex-wrap items-center gap-2 min-w-0">
                                <span className="inline-flex items-center rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-700">
                                  Ordre {poste.ordre}
                                </span>
                                <div className="inline-flex items-center gap-1">
                                  <input
                                    type="number"
                                    min={0}
                                    step={10}
                                    value={orderInputValue}
                                    onChange={(event) =>
                                      setPosteOrdreInputs((prev) => ({
                                        ...prev,
                                        [poste.poste_id]: event.target.value,
                                      }))
                                    }
                                    disabled={compositionBusy}
                                    aria-label={`Modifier l'ordre du poste ${poste.code}`}
                                    className="w-16 rounded border border-slate-300 px-1.5 py-0.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => void handleUpdatePosteOrder(poste.poste_id)}
                                    disabled={compositionBusy}
                                    className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    OK
                                  </button>
                                </div>
                                <span className="font-mono text-xs font-semibold text-slate-700">
                                  {poste.code}
                                </span>
                                <span className="font-semibold text-sm text-slate-900 truncate">
                                  — {poste.nom}
                                </span>
                              </div>
                              <button
                                type="button"
                                onClick={() => void handleDetachPoste(poste.poste_id)}
                                disabled={compositionBusy}
                                className="rounded-md border border-red-200 bg-white px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-600 disabled:cursor-not-allowed disabled:opacity-50"
                              >
                                Retirer
                              </button>
                            </div>

                            {/* Bloc Agents */}
                            <div className="space-y-2.5">
                              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                Agents ({poste.agents.length})
                              </h4>

                              {poste.agents.length === 0 ? (
                                <p className="text-xs text-slate-500">
                                  Aucun agent actif ou à venir sur ce poste.
                                </p>
                              ) : (
                                <ul className="divide-y divide-slate-100 rounded-md border border-slate-100">
                                  {poste.agents.map((ag) => (
                                    <li
                                      key={ag.affectation_id}
                                      className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-3 py-2 text-xs"
                                    >
                                      <div className="min-w-0">
                                        <span className="font-mono text-slate-500">
                                          {ag.matricule}
                                        </span>{" "}
                                        <span className="font-medium text-slate-900">
                                          {ag.prenom} {ag.nom}
                                        </span>{" "}
                                        <span className="text-slate-500">({ag.role})</span>
                                        <div className="text-[11px] text-slate-500">
                                          {ag.date_debut} → {ag.date_fin ?? "en cours"}
                                        </div>
                                      </div>
                                      <div className="flex items-center gap-1.5 self-start sm:self-center">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleCloseAgentAssignment(
                                              ag.affectation_id,
                                              ag.date_debut,
                                            )
                                          }
                                          disabled={compositionBusy}
                                          className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800 hover:bg-amber-100 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Clôturer
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleRemoveAssignment(ag.affectation_id)
                                          }
                                          disabled={compositionBusy}
                                          className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Détacher
                                        </button>
                                      </div>
                                    </li>
                                  ))}
                                </ul>
                              )}

                              {/* Formulaire inline + Affecter un agent */}
                              <form
                                onSubmit={(event) => void handleAssignAgent(event, poste.poste_id)}
                                className="flex flex-col sm:flex-row sm:items-end gap-2 pt-1"
                              >
                                <div className="flex-1 min-w-0">
                                  <label
                                    htmlFor={`assign-agent-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    + Affecter un agent
                                  </label>
                                  <select
                                    id={`assign-agent-${poste.poste_id}`}
                                    value={assignState.user_id}
                                    onChange={(event) =>
                                      updateAssignForm(poste.poste_id, {
                                        user_id: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  >
                                    <option value="">Choisir un agent...</option>
                                    {allAgents.map((agent) => (
                                      <option key={agent.id} value={agent.id}>
                                        {agent.matricule} — {agent.prenom} {agent.nom}
                                      </option>
                                    ))}
                                  </select>
                                </div>

                                <div>
                                  <label
                                    htmlFor={`assign-debut-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Début
                                  </label>
                                  <input
                                    id={`assign-debut-${poste.poste_id}`}
                                    type="date"
                                    required
                                    value={assignState.date_debut}
                                    onChange={(event) =>
                                      updateAssignForm(poste.poste_id, {
                                        date_debut: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="rounded border border-slate-300 px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <div>
                                  <label
                                    htmlFor={`assign-fin-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Fin (opt.)
                                  </label>
                                  <input
                                    id={`assign-fin-${poste.poste_id}`}
                                    type="date"
                                    value={assignState.date_fin}
                                    onChange={(event) =>
                                      updateAssignForm(poste.poste_id, {
                                        date_fin: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="rounded border border-slate-300 px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <button
                                  type="submit"
                                  disabled={compositionBusy || !assignState.user_id}
                                  className="inline-flex items-center justify-center gap-1 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                >
                                  <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Affecter</span>
                                </button>
                              </form>

                              {/* Historique agents */}
                              {poste.agents_historique.length > 0 && (
                                <div className="rounded-md border border-slate-200 bg-slate-50/80 p-2.5 space-y-1.5">
                                  <p className="text-[11px] font-semibold text-slate-500">
                                    Historique ({poste.agents_historique.length})
                                  </p>
                                  <ul className="divide-y divide-slate-200/70">
                                    {poste.agents_historique.map((ag) => (
                                      <li
                                        key={ag.affectation_id}
                                        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 py-1.5 text-[11px] text-slate-500"
                                      >
                                        <span>
                                          <span className="font-mono">{ag.matricule}</span>{" "}
                                          <span className="font-medium text-slate-600">
                                            {ag.prenom} {ag.nom}
                                          </span>{" "}
                                          — du {ag.date_debut} au {ag.date_fin ?? "—"}
                                        </span>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleRemoveAssignment(ag.affectation_id)
                                          }
                                          disabled={compositionBusy}
                                          className="self-start sm:self-center rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-500 hover:bg-red-50 hover:text-red-700 hover:border-red-200 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Supprimer
                                        </button>
                                      </li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </div>

                            {/* Bloc Plan de roulement */}
                            <div className="space-y-2.5 border-t border-slate-100 pt-3">
                              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                Plan de roulement ({poste.plans_roulement.length})
                              </h4>

                              {poste.plans_roulement.length === 0 ? (
                                <p className="text-xs text-slate-500">
                                  Aucun plan de roulement associé.
                                </p>
                              ) : (
                                <ul className="divide-y divide-slate-100 rounded-md border border-slate-100">
                                  {poste.plans_roulement.map((plan) => (
                                    <li
                                      key={plan.affectation_id}
                                      className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-3 py-2 text-xs"
                                    >
                                      <div className="min-w-0">
                                        <span className="font-medium text-slate-900">
                                          {plan.nom}
                                        </span>{" "}
                                        <span className="text-slate-500">
                                          ({plan.type === "quart" ? "Quart" : "Journée"} ·{" "}
                                          {plan.duree_semaines} sem.)
                                        </span>
                                        <div className="text-[11px] text-slate-500">
                                          {plan.date_debut} → {plan.date_fin ?? "en cours"}
                                        </div>
                                      </div>
                                      <div className="flex items-center gap-1.5 self-start sm:self-center">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleClosePlanAssignment(
                                              plan.affectation_id,
                                              plan.date_debut,
                                            )
                                          }
                                          disabled={compositionBusy}
                                          className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800 hover:bg-amber-100 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Clôturer
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleRemovePlanAssignment(plan.affectation_id)
                                          }
                                          disabled={compositionBusy}
                                          className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Retirer
                                        </button>
                                      </div>
                                    </li>
                                  ))}
                                </ul>
                              )}

                              <form
                                onSubmit={(event) => void handleAssignPlan(event, poste.poste_id)}
                                className="flex flex-col sm:flex-row sm:items-end gap-2 pt-1"
                              >
                                <div className="flex-1 min-w-0">
                                  <label
                                    htmlFor={`assign-plan-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    + Associer un plan de roulement
                                  </label>
                                  <select
                                    id={`assign-plan-${poste.poste_id}`}
                                    value={planState.plan_roulement_id}
                                    onChange={(event) =>
                                      updatePlanForm(poste.poste_id, {
                                        plan_roulement_id: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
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
                                    htmlFor={`plan-debut-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Début
                                  </label>
                                  <input
                                    id={`plan-debut-${poste.poste_id}`}
                                    type="date"
                                    required
                                    value={planState.date_debut}
                                    onChange={(event) =>
                                      updatePlanForm(poste.poste_id, {
                                        date_debut: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="rounded border border-slate-300 px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <div>
                                  <label
                                    htmlFor={`plan-fin-${poste.poste_id}`}
                                    className="block text-[11px] font-medium text-slate-600 mb-1"
                                  >
                                    Fin (opt.)
                                  </label>
                                  <input
                                    id={`plan-fin-${poste.poste_id}`}
                                    type="date"
                                    value={planState.date_fin}
                                    onChange={(event) =>
                                      updatePlanForm(poste.poste_id, {
                                        date_fin: event.target.value,
                                      })
                                    }
                                    disabled={compositionBusy}
                                    className="rounded border border-slate-300 px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  />
                                </div>

                                <button
                                  type="submit"
                                  disabled={compositionBusy || !planState.plan_roulement_id}
                                  className="inline-flex items-center justify-center gap-1 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                >
                                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Associer</span>
                                </button>
                              </form>

                              {poste.plans_roulement_historique.length > 0 && (
                                <div className="rounded-md border border-slate-200 bg-slate-50/80 p-2.5 space-y-1.5">
                                  <p className="text-[11px] font-semibold text-slate-500">
                                    Historique ({poste.plans_roulement_historique.length})
                                  </p>
                                  <ul className="divide-y divide-slate-200/70">
                                    {poste.plans_roulement_historique.map((plan) => (
                                      <li
                                        key={plan.affectation_id}
                                        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 py-1.5 text-[11px] text-slate-500"
                                      >
                                        <span>
                                          <span className="font-medium text-slate-600">
                                            {plan.nom}
                                          </span>{" "}
                                          — du {plan.date_debut} au {plan.date_fin ?? "—"}
                                        </span>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleRemovePlanAssignment(plan.affectation_id)
                                          }
                                          disabled={compositionBusy}
                                          className="self-start sm:self-center rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-500 hover:bg-red-50 hover:text-red-700 hover:border-red-200 disabled:cursor-not-allowed disabled:opacity-50"
                                        >
                                          Supprimer
                                        </button>
                                      </li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </div>

                            {/* Bloc Jours fériés (optionnel) */}
                            <div className="space-y-2 border-t border-slate-100 pt-3">
                              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                Jours fériés (optionnel)
                              </h4>

                              {poste.jours_feries.length > 0 && (
                                <div className="flex flex-wrap gap-1.5">
                                  {poste.jours_feries.map((jf) => (
                                    <span
                                      key={jf.id}
                                      className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs text-slate-700"
                                    >
                                      <span className="font-medium">{jf.nom}</span>
                                      <span className="font-mono text-[10px] text-slate-500">
                                        {jf.date}
                                      </span>
                                      <button
                                        type="button"
                                        onClick={() =>
                                          void handleDetachJourFerie(poste.poste_id, jf.id)
                                        }
                                        disabled={compositionBusy}
                                        aria-label={`Dissocier ${jf.nom}`}
                                        className="rounded-full p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
                                      >
                                        <X className="h-3 w-3" aria-hidden="true" />
                                      </button>
                                    </span>
                                  ))}
                                </div>
                              )}

                              {allJoursFeries.length === 0 ? (
                                <p className="text-xs text-slate-500">
                                  Aucun jour férié créé.{" "}
                                  <Link
                                    to="/admin/jours-feries"
                                    onClick={closeCompositionModal}
                                    className="font-semibold text-blue-700 underline hover:text-blue-800"
                                  >
                                    Gérer les jours fériés
                                  </Link>
                                </p>
                              ) : (
                                <div className="flex flex-col sm:flex-row gap-2">
                                  <select
                                    value={selectedJourFerieByPoste[poste.poste_id] ?? ""}
                                    onChange={(event) =>
                                      setSelectedJourFerieByPoste((prev) => ({
                                        ...prev,
                                        [poste.poste_id]: event.target.value,
                                      }))
                                    }
                                    disabled={compositionBusy || availableJfs.length === 0}
                                    aria-label={`Associer un jour férié au poste ${poste.code}`}
                                    className="flex-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                  >
                                    <option value="">
                                      {availableJfs.length === 0
                                        ? "Tous les jours fériés sont déjà associés"
                                        : "+ Associer un jour férié..."}
                                    </option>
                                    {availableJfs.map((jf) => (
                                      <option key={jf.id} value={jf.id}>
                                        {jf.nom} ({jf.date})
                                      </option>
                                    ))}
                                  </select>
                                  <button
                                    type="button"
                                    onClick={() => void handleAttachJourFerie(poste.poste_id)}
                                    disabled={
                                      compositionBusy || !selectedJourFerieByPoste[poste.poste_id]
                                    }
                                    className="inline-flex items-center justify-center gap-1 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                  >
                                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                    <span>Associer</span>
                                  </button>
                                </div>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                {/* Agents rattachés sans poste */}
                {composition.unassigned_agents.length > 0 && (
                  <section className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 space-y-2">
                    <h3 className="text-xs font-semibold text-amber-950">
                      Agents rattachés à l&apos;équipe sans poste affecté (
                      {composition.unassigned_agents.length})
                    </h3>
                    <ul className="flex flex-wrap gap-2">
                      {composition.unassigned_agents.map((ag) => (
                        <li
                          key={ag.id}
                          className="rounded-md border border-amber-200 bg-white px-2.5 py-1 text-xs text-amber-900"
                        >
                          <span className="font-mono">{ag.matricule}</span> — {ag.prenom} {ag.nom}{" "}
                          <span className="text-amber-700">({ag.role})</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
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
            ? `Voulez-vous vraiment supprimer l'équipe « ${deletingTeam.nom} » (${deletingTeam.code}) ?`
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
        onCloseEntity={handleCloseEquipe}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
