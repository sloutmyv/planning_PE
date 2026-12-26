import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Plus, Search } from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  extractDeletionBlockContext,
  fetchAllPages,
  listAgents,
  listServices,
  type Agent,
  type DeletionBlockContext,
  type Service,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";
import {
  createAffectationAgentChambre,
  createChambre,
  deleteAffectationAgentChambre,
  deleteChambre,
  listAffectationsAgentChambre,
  listChambres,
  updateAffectationAgentChambre,
  updateChambre,
  type AffectationAgentChambre,
  type AffectationAgentChambreStatus,
  type Chambre,
} from "../../lib/baseVieApi";

const PAGE_SIZE = 20;

type BaseVieTab = "chambres" | "affectations";

interface TabDefinition {
  id: BaseVieTab;
  label: string;
}

const BASE_VIE_TABS: TabDefinition[] = [
  { id: "chambres", label: "Chambres" },
  { id: "affectations", label: "Affectations Agents → Chambres" },
];

const STATUS_BADGE_CONFIG: Record<
  AffectationAgentChambreStatus,
  { label: string; className: string }
> = {
  active: {
    label: "En cours",
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
  },
  upcoming: {
    label: "À venir",
    className: "border-blue-200 bg-blue-50 text-blue-700",
  },
  past: {
    label: "Passée",
    className: "border-slate-200 bg-slate-100 text-slate-600",
  },
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

function formatDateFr(iso: string | null): string {
  if (!iso) {
    return "—";
  }
  const parts = iso.split("-");
  if (parts.length !== 3) {
    return iso;
  }
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function isVacantAgent(agent: Agent): boolean {
  return (
    agent.is_vacant_placeholder === true ||
    agent.matricule.toUpperCase() === "POSTE_VACANT"
  );
}

interface ChambreFormState {
  service_id: string;
  nom: string;
  actif: boolean;
}

interface AffectationFormState {
  service_id: string;
  user_id: string;
  chambre_id: string;
  date_debut: string;
  date_fin: string;
}

export default function BaseVieAdminPage() {
  const [activeTab, setActiveTab] = useState<BaseVieTab>("chambres");

  // Référentiels communs
  const [services, setServices] = useState<Service[]>([]);
  const [allChambres, setAllChambres] = useState<Chambre[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [refError, setRefError] = useState<string | null>(null);

  const serviceNameById = useMemo(() => {
    const map = new Map<number, string>();
    for (const s of services) {
      map.set(s.id, s.nom);
    }
    return map;
  }, [services]);

  const chambreById = useMemo(() => {
    const map = new Map<number, Chambre>();
    for (const c of allChambres) {
      map.set(c.id, c);
    }
    return map;
  }, [allChambres]);

  const selectableAgents = useMemo(
    () => agents.filter((agent) => !isVacantAgent(agent)),
    [agents],
  );

  const loadReferenceData = useCallback(async () => {
    const [svcRes, agRes, chRes] = await Promise.allSettled([
      fetchAllPages((page, pageSize) => listServices({ page, page_size: pageSize }), 200),
      fetchAllPages(
        (page, pageSize) =>
          listAgents({ page, page_size: pageSize, include_departed: false }),
        200,
      ),
      fetchAllPages((page, pageSize) => listChambres({ page, page_size: pageSize }), 200),
    ]);

    const errors: string[] = [];
    if (svcRes.status === "fulfilled") {
      setServices(svcRes.value);
    } else {
      errors.push(
        `Services : ${getErrorMessage(svcRes.reason, "chargement impossible")}`,
      );
    }
    if (agRes.status === "fulfilled") {
      setAgents(agRes.value);
    } else {
      errors.push(
        `Agents : ${getErrorMessage(agRes.reason, "chargement impossible")}`,
      );
    }
    if (chRes.status === "fulfilled") {
      setAllChambres(chRes.value);
    } else {
      errors.push(
        `Chambres : ${getErrorMessage(chRes.reason, "chargement impossible")}`,
      );
    }
    setRefError(errors.length > 0 ? errors.join(" • ") : null);
  }, []);

  const loadAllChambres = useCallback(async () => {
    try {
      const items = await fetchAllPages(
        (page, pageSize) => listChambres({ page, page_size: pageSize }),
        200,
      );
      setAllChambres(items);
    } catch (err) {
      setRefError(
        `Chambres : ${getErrorMessage(err, "chargement impossible")}`,
      );
    }
  }, []);

  useEffect(() => {
    void loadReferenceData();
  }, [loadReferenceData]);

  // -------------------------------------------------------------------------
  // Onglet 1 : Chambres
  // -------------------------------------------------------------------------
  const [chambres, setChambres] = useState<Chambre[]>([]);
  const [chambresTotal, setChambresTotal] = useState(0);
  const [chambresPage, setChambresPage] = useState(1);
  const [chambresPages, setChambresPages] = useState(1);
  const [chambresLoading, setChambresLoading] = useState(true);
  const [chambresError, setChambresError] = useState<string | null>(null);
  const [chambresServiceFilter, setChambresServiceFilter] = useState("");
  const [chambresSearch, setChambresSearch] = useState("");
  const [chambresActifFilter, setChambresActifFilter] = useState<"" | "true" | "false">("");

  const [chambreModalOpen, setChambreModalOpen] = useState(false);
  const [editingChambre, setEditingChambre] = useState<Chambre | null>(null);
  const [chambreForm, setChambreForm] = useState<ChambreFormState>({
    service_id: "",
    nom: "",
    actif: true,
  });
  const [chambreFormError, setChambreFormError] = useState<string | null>(null);
  const [chambreSubmitting, setChambreSubmitting] = useState(false);

  const [deletingChambre, setDeletingChambre] = useState<Chambre | null>(null);
  const [deleteChambreError, setDeleteChambreError] = useState<string | null>(null);
  const [deleteChambreBlocked, setDeleteChambreBlocked] =
    useState<DeletionBlockContext | null>(null);
  const [deleteChambreLoading, setDeleteChambreLoading] = useState(false);

  const fetchChambres = useCallback(async () => {
    setChambresLoading(true);
    setChambresError(null);
    try {
      const response = await listChambres({
        page: chambresPage,
        page_size: PAGE_SIZE,
        service_id: chambresServiceFilter ? Number(chambresServiceFilter) : undefined,
        search: chambresSearch.trim() || undefined,
        actif:
          chambresActifFilter === ""
            ? undefined
            : chambresActifFilter === "true",
      });
      setChambres(response.items);
      setChambresTotal(response.total);
      setChambresPages(Math.max(response.pages, 1));
    } catch (err) {
      setChambresError(getErrorMessage(err, "Impossible de charger les chambres."));
    } finally {
      setChambresLoading(false);
    }
  }, [chambresPage, chambresServiceFilter, chambresSearch, chambresActifFilter]);

  useEffect(() => {
    if (activeTab === "chambres") {
      void fetchChambres();
    }
  }, [activeTab, fetchChambres]);

  const openCreateChambreModal = () => {
    setEditingChambre(null);
    setChambreForm({
      service_id: chambresServiceFilter || (services[0] ? String(services[0].id) : ""),
      nom: "",
      actif: true,
    });
    setChambreFormError(null);
    setChambreModalOpen(true);
  };

  const openEditChambreModal = (item: Chambre) => {
    setEditingChambre(item);
    setChambreForm({
      service_id: String(item.service_id),
      nom: item.nom,
      actif: item.actif,
    });
    setChambreFormError(null);
    setChambreModalOpen(true);
  };

  const closeChambreModal = () => {
    if (chambreSubmitting) {
      return;
    }
    setChambreModalOpen(false);
    setEditingChambre(null);
    setChambreFormError(null);
  };

  const handleChambreSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setChambreFormError(null);

    const trimmedNom = chambreForm.nom.trim();
    const serviceId = Number(chambreForm.service_id);
    if (!chambreForm.service_id || Number.isNaN(serviceId)) {
      setChambreFormError("Veuillez sélectionner un service.");
      return;
    }
    if (!trimmedNom) {
      setChambreFormError("Veuillez renseigner le nom ou numéro de la chambre.");
      return;
    }

    const payload = {
      service_id: serviceId,
      nom: trimmedNom,
      actif: chambreForm.actif,
    };

    setChambreSubmitting(true);
    try {
      if (editingChambre) {
        await updateChambre(editingChambre.id, payload);
      } else {
        await createChambre(payload);
      }
      setChambreModalOpen(false);
      setEditingChambre(null);
      await Promise.all([fetchChambres(), loadAllChambres()]);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.code === "CONFLICT_DUPLICATE") {
        setChambreFormError(
          err.message || "Une chambre portant ce nom existe déjà dans ce service.",
        );
      } else {
        setChambreFormError(
          getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."),
        );
      }
    } finally {
      setChambreSubmitting(false);
    }
  };

  const handleConfirmDeleteChambre = async () => {
    if (!deletingChambre) {
      return;
    }
    setDeleteChambreLoading(true);
    setDeleteChambreError(null);
    setDeleteChambreBlocked(null);
    try {
      await deleteChambre(deletingChambre.id);
      setDeletingChambre(null);
      if (chambres.length === 1 && chambresPage > 1) {
        setChambresPage(chambresPage - 1);
        await loadAllChambres();
      } else {
        await Promise.all([fetchChambres(), loadAllChambres()]);
      }
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setDeleteChambreBlocked(ctx);
      }
      setDeleteChambreError(
        getErrorMessage(err, "Impossible de supprimer cette chambre."),
      );
    } finally {
      setDeleteChambreLoading(false);
    }
  };

  // -------------------------------------------------------------------------
  // Onglet 2 : Affectations Agents -> Chambres
  // -------------------------------------------------------------------------
  const [affectations, setAffectations] = useState<AffectationAgentChambre[]>([]);
  const [affTotal, setAffTotal] = useState(0);
  const [affPage, setAffPage] = useState(1);
  const [affPages, setAffPages] = useState(1);
  const [affLoading, setAffLoading] = useState(false);
  const [affError, setAffError] = useState<string | null>(null);
  const [affServiceFilter, setAffServiceFilter] = useState("");
  const [affChambreFilter, setAffChambreFilter] = useState("");
  const [affStatusFilter, setAffStatusFilter] = useState<
    "" | AffectationAgentChambreStatus
  >("");
  const [affSearch, setAffSearch] = useState("");

  const [affModalOpen, setAffModalOpen] = useState(false);
  const [editingAff, setEditingAff] = useState<AffectationAgentChambre | null>(null);
  const [affForm, setAffForm] = useState<AffectationFormState>({
    service_id: "",
    user_id: "",
    chambre_id: "",
    date_debut: todayIso(),
    date_fin: "",
  });
  const [affFormError, setAffFormError] = useState<string | null>(null);
  const [affSubmitting, setAffSubmitting] = useState(false);

  const [deletingAff, setDeletingAff] = useState<AffectationAgentChambre | null>(null);
  const [deleteAffError, setDeleteAffError] = useState<string | null>(null);
  const [deleteAffLoading, setDeleteAffLoading] = useState(false);

  const fetchAffectations = useCallback(async () => {
    setAffLoading(true);
    setAffError(null);
    try {
      const response = await listAffectationsAgentChambre({
        page: affPage,
        page_size: PAGE_SIZE,
        service_id: affServiceFilter ? Number(affServiceFilter) : undefined,
        chambre_id: affChambreFilter ? Number(affChambreFilter) : undefined,
        status: affStatusFilter || undefined,
        search: affSearch.trim() || undefined,
      });
      setAffectations(response.items);
      setAffTotal(response.total);
      setAffPages(Math.max(response.pages, 1));
    } catch (err) {
      setAffError(
        getErrorMessage(err, "Impossible de charger les affectations agents → chambres."),
      );
    } finally {
      setAffLoading(false);
    }
  }, [affPage, affServiceFilter, affChambreFilter, affStatusFilter, affSearch]);

  useEffect(() => {
    if (activeTab === "affectations") {
      void fetchAffectations();
    }
  }, [activeTab, fetchAffectations]);

  const filterChambresForAff = useMemo(() => {
    if (!affServiceFilter) {
      return allChambres;
    }
    const svcId = Number(affServiceFilter);
    return allChambres.filter((c) => c.service_id === svcId);
  }, [allChambres, affServiceFilter]);

  const modalChambresForAff = useMemo(() => {
    if (!affForm.service_id) {
      return allChambres;
    }
    const svcId = Number(affForm.service_id);
    return allChambres.filter((c) => c.service_id === svcId);
  }, [allChambres, affForm.service_id]);

  const modalAgentsForAff = useMemo(() => {
    if (!affForm.service_id) {
      return selectableAgents;
    }
    const svcId = Number(affForm.service_id);
    const matching = selectableAgents.filter((ag) => ag.service_id === svcId);
    if (editingAff && !matching.some((ag) => ag.id === editingAff.user_id)) {
      const current = selectableAgents.find((ag) => ag.id === editingAff.user_id);
      if (current) {
        return [current, ...matching];
      }
    }
    return matching;
  }, [selectableAgents, affForm.service_id, editingAff]);

  const openCreateAffModal = () => {
    const defaultServiceId =
      affServiceFilter || (services[0] ? String(services[0].id) : "");
    setEditingAff(null);
    setAffForm({
      service_id: defaultServiceId,
      user_id: "",
      chambre_id: affChambreFilter || "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setAffFormError(null);
    setAffModalOpen(true);
  };

  const openEditAffModal = (item: AffectationAgentChambre) => {
    setEditingAff(item);
    setAffForm({
      service_id:
        item.service_id !== null
          ? String(item.service_id)
          : chambreById.get(item.chambre_id)
            ? String(chambreById.get(item.chambre_id)!.service_id)
            : "",
      user_id: String(item.user_id),
      chambre_id: String(item.chambre_id),
      date_debut: item.date_debut,
      date_fin: item.date_fin ?? "",
    });
    setAffFormError(null);
    setAffModalOpen(true);
  };

  const closeAffModal = () => {
    if (affSubmitting) {
      return;
    }
    setAffModalOpen(false);
    setEditingAff(null);
    setAffFormError(null);
  };

  const handleAffServiceChange = (newServiceId: string) => {
    setAffForm((prev) => ({
      ...prev,
      service_id: newServiceId,
      chambre_id: "",
      user_id: "",
    }));
  };

  const handleAffSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAffFormError(null);

    const userId = Number(affForm.user_id);
    const chambreId = Number(affForm.chambre_id);
    if (!affForm.user_id || Number.isNaN(userId)) {
      setAffFormError("Veuillez sélectionner un agent.");
      return;
    }
    if (!affForm.chambre_id || Number.isNaN(chambreId)) {
      setAffFormError("Veuillez sélectionner une chambre.");
      return;
    }
    if (!affForm.date_debut) {
      setAffFormError("Veuillez renseigner la date de début.");
      return;
    }
    if (affForm.date_fin && affForm.date_fin < affForm.date_debut) {
      setAffFormError("La date de fin ne peut pas être antérieure à la date de début.");
      return;
    }

    const dateFin = affForm.date_fin.trim() === "" ? null : affForm.date_fin.trim();

    setAffSubmitting(true);
    try {
      if (editingAff) {
        await updateAffectationAgentChambre(editingAff.id, {
          chambre_id: chambreId,
          date_debut: affForm.date_debut,
          date_fin: dateFin,
        });
      } else {
        await createAffectationAgentChambre({
          user_id: userId,
          chambre_id: chambreId,
          date_debut: affForm.date_debut,
          date_fin: dateFin,
        });
      }
      setAffModalOpen(false);
      setEditingAff(null);
      await fetchAffectations();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.code === "CONFLICT_OVERLAP") {
        setAffFormError(
          err.message ||
            "Conflit de chevauchement : cet agent possède déjà une affectation de chambre sur cette période.",
        );
      } else {
        setAffFormError(
          getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."),
        );
      }
    } finally {
      setAffSubmitting(false);
    }
  };

  const handleConfirmDeleteAff = async () => {
    if (!deletingAff) {
      return;
    }
    setDeleteAffLoading(true);
    setDeleteAffError(null);
    try {
      await deleteAffectationAgentChambre(deletingAff.id);
      setDeletingAff(null);
      if (affectations.length === 1 && affPage > 1) {
        setAffPage(affPage - 1);
      } else {
        await fetchAffectations();
      }
    } catch (err) {
      setDeleteAffError(
        getErrorMessage(err, "Impossible de supprimer cette affectation."),
      );
    } finally {
      setDeleteAffLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* En-tête */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Base Vie</h1>
          <p className="mt-1 text-sm text-slate-600">
            Référentiel des chambres et historique des affectations agents → chambres.
          </p>
        </div>

        {activeTab === "chambres" && (
          <button
            type="button"
            onClick={openCreateChambreModal}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouvelle chambre</span>
          </button>
        )}

        {activeTab === "affectations" && (
          <button
            type="button"
            onClick={openCreateAffModal}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouvelle affectation</span>
          </button>
        )}
      </div>

      {refError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
        >
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-amber-600" aria-hidden="true" />
          <span>Certains référentiels n&apos;ont pas pu être chargés — {refError}</span>
        </div>
      )}

      {/* Onglets */}
      <div className="border-b border-slate-200">
        <div
          role="tablist"
          aria-label="Sections base vie"
          className="flex flex-wrap gap-2"
        >
          {BASE_VIE_TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`tab-base-vie-${tab.id}`}
                aria-selected={isActive}
                aria-controls={`panel-base-vie-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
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

      {/* Panel 1 : Chambres */}
      {activeTab === "chambres" && (
        <div
          role="tabpanel"
          id="panel-base-vie-chambres"
          aria-labelledby="tab-base-vie-chambres"
          className="space-y-4"
        >
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex flex-col md:flex-row md:items-center gap-3">
              <div className="relative flex-1 max-w-md">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={chambresSearch}
                  onChange={(event) => {
                    setChambresSearch(event.target.value);
                    setChambresPage(1);
                  }}
                  placeholder="Rechercher par nom de chambre..."
                  aria-label="Rechercher une chambre"
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <select
                value={chambresServiceFilter}
                onChange={(event) => {
                  setChambresServiceFilter(event.target.value);
                  setChambresPage(1);
                }}
                aria-label="Filtrer par service"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={String(service.id)}>
                    {service.nom}
                  </option>
                ))}
              </select>

              <select
                value={chambresActifFilter}
                onChange={(event) => {
                  setChambresActifFilter(event.target.value as "" | "true" | "false");
                  setChambresPage(1);
                }}
                aria-label="Filtrer par statut"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les statuts</option>
                <option value="true">Actives</option>
                <option value="false">Inactives</option>
              </select>
            </div>
          </div>

          {chambresError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" aria-hidden="true" />
              <span>{chambresError}</span>
            </div>
          )}

          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            {chambresLoading ? (
              <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-600">
                <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
                <span>Chargement des chambres…</span>
              </div>
            ) : chambres.length === 0 ? (
              <div className="px-6 py-12 text-center text-sm text-slate-500">
                Aucune chambre trouvée.
              </div>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <tr>
                        <th scope="col" className="px-4 py-3">Chambre</th>
                        <th scope="col" className="px-4 py-3">Service</th>
                        <th scope="col" className="px-4 py-3">Statut</th>
                        <th scope="col" className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {chambres.map((item) => (
                        <tr key={item.id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-3 font-medium text-slate-900">
                            {item.nom}
                          </td>
                          <td className="px-4 py-3 text-slate-700">
                            {item.service_nom ?? serviceNameById.get(item.service_id) ?? item.service_code}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
                                item.actif
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                  : "border-slate-200 bg-slate-100 text-slate-600"
                              }`}
                            >
                              {item.actif ? "Active" : "Inactive"}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex items-center justify-end gap-1">
                              <EditIconButton
                                label={`Modifier ${item.nom}`}
                                onClick={() => openEditChambreModal(item)}
                              />
                              <DeleteIconButton
                                label={`Supprimer ${item.nom}`}
                                onClick={() => {
                                  setDeletingChambre(item);
                                  setDeleteChambreError(null);
                                  setDeleteChambreBlocked(null);
                                }}
                              />
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <Pagination
                  page={chambresPage}
                  pages={chambresPages}
                  total={chambresTotal}
                  pageSize={PAGE_SIZE}
                  onPageChange={setChambresPage}
                />
              </>
            )}
          </div>
        </div>
      )}

      {/* Panel 2 : Affectations Agents -> Chambres */}
      {activeTab === "affectations" && (
        <div
          role="tabpanel"
          id="panel-base-vie-affectations"
          aria-labelledby="tab-base-vie-affectations"
          className="space-y-4"
        >
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex flex-col md:flex-row md:items-center gap-3 flex-wrap">
              <div className="relative flex-1 min-w-[220px] max-w-md">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={affSearch}
                  onChange={(event) => {
                    setAffSearch(event.target.value);
                    setAffPage(1);
                  }}
                  placeholder="Rechercher par agent, matricule ou chambre..."
                  aria-label="Rechercher une affectation de chambre"
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <select
                value={affServiceFilter}
                onChange={(event) => {
                  setAffServiceFilter(event.target.value);
                  setAffChambreFilter("");
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par service"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={String(service.id)}>
                    {service.nom}
                  </option>
                ))}
              </select>

              <select
                value={affChambreFilter}
                onChange={(event) => {
                  setAffChambreFilter(event.target.value);
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par chambre"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Toutes les chambres</option>
                {filterChambresForAff.map((chambre) => (
                  <option key={chambre.id} value={String(chambre.id)}>
                    {chambre.nom}
                  </option>
                ))}
              </select>

              <select
                value={affStatusFilter}
                onChange={(event) => {
                  setAffStatusFilter(
                    event.target.value as "" | AffectationAgentChambreStatus,
                  );
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par statut"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les statuts</option>
                <option value="active">En cours</option>
                <option value="upcoming">À venir</option>
                <option value="past">Passées</option>
              </select>
            </div>
          </div>

          {affError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" aria-hidden="true" />
              <span>{affError}</span>
            </div>
          )}

          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            {affLoading ? (
              <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-600">
                <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
                <span>Chargement des affectations…</span>
              </div>
            ) : affectations.length === 0 ? (
              <div className="px-6 py-12 text-center text-sm text-slate-500">
                Aucune affectation trouvée.
              </div>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <tr>
                        <th scope="col" className="px-4 py-3">Agent</th>
                        <th scope="col" className="px-4 py-3">Service</th>
                        <th scope="col" className="px-4 py-3">Chambre</th>
                        <th scope="col" className="px-4 py-3">Période</th>
                        <th scope="col" className="px-4 py-3">Statut</th>
                        <th scope="col" className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {affectations.map((item) => {
                        const agentLabel =
                          [item.user_prenom, item.user_nom].filter(Boolean).join(" ").trim() ||
                          item.user_matricule ||
                          `Agent #${item.user_id}`;
                        const badge = STATUS_BADGE_CONFIG[item.status] ?? STATUS_BADGE_CONFIG.past;
                        return (
                          <tr key={item.id} className="hover:bg-slate-50/70">
                            <td className="px-4 py-3">
                              <p className="font-medium text-slate-900">{agentLabel}</p>
                              {item.user_matricule && (
                                <p className="text-xs text-slate-500">{item.user_matricule}</p>
                              )}
                            </td>
                            <td className="px-4 py-3 text-slate-700">
                              {item.service_nom ??
                                (item.service_id !== null
                                  ? serviceNameById.get(item.service_id)
                                  : null) ??
                                "—"}
                            </td>
                            <td className="px-4 py-3 font-medium text-slate-900">
                              {item.chambre_nom}
                            </td>
                            <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                              {formatDateFr(item.date_debut)} →{" "}
                              {item.date_fin ? formatDateFr(item.date_fin) : "En cours"}
                            </td>
                            <td className="px-4 py-3">
                              <span
                                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${badge.className}`}
                              >
                                {badge.label}
                              </span>
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex items-center justify-end gap-1">
                                <EditIconButton
                                  label={`Modifier l'affectation de ${agentLabel}`}
                                  onClick={() => openEditAffModal(item)}
                                />
                                <DeleteIconButton
                                  label={`Supprimer l'affectation de ${agentLabel}`}
                                  onClick={() => {
                                    setDeletingAff(item);
                                    setDeleteAffError(null);
                                  }}
                                />
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <Pagination
                  page={affPage}
                  pages={affPages}
                  total={affTotal}
                  pageSize={PAGE_SIZE}
                  onPageChange={setAffPage}
                />
              </>
            )}
          </div>
        </div>
      )}

      {/* Modale Création / Édition Chambre */}
      <Modal
        isOpen={chambreModalOpen}
        onClose={closeChambreModal}
        title={editingChambre ? "Modifier la chambre" : "Nouvelle chambre"}
        size="sm"
      >
        <form onSubmit={handleChambreSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="chambre-service"
              className="block text-sm font-medium text-slate-700 mb-1"
            >
              Service
            </label>
            <select
              id="chambre-service"
              value={chambreForm.service_id}
              onChange={(event) =>
                setChambreForm((prev) => ({ ...prev, service_id: event.target.value }))
              }
              required
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un service</option>
              {services.map((service) => (
                <option key={service.id} value={String(service.id)}>
                  {service.nom}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="chambre-nom"
              className="block text-sm font-medium text-slate-700 mb-1"
            >
              Nom / numéro de chambre
            </label>
            <input
              id="chambre-nom"
              type="text"
              value={chambreForm.nom}
              onChange={(event) =>
                setChambreForm((prev) => ({ ...prev, nom: event.target.value }))
              }
              placeholder="Ex. Chambre 101"
              required
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={chambreForm.actif}
              onChange={(event) =>
                setChambreForm((prev) => ({ ...prev, actif: event.target.checked }))
              }
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Chambre active</span>
          </label>

          {chambreFormError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" aria-hidden="true" />
              <span>{chambreFormError}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={closeChambreModal}
              disabled={chambreSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-60"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={chambreSubmitting}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-60"
            >
              {chambreSubmitting && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>{editingChambre ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modale Création / Édition Affectation */}
      <Modal
        isOpen={affModalOpen}
        onClose={closeAffModal}
        title={
          editingAff
            ? "Modifier l'affectation de chambre"
            : "Nouvelle affectation agent → chambre"
        }
        size="md"
      >
        <form onSubmit={handleAffSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="aff-chambre-service"
              className="block text-sm font-medium text-slate-700 mb-1"
            >
              Service
            </label>
            <select
              id="aff-chambre-service"
              value={affForm.service_id}
              onChange={(event) => handleAffServiceChange(event.target.value)}
              disabled={Boolean(editingAff)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-100"
            >
              <option value="">Tous les services</option>
              {services.map((service) => (
                <option key={service.id} value={String(service.id)}>
                  {service.nom}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="aff-chambre-agent"
              className="block text-sm font-medium text-slate-700 mb-1"
            >
              Agent
            </label>
            <select
              id="aff-chambre-agent"
              value={affForm.user_id}
              onChange={(event) =>
                setAffForm((prev) => ({ ...prev, user_id: event.target.value }))
              }
              disabled={Boolean(editingAff)}
              required
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-100"
            >
              <option value="">Sélectionner un agent</option>
              {modalAgentsForAff.map((agent) => (
                <option key={agent.id} value={String(agent.id)}>
                  {agent.prenom} {agent.nom} ({agent.matricule})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="aff-chambre-id"
              className="block text-sm font-medium text-slate-700 mb-1"
            >
              Chambre
            </label>
            <select
              id="aff-chambre-id"
              value={affForm.chambre_id}
              onChange={(event) =>
                setAffForm((prev) => ({ ...prev, chambre_id: event.target.value }))
              }
              required
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner une chambre</option>
              {modalChambresForAff.map((chambre) => (
                <option key={chambre.id} value={String(chambre.id)}>
                  {chambre.nom}
                  {!chambre.actif ? " (inactive)" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="aff-chambre-date-debut"
                className="block text-sm font-medium text-slate-700 mb-1"
              >
                Date de début
              </label>
              <input
                id="aff-chambre-date-debut"
                type="date"
                value={affForm.date_debut}
                onChange={(event) =>
                  setAffForm((prev) => ({ ...prev, date_debut: event.target.value }))
                }
                required
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div>
              <label
                htmlFor="aff-chambre-date-fin"
                className="block text-sm font-medium text-slate-700 mb-1"
              >
                Date de fin (optionnelle)
              </label>
              <input
                id="aff-chambre-date-fin"
                type="date"
                value={affForm.date_fin}
                onChange={(event) =>
                  setAffForm((prev) => ({ ...prev, date_fin: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          {affFormError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" aria-hidden="true" />
              <span>{affFormError}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={closeAffModal}
              disabled={affSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-60"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={affSubmitting}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-60"
            >
              {affSubmitting && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>{editingAff ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Confirmation suppression Chambre */}
      <ConfirmDialog
        isOpen={deletingChambre !== null}
        title="Supprimer la chambre"
        message={
          deletingChambre
            ? `Confirmez-vous la suppression de la chambre « ${deletingChambre.nom} » ?`
            : ""
        }
        isLoading={deleteChambreLoading}
        error={deleteChambreError}
        blockedContext={deleteChambreBlocked}
        onConfirm={() => void handleConfirmDeleteChambre()}
        onCancel={() => {
          if (deleteChambreLoading) return;
          setDeletingChambre(null);
          setDeleteChambreError(null);
          setDeleteChambreBlocked(null);
        }}
      />

      {/* Confirmation suppression Affectation */}
      <ConfirmDialog
        isOpen={deletingAff !== null}
        title="Supprimer l'affectation"
        message={
          deletingAff
            ? `Confirmez-vous la suppression de l'affectation de ${[deletingAff.user_prenom, deletingAff.user_nom].filter(Boolean).join(" ") || deletingAff.user_matricule || "cet agent"} à la chambre « ${deletingAff.chambre_nom} » ?`
            : ""
        }
        isLoading={deleteAffLoading}
        error={deleteAffError}
        onConfirm={() => void handleConfirmDeleteAff()}
        onCancel={() => {
          if (deleteAffLoading) return;
          setDeletingAff(null);
          setDeleteAffError(null);
        }}
      />
    </div>
  );
}
