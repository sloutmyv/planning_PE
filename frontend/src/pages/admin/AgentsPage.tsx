import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowRightLeft,
  CheckCircle2,
  Info,
  Loader2,
  Plus,
  Search,
} from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createAgent,
  deleteAgent,
  detachAgentLinks,
  extractDeletionBlockContext,
  fetchAllPages,
  getTeamComposition,
  listAgentAffectations,
  listAgents,
  listDepartements,
  listEquipes,
  listServices,
  transferAgent,
  updateAgent,
  type AccesPlanning,
  type Agent,
  type AgentAffectation,
  type AgentPayload,
  type AgentTransferPayload,
  type DeletionBlockContext,
  type Departement,
  type Service,
  type Team,
  type TeamCompositionPoste,
  type TypeAgent,
  type UserStatut,
} from "../../lib/adminApi";
import { ApiError, type UserRole } from "../../lib/api";

const PAGE_SIZE = 20;

const STATUT_LABELS: Record<UserStatut, string> = {
  executant: "Agent",
  maitrise: "Maîtrise",
  encadrant: "Cadre",
};

const TYPE_AGENT_LABELS: Record<TypeAgent, string> = {
  enercal: "Enercal",
  externe: "Externe",
};

const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  cadre: "Cadre",
  manager: "Manager",
  agent: "Exécutant",
};

const ROLE_PLANNING_SCOPE: Record<UserRole, string> = {
  admin: "Accès interface d'administration (tous les services)",
  cadre: "Modification des plannings de tout son service",
  manager: "Modification des plannings de son équipe",
  agent: "Lecture seule sur le planning de son service",
};

const ACCES_PLANNING_LABELS: Record<AccesPlanning, string> = {
  lecture_seul: "Lecture seule",
  ecriture_equipe: "Écriture équipe",
  ecriture_service: "Écriture service",
  ecriture_tout: "Écriture globale",
};

interface AgentFormState {
  matricule: string;
  nom: string;
  prenom: string;
  email: string;
  telephone: string;
  role: UserRole;
  statut: UserStatut;
  type_agent: TypeAgent;
  service_id: string;
  departement_id: string;
  equipe_id: string;
  date_depart: string;
  is_active: boolean;
}

const INITIAL_FORM_STATE: AgentFormState = {
  matricule: "",
  nom: "",
  prenom: "",
  email: "",
  telephone: "",
  role: "agent",
  statut: "executant",
  type_agent: "enercal",
  service_id: "",
  departement_id: "",
  equipe_id: "",
  date_depart: "",
  is_active: true,
};

function getTodayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function addDaysIso(dateIso: string, days: number): string {
  const parts = dateIso.split("-").map(Number);
  const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + days));
  return dt.toISOString().slice(0, 10);
}

interface TransferFormState {
  date_effet: string;
  service_id: string;
  departement_id: string;
  equipe_id: string;
  equipe_poste_id: string;
}

const INITIAL_TRANSFER_FORM: TransferFormState = {
  date_effet: "",
  service_id: "",
  departement_id: "",
  equipe_id: "",
  equipe_poste_id: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

function parseOptionalId(value: string): number | null {
  const trimmed = value.trim();
  if (trimmed === "") {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [equipes, setEquipes] = useState<Team[]>([]);

  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [statutFilter, setStatutFilter] = useState<"" | UserStatut>("");
  const [typeFilter, setTypeFilter] = useState<"" | TypeAgent>("");
  const [includeDeparted, setIncludeDeparted] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingAgent, setEditingAgent] = useState<Agent | null>(null);
  const [form, setForm] = useState<AgentFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingAgent, setDeletingAgent] = useState<Agent | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const [transferringAgent, setTransferringAgent] = useState<Agent | null>(null);
  const [transferForm, setTransferForm] = useState<TransferFormState>(INITIAL_TRANSFER_FORM);
  const [transferAffectations, setTransferAffectations] = useState<AgentAffectation[]>([]);
  const [transferAffectationsLoading, setTransferAffectationsLoading] = useState(false);
  const [transferPostes, setTransferPostes] = useState<TeamCompositionPoste[]>([]);
  const [transferPostesLoading, setTransferPostesLoading] = useState(false);
  const [transferError, setTransferError] = useState<string | null>(null);
  const [isTransferring, setIsTransferring] = useState(false);
  const [refError, setRefError] = useState<string | null>(null);

  const loadReferences = useCallback(async () => {
    const [servicesRes, deptsRes, equipesRes] = await Promise.allSettled([
      fetchAllPages(
        (pageNum, pageSize) => listServices({ page: pageNum, page_size: pageSize }),
        200,
      ),
      fetchAllPages(
        (pageNum, pageSize) => listDepartements({ page: pageNum, page_size: pageSize }),
        200,
      ),
      fetchAllPages(
        (pageNum, pageSize) => listEquipes({ page: pageNum, page_size: pageSize }),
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
    setRefError(
      failures.length > 0
        ? `Impossible de charger les référentiels : ${failures.join(", ")}.`
        : null,
    );
  }, []);

  useEffect(() => {
    void loadReferences();
  }, [loadReferences]);

  const fetchAgents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listAgents({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        statut: statutFilter || undefined,
        type_agent: typeFilter || undefined,
        include_departed: includeDeparted,
      });
      setAgents(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des agents."));
    } finally {
      setLoading(false);
    }
  }, [page, search, statutFilter, typeFilter, includeDeparted]);

  useEffect(() => {
    void fetchAgents();
  }, [fetchAgents]);

  const deptById = useMemo(() => {
    const map = new Map<number, Departement>();
    for (const dept of departements) {
      map.set(dept.id, dept);
    }
    return map;
  }, [departements]);

  const filteredDepartements = useMemo(() => {
    if (!form.service_id) {
      return departements;
    }
    const serviceId = Number(form.service_id);
    return departements.filter((dept) => dept.service_id === serviceId);
  }, [departements, form.service_id]);

  const filteredEquipes = useMemo(() => {
    if (form.departement_id) {
      const deptId = Number(form.departement_id);
      return equipes.filter((eq) => eq.departement_id === deptId);
    }
    if (form.service_id) {
      const serviceId = Number(form.service_id);
      return equipes.filter((eq) => {
        const eqServiceId = eq.service_id ?? deptById.get(eq.departement_id)?.service_id;
        return eqServiceId === serviceId;
      });
    }
    return equipes;
  }, [equipes, deptById, form.departement_id, form.service_id]);

  const transferFilteredDepartements = useMemo(() => {
    if (!transferForm.service_id) {
      return [];
    }
    const serviceId = Number(transferForm.service_id);
    return departements.filter((dept) => dept.service_id === serviceId);
  }, [departements, transferForm.service_id]);

  const transferFilteredEquipes = useMemo(() => {
    if (transferForm.departement_id) {
      const deptId = Number(transferForm.departement_id);
      return equipes.filter((eq) => eq.departement_id === deptId);
    }
    if (!transferForm.service_id) {
      return [];
    }
    const serviceId = Number(transferForm.service_id);
    const serviceDeptIds = new Set(transferFilteredDepartements.map((dept) => dept.id));
    return equipes.filter(
      (eq) => eq.service_id === serviceId || serviceDeptIds.has(eq.departement_id),
    );
  }, [equipes, transferFilteredDepartements, transferForm.departement_id, transferForm.service_id]);

  const openTransferModal = (agent: Agent) => {
    void loadReferences();
    const today = getTodayIso();
    setSuccessMessage(null);
    setTransferringAgent(agent);
    setTransferForm({
      date_effet: today,
      service_id: "",
      departement_id: "",
      equipe_id: "",
      equipe_poste_id: "",
    });
    setTransferAffectations([]);
    setTransferPostes([]);
    setTransferError(null);
    setTransferAffectationsLoading(true);

    void listAgentAffectations(agent.id)
      .then((items) => {
        setTransferAffectations(items);
        const currentOrFuture = items.filter(
          (aff) => aff.active || aff.date_fin === null || aff.date_fin >= today,
        );
        let suggestedDate = today;
        for (const aff of currentOrFuture) {
          if (aff.date_debut >= today) {
            const nextDay = addDaysIso(aff.date_debut, 1);
            if (nextDay > suggestedDate) {
              suggestedDate = nextDay;
            }
          }
        }
        setTransferForm((prev) => ({ ...prev, date_effet: suggestedDate }));
      })
      .catch((err) => {
        setTransferError(
          getErrorMessage(err, "Impossible de charger les affectations de l'agent."),
        );
      })
      .finally(() => {
        setTransferAffectationsLoading(false);
      });
  };

  const closeTransferModal = () => {
    if (isTransferring) {
      return;
    }
    setTransferringAgent(null);
    setTransferForm(INITIAL_TRANSFER_FORM);
    setTransferAffectations([]);
    setTransferPostes([]);
    setTransferError(null);
  };

  const handleTransferServiceChange = (serviceId: string) => {
    setTransferPostes([]);
    setTransferForm((prev) => ({
      ...prev,
      service_id: serviceId,
      departement_id: "",
      equipe_id: "",
      equipe_poste_id: "",
    }));
  };

  const handleTransferDepartementChange = (departementId: string) => {
    setTransferPostes([]);
    setTransferForm((prev) => ({
      ...prev,
      departement_id: departementId,
      equipe_id: "",
      equipe_poste_id: "",
    }));
  };

  const handleTransferEquipeChange = (equipeId: string) => {
    setTransferForm((prev) => ({
      ...prev,
      equipe_id: equipeId,
      equipe_poste_id: "",
    }));
    setTransferPostes([]);
    const parsedId = parseOptionalId(equipeId);
    if (!parsedId) {
      return;
    }
    setTransferPostesLoading(true);
    void getTeamComposition(parsedId)
      .then((comp) => {
        setTransferPostes([...comp.postes].sort((a, b) => a.ordre - b.ordre));
      })
      .catch(() => {
        setTransferPostes([]);
      })
      .finally(() => {
        setTransferPostesLoading(false);
      });
  };

  const handleTransferSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!transferringAgent) {
      return;
    }
    setTransferError(null);

    const serviceId = parseOptionalId(transferForm.service_id);
    if (!serviceId) {
      setTransferError("Veuillez sélectionner un nouveau service.");
      return;
    }
    if (!transferForm.date_effet.trim()) {
      setTransferError("Veuillez renseigner la date d'effet.");
      return;
    }

    const selectedEpId = parseOptionalId(transferForm.equipe_poste_id);
    const selectedEp = selectedEpId
      ? transferPostes.find((p) => p.id === selectedEpId)
      : undefined;

    const payload: AgentTransferPayload = {
      service_id: serviceId,
      departement_id: parseOptionalId(transferForm.departement_id),
      equipe_id: parseOptionalId(transferForm.equipe_id),
      equipe_poste_id: selectedEp ? selectedEp.id : null,
      poste_id: selectedEp ? selectedEp.poste_id : null,
      date_effet: transferForm.date_effet.trim(),
    };

    setIsTransferring(true);
    try {
      const result = await transferAgent(transferringAgent.id, payload);
      setTransferringAgent(null);
      setTransferForm(INITIAL_TRANSFER_FORM);
      setTransferAffectations([]);
      setTransferPostes([]);
      setSuccessMessage(
        result.effective_immediately
          ? "Mutation enregistrée."
          : `Mutation planifiée au ${payload.date_effet}.`,
      );
      await fetchAgents();
    } catch (err) {
      setTransferError(getErrorMessage(err, "Impossible d'enregistrer la mutation."));
    } finally {
      setIsTransferring(false);
    }
  };

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleStatutFilterChange = (value: string) => {
    setStatutFilter(value as "" | UserStatut);
    setPage(1);
  };

  const handleTypeFilterChange = (value: string) => {
    setTypeFilter(value as "" | TypeAgent);
    setPage(1);
  };

  const handleIncludeDepartedChange = (checked: boolean) => {
    setIncludeDeparted(checked);
    setPage(1);
  };

  const openCreateModal = () => {
    void loadReferences();
    setEditingAgent(null);
    setForm(INITIAL_FORM_STATE);
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (agent: Agent) => {
    void loadReferences();
    setEditingAgent(agent);
    setForm({
      matricule: agent.matricule,
      nom: agent.nom,
      prenom: agent.prenom,
      email: agent.email ?? "",
      telephone: agent.telephone ?? "",
      role: agent.role,
      statut: agent.statut,
      type_agent: agent.type_agent,
      service_id: agent.service_id !== null ? String(agent.service_id) : "",
      departement_id: agent.departement_id !== null ? String(agent.departement_id) : "",
      equipe_id: agent.equipe_id !== null ? String(agent.equipe_id) : "",
      date_depart: agent.date_depart ?? "",
      is_active: agent.is_active,
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingAgent(null);
    setFormError(null);
  };

  const handleServiceChange = (serviceId: string) => {
    setForm((prev) => {
      const nextDeptId =
        prev.departement_id &&
        serviceId &&
        !departements.some(
          (d) => String(d.id) === prev.departement_id && String(d.service_id) === serviceId,
        )
          ? ""
          : prev.departement_id;
      const selectedTeam = prev.equipe_id
        ? equipes.find((e) => String(e.id) === prev.equipe_id)
        : undefined;
      const selectedTeamServiceId = selectedTeam
        ? (selectedTeam.service_id ?? deptById.get(selectedTeam.departement_id)?.service_id)
        : undefined;
      const nextEquipeId =
        prev.equipe_id &&
        ((nextDeptId && selectedTeam && String(selectedTeam.departement_id) !== nextDeptId) ||
          (serviceId &&
            selectedTeamServiceId !== undefined &&
            String(selectedTeamServiceId) !== serviceId))
          ? ""
          : prev.equipe_id;
      return {
        ...prev,
        service_id: serviceId,
        departement_id: nextDeptId,
        equipe_id: nextEquipeId,
      };
    });
  };

  const handleDepartementChange = (departementId: string) => {
    setForm((prev) => {
      const dept = departementId ? deptById.get(Number(departementId)) : undefined;
      const nextServiceId =
        !prev.service_id && dept ? String(dept.service_id) : prev.service_id;
      const nextEquipeId =
        prev.equipe_id &&
        departementId &&
        !equipes.some(
          (e) => String(e.id) === prev.equipe_id && String(e.departement_id) === departementId,
        )
          ? ""
          : prev.equipe_id;
      return {
        ...prev,
        service_id: nextServiceId,
        departement_id: departementId,
        equipe_id: nextEquipeId,
      };
    });
  };

  const handleEquipeChange = (equipeId: string) => {
    setForm((prev) => {
      if (!equipeId) {
        return { ...prev, equipe_id: "" };
      }
      const team = equipes.find((e) => String(e.id) === equipeId);
      if (!team) {
        return { ...prev, equipe_id: equipeId };
      }
      const dept = deptById.get(team.departement_id);
      const nextDeptId = prev.departement_id || String(team.departement_id);
      const teamServiceId = team.service_id ?? dept?.service_id;
      const nextServiceId =
        prev.service_id || (teamServiceId !== undefined ? String(teamServiceId) : "");
      return {
        ...prev,
        service_id: nextServiceId,
        departement_id: nextDeptId,
        equipe_id: equipeId,
      };
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const matricule = form.matricule.trim();
    const nom = form.nom.trim();
    const prenom = form.prenom.trim();

    if (!matricule || !nom || !prenom) {
      setFormError("Veuillez renseigner le matricule, le nom et le prénom.");
      return;
    }

    const payload: AgentPayload = {
      matricule,
      nom,
      prenom,
      email: form.email.trim() === "" ? null : form.email.trim(),
      telephone: form.telephone.trim() === "" ? null : form.telephone.trim(),
      role: form.role,
      statut: form.statut,
      type_agent: form.type_agent,
      date_depart: form.date_depart.trim() === "" ? null : form.date_depart.trim(),
      service_id: parseOptionalId(form.service_id),
      departement_id: parseOptionalId(form.departement_id),
      equipe_id: parseOptionalId(form.equipe_id),
      is_active: form.is_active,
    };

    setIsSubmitting(true);
    try {
      if (editingAgent) {
        await updateAgent(editingAgent.id, payload);
      } else {
        await createAgent(payload);
      }
      setIsModalOpen(false);
      setEditingAgent(null);
      await fetchAgents();
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (agent: Agent) => {
    setDeletingAgent(agent);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingAgent(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleAfterDelete = async () => {
    setDeletingAgent(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (agents.length === 1 && page > 1) {
      setPage(page - 1);
    } else {
      await fetchAgents();
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingAgent) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteAgent(deletingAgent.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer cet agent."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleCloseAgent = async () => {
    if (!deletingAgent) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await updateAgent(deletingAgent.id, {
        matricule: deletingAgent.matricule,
        nom: deletingAgent.nom,
        prenom: deletingAgent.prenom,
        email: deletingAgent.email,
        telephone: deletingAgent.telephone,
        role: deletingAgent.role,
        statut: deletingAgent.statut,
        type_agent: deletingAgent.type_agent,
        date_depart: getTodayIso(),
        service_id: deletingAgent.service_id,
        departement_id: deletingAgent.departement_id,
        equipe_id: deletingAgent.equipe_id,
        is_active: false,
      });
      await handleAfterDelete();
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de clôturer cet agent."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (_targetId: number | null) => {
    if (!deletingAgent) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachAgentLinks(deletingAgent.id);
      await deleteAgent(deletingAgent.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(
        getErrorMessage(err, "Impossible de détacher les liens et supprimer cet agent."),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Agents</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des collaborateurs, de leur rôle planning et de leur rattachement.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouvel agent</span>
        </button>
      </div>

      {/* Barre de filtres */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-col lg:flex-row lg:items-center gap-3">
          <div className="relative flex-1 max-w-md">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(event) => handleSearchChange(event.target.value)}
              placeholder="Rechercher par matricule, nom, prénom ou email..."
              aria-label="Rechercher un agent"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <select
            value={statutFilter}
            onChange={(event) => handleStatutFilterChange(event.target.value)}
            aria-label="Filtrer par statut"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les statuts</option>
            {(Object.keys(STATUT_LABELS) as UserStatut[]).map((statut) => (
              <option key={statut} value={statut}>
                {STATUT_LABELS[statut]}
              </option>
            ))}
          </select>

          <select
            value={typeFilter}
            onChange={(event) => handleTypeFilterChange(event.target.value)}
            aria-label="Filtrer par type"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les types</option>
            <option value="enercal">Enercal</option>
            <option value="externe">Externe</option>
          </select>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={includeDeparted}
              onChange={(event) => handleIncludeDepartedChange(event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Afficher agents masqués (partis)</span>
          </label>
        </div>
      </div>

      {successMessage && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          <CheckCircle2
            className="h-4 w-4 mt-0.5 shrink-0 text-emerald-600"
            aria-hidden="true"
          />
          <span>{successMessage}</span>
        </div>
      )}

      {refError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-amber-600" aria-hidden="true" />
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
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Matricule
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Nom &amp; Prénom
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Statut / Type
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Rôle / Accès planning
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Rattachement
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Départ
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
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des agents...</span>
                    </span>
                  </td>
                </tr>
              ) : agents.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                    Aucun agent trouvé.
                  </td>
                </tr>
              ) : (
                agents.map((agent) => {
                  const isDeparted = Boolean(agent.date_depart);
                  const subAttachmentParts = [agent.departement_nom, agent.equipe_nom].filter(
                    (part): part is string => Boolean(part),
                  );
                  const hasAttachment = Boolean(agent.service_nom) || subAttachmentParts.length > 0;

                  return (
                    <tr
                      key={agent.id}
                      className={`hover:bg-slate-50/80 transition-colors ${
                        isDeparted ? "bg-slate-50/60 text-slate-500" : ""
                      }`}
                    >
                      <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap font-mono text-xs">
                        {agent.matricule}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex items-center gap-2 font-medium text-slate-900">
                          <span>
                            {agent.nom} {agent.prenom}
                          </span>
                          {agent.is_vacant_placeholder && (
                            <span className="inline-flex items-center rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20">
                              Système · Poste Vacant
                            </span>
                          )}
                        </div>
                        {agent.email && (
                          <div className="text-xs text-slate-500">{agent.email}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="text-slate-900">{STATUT_LABELS[agent.statut]}</div>
                        <div className="text-xs text-slate-500">
                          {TYPE_AGENT_LABELS[agent.type_agent]}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="font-medium text-slate-900">
                          {ROLE_LABELS[agent.role]}
                        </div>
                        <div className="text-xs text-slate-500">
                          {ACCES_PLANNING_LABELS[agent.acces_planning]}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {!hasAttachment ? (
                          <span className="text-slate-400">—</span>
                        ) : (
                          <div>
                            <div className="font-medium text-slate-900">
                              {agent.service_nom ?? "—"}
                            </div>
                            {subAttachmentParts.length > 0 && (
                              <div className="text-xs text-slate-500">
                                {subAttachmentParts.join(" · ")}
                              </div>
                            )}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {agent.date_depart ? (
                          <span className="inline-flex items-center rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            {agent.date_depart}
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          {!agent.is_vacant_placeholder && (
                            <button
                              type="button"
                              onClick={() => openTransferModal(agent)}
                              title="Mutation / Changer de service"
                              aria-label="Mutation / Changer de service"
                              className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-indigo-50 hover:text-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                            >
                              <ArrowRightLeft className="h-4 w-4" aria-hidden="true" />
                            </button>
                          )}
                          <EditIconButton onClick={() => openEditModal(agent)} />
                          {!agent.is_vacant_placeholder && (
                            <DeleteIconButton onClick={() => openDeleteDialog(agent)} />
                          )}
                        </div>
                      </td>
                    </tr>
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
        title={editingAgent ? "Modifier l'agent" : "Nouvel agent"}
        size="lg"
      >
        <form onSubmit={handleSubmit} className="space-y-6">
          {formError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{formError}</span>
            </div>
          )}

          {/* Section 1 : Identité */}
          <fieldset className="space-y-4 rounded-lg border border-slate-200 p-4">
            <legend className="px-2 text-sm font-semibold text-slate-900">1. Identité</legend>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="agent-matricule"
                  className="block text-sm font-medium text-slate-700"
                >
                  Matricule <span className="text-red-600">*</span>
                </label>
                <input
                  id="agent-matricule"
                  type="text"
                  required
                  maxLength={50}
                  value={form.matricule}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, matricule: event.target.value }))
                  }
                  placeholder="Ex. AG001"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="agent-nom" className="block text-sm font-medium text-slate-700">
                  Nom <span className="text-red-600">*</span>
                </label>
                <input
                  id="agent-nom"
                  type="text"
                  required
                  maxLength={100}
                  value={form.nom}
                  onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
                  placeholder="Ex. Dupont"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="agent-prenom" className="block text-sm font-medium text-slate-700">
                  Prénom <span className="text-red-600">*</span>
                </label>
                <input
                  id="agent-prenom"
                  type="text"
                  required
                  maxLength={100}
                  value={form.prenom}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, prenom: event.target.value }))
                  }
                  placeholder="Ex. Jean"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label htmlFor="agent-email" className="block text-sm font-medium text-slate-700">
                  Email
                </label>
                <input
                  id="agent-email"
                  type="email"
                  maxLength={255}
                  value={form.email}
                  onChange={(event) => setForm((prev) => ({ ...prev, email: event.target.value }))}
                  placeholder="Ex. j.dupont@planning-pe.local"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="agent-telephone"
                  className="block text-sm font-medium text-slate-700"
                >
                  Téléphone
                </label>
                <input
                  id="agent-telephone"
                  type="tel"
                  maxLength={30}
                  value={form.telephone}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, telephone: event.target.value }))
                  }
                  placeholder="Ex. +687 24 00 00"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>
          </fieldset>

          {/* Section 2 : Rôle & droits */}
          <fieldset className="space-y-4 rounded-lg border border-slate-200 p-4">
            <legend className="px-2 text-sm font-semibold text-slate-900">
              2. Rôle &amp; accès planning
            </legend>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1.5">
                <label htmlFor="agent-role" className="block text-sm font-medium text-slate-700">
                  Rôle
                </label>
                <select
                  id="agent-role"
                  value={form.role}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, role: event.target.value as UserRole }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  {(Object.keys(ROLE_LABELS) as UserRole[]).map((role) => (
                    <option key={role} value={role}>
                      {ROLE_LABELS[role]}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="agent-statut" className="block text-sm font-medium text-slate-700">
                  Statut
                </label>
                <select
                  id="agent-statut"
                  value={form.statut}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, statut: event.target.value as UserStatut }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  {(Object.keys(STATUT_LABELS) as UserStatut[]).map((statut) => (
                    <option key={statut} value={statut}>
                      {STATUT_LABELS[statut]}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="agent-type" className="block text-sm font-medium text-slate-700">
                  Type d&apos;agent
                </label>
                <select
                  id="agent-type"
                  value={form.type_agent}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, type_agent: event.target.value as TypeAgent }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  {(Object.keys(TYPE_AGENT_LABELS) as TypeAgent[]).map((typeAgent) => (
                    <option key={typeAgent} value={typeAgent}>
                      {TYPE_AGENT_LABELS[typeAgent]}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2.5 text-xs text-slate-700 border border-slate-200/80">
              <Info className="h-4 w-4 mt-0.5 shrink-0 text-blue-600" aria-hidden="true" />
              <span>
                <span className="font-semibold">Accès planning associé :</span>{" "}
                {ROLE_PLANNING_SCOPE[form.role]}
              </span>
            </div>
          </fieldset>

          {/* Section 3 : Rattachement & départ */}
          <fieldset className="space-y-4 rounded-lg border border-slate-200 p-4">
            <legend className="px-2 text-sm font-semibold text-slate-900">
              3. Rattachement &amp; départ
            </legend>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1.5">
                <label htmlFor="agent-service" className="block text-sm font-medium text-slate-700">
                  Service
                </label>
                <select
                  id="agent-service"
                  value={form.service_id}
                  onChange={(event) => handleServiceChange(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">— Aucun service —</option>
                  {services.map((service) => (
                    <option key={service.id} value={service.id}>
                      {service.nom} ({service.code})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="agent-departement"
                  className="block text-sm font-medium text-slate-700"
                >
                  Département
                </label>
                <select
                  id="agent-departement"
                  value={form.departement_id}
                  onChange={(event) => handleDepartementChange(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">— Aucun département —</option>
                  {filteredDepartements.map((dept) => (
                    <option key={dept.id} value={dept.id}>
                      {!form.service_id && dept.service_nom ? `${dept.service_nom} — ` : ""}
                      {dept.nom} ({dept.code})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="agent-equipe" className="block text-sm font-medium text-slate-700">
                  Équipe
                </label>
                <select
                  id="agent-equipe"
                  value={form.equipe_id}
                  onChange={(event) => handleEquipeChange(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  <option value="">— Aucune équipe —</option>
                  {filteredEquipes.map((team) => {
                    const dept = deptById.get(team.departement_id);
                    const deptLabel = team.departement_nom ?? dept?.nom ?? null;
                    const serviceLabel =
                      team.service_nom ?? dept?.service_nom ?? null;
                    const context = !form.departement_id
                      ? [deptLabel, !form.service_id ? serviceLabel : null]
                          .filter(Boolean)
                          .join(" · ")
                      : "";
                    return (
                      <option key={team.id} value={team.id}>
                        {team.nom}
                        {context ? ` (${context})` : ""}
                      </option>
                    );
                  })}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
              <div className="space-y-1.5">
                <label
                  htmlFor="agent-date-depart"
                  className="block text-sm font-medium text-slate-700"
                >
                  Date de départ
                </label>
                <input
                  id="agent-date-depart"
                  type="date"
                  value={form.date_depart}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, date_depart: event.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none sm:mt-6">
                <input
                  type="checkbox"
                  checked={form.is_active}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, is_active: event.target.checked }))
                  }
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                />
                <span>Compte actif</span>
              </label>
            </div>
          </fieldset>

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
              <span>{editingAgent ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal Mutation / Changer de service */}
      <Modal
        isOpen={transferringAgent !== null}
        onClose={closeTransferModal}
        title="Mutation / Changer de service"
        size="md"
      >
        {transferringAgent && (
          <form onSubmit={handleTransferSubmit} className="space-y-4">
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm">
              <div className="font-semibold text-slate-900">
                <span className="font-mono text-xs text-slate-500 mr-1.5">
                  {transferringAgent.matricule}
                </span>
                — {transferringAgent.prenom} {transferringAgent.nom}
              </div>
              <div className="mt-0.5 text-xs text-slate-600">
                Rattachement actuel :{" "}
                {[
                  transferringAgent.service_nom,
                  transferringAgent.departement_nom,
                  transferringAgent.equipe_nom,
                ]
                  .filter((part): part is string => Boolean(part))
                  .join(" · ") || "Aucun rattachement"}
              </div>
            </div>

            <div className="space-y-1.5">
              <p className="text-xs font-semibold text-slate-700">
                Affectations en cours / à venir
              </p>
              {transferAffectationsLoading ? (
                <div className="inline-flex items-center gap-2 text-xs text-slate-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Chargement des affectations...</span>
                </div>
              ) : (() => {
                const today = getTodayIso();
                const currentOrFuture = transferAffectations.filter(
                  (aff) => aff.active || aff.date_fin === null || aff.date_fin >= today,
                );
                const history = transferAffectations.filter(
                  (aff) => !aff.active && aff.date_fin !== null && aff.date_fin < today,
                );
                return (
                  <div className="space-y-2">
                    {currentOrFuture.length === 0 ? (
                      <p className="text-xs text-slate-500">
                        Aucune affectation de poste en cours ou à venir.
                      </p>
                    ) : (
                      <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white text-xs">
                        {currentOrFuture.map((aff) => (
                          <li key={aff.id} className="px-3 py-2">
                            <span className="font-medium text-slate-900">
                              {aff.service_nom} · {aff.departement_nom} · {aff.equipe_nom}
                            </span>{" "}
                            — {aff.poste_nom}{" "}
                            <span className="text-slate-500">
                              ({aff.date_debut} → {aff.date_fin ?? "en cours"})
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {history.length > 0 && (
                      <details className="text-xs text-slate-500">
                        <summary className="cursor-pointer font-medium hover:text-slate-700">
                          Historique ({history.length})
                        </summary>
                        <ul className="mt-1 space-y-1 pl-2 border-l border-slate-200">
                          {history.map((aff) => (
                            <li key={aff.id}>
                              {aff.service_nom} · {aff.equipe_nom} — {aff.poste_nom} (
                              {aff.date_debut} → {aff.date_fin})
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </div>
                );
              })()}
            </div>

            {transferError && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
              >
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
                <span>{transferError}</span>
              </div>
            )}

            <div className="space-y-1.5">
              <label
                htmlFor="transfer-date-effet"
                className="block text-sm font-medium text-slate-700"
              >
                Date d&apos;effet <span className="text-red-600">*</span>
              </label>
              <input
                id="transfer-date-effet"
                type="date"
                required
                value={transferForm.date_effet}
                onChange={(event) =>
                  setTransferForm((prev) => ({ ...prev, date_effet: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="transfer-service"
                className="block text-sm font-medium text-slate-700"
              >
                Nouveau service <span className="text-red-600">*</span>
              </label>
              <select
                id="transfer-service"
                required
                value={transferForm.service_id}
                onChange={(event) => handleTransferServiceChange(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un service...</option>
                {services.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.nom} ({service.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="transfer-departement"
                className="block text-sm font-medium text-slate-700"
              >
                Département
              </label>
              <select
                id="transfer-departement"
                value={transferForm.departement_id}
                onChange={(event) => handleTransferDepartementChange(event.target.value)}
                disabled={!transferForm.service_id}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-50 disabled:text-slate-400"
              >
                <option value="">— Aucun département —</option>
                {transferFilteredDepartements.map((dept) => (
                  <option key={dept.id} value={dept.id}>
                    {dept.nom} ({dept.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="transfer-equipe"
                className="block text-sm font-medium text-slate-700"
              >
                Équipe
              </label>
              <select
                id="transfer-equipe"
                value={transferForm.equipe_id}
                onChange={(event) => handleTransferEquipeChange(event.target.value)}
                disabled={!transferForm.service_id}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-50 disabled:text-slate-400"
              >
                <option value="">— Aucune équipe —</option>
                {transferFilteredEquipes.map((team) => (
                  <option key={team.id} value={team.id}>
                    {team.nom}
                    {!transferForm.departement_id && team.departement_nom
                      ? ` (${team.departement_nom})`
                      : ""}
                  </option>
                ))}
              </select>
            </div>

            {transferForm.equipe_id && (
              <div className="space-y-1.5">
                <label
                  htmlFor="transfer-poste"
                  className="block text-sm font-medium text-slate-700"
                >
                  Poste
                </label>
                <select
                  id="transfer-poste"
                  value={transferForm.equipe_poste_id}
                  onChange={(event) =>
                    setTransferForm((prev) => ({
                      ...prev,
                      equipe_poste_id: event.target.value,
                    }))
                  }
                  disabled={transferPostesLoading}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-50 disabled:text-slate-400"
                >
                  <option value="">
                    {transferPostesLoading ? "Chargement des postes..." : "— Aucun poste —"}
                  </option>
                  {(() => {
                    const counts = new Map<number, number>();
                    for (const p of transferPostes) {
                      counts.set(p.poste_id, (counts.get(p.poste_id) ?? 0) + 1);
                    }
                    const seen = new Map<number, number>();
                    return transferPostes.map((poste) => {
                      const activeAgents = poste.agents.filter((ag) => ag.active);
                      const isDup = (counts.get(poste.poste_id) ?? 1) > 1;
                      const idx = (seen.get(poste.poste_id) ?? 0) + 1;
                      seen.set(poste.poste_id, idx);
                      const nameLabel = isDup
                        ? `${poste.nom} #${idx} (ordre ${poste.ordre})`
                        : poste.nom;
                      const occupancy =
                        activeAgents.length === 0
                          ? "(Vacant)"
                          : `(Occupé par ${activeAgents.map((ag) => `${ag.prenom} ${ag.nom}`).join(", ")})`;
                      return (
                        <option key={poste.id} value={poste.id}>
                          {nameLabel} {occupancy}
                        </option>
                      );
                    });
                  })()}
                </select>
              </div>
            )}

            <div className="flex items-start gap-2 rounded-lg border border-blue-200/80 bg-blue-50/70 px-3 py-2.5 text-xs text-blue-900">
              <Info className="h-4 w-4 mt-0.5 shrink-0 text-blue-600" aria-hidden="true" />
              <span>
                L&apos;ancienne affectation sera automatiquement clôturée à la veille de la date
                d&apos;effet afin de conserver l&apos;historique dans l&apos;ancien service. La{" "}
                <span className="font-mono">date_depart</span> reste réservée aux départs de
                l&apos;entreprise.
              </span>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={closeTransferModal}
                disabled={isTransferring}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Annuler
              </button>
              <button
                type="submit"
                disabled={isTransferring}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isTransferring && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                <span>Valider la mutation</span>
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingAgent !== null}
        title="Supprimer l'agent"
        message={
          deletingAgent
            ? `Voulez-vous vraiment supprimer l'agent « ${deletingAgent.nom} ${deletingAgent.prenom} » (${deletingAgent.matricule}) ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        allowDetachWithoutTarget
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
        onCloseEntity={handleCloseAgent}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
