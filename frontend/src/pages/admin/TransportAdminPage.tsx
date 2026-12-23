import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Loader2,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  extractDeletionBlockContext,
  listAgents,
  listServices,
  type Agent,
  type DeletionBlockContext,
  type Service,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";
import {
  createAffectationAgentArret,
  createArretNavette,
  createTrajet,
  deleteAffectationAgentArret,
  deleteArretNavette,
  deleteTrajet,
  listAffectationsAgentArret,
  listArretsNavette,
  listTrajets,
  listTransportConfigs,
  updateAffectationAgentArret,
  updateArretNavette,
  updateTrajet,
  upsertTransportConfig,
  type AffectationAgentArret,
  type AffectationAgentArretStatus,
  type ArretNavette,
  type DirectionTrajet,
  type Trajet,
  type TransportConfig,
} from "../../lib/transportApi";

const PAGE_SIZE = 20;

type TransportTab = "arrets" | "trajets" | "affectations" | "config";

interface TabDefinition {
  id: TransportTab;
  label: string;
}

const TRANSPORT_TABS: TabDefinition[] = [
  { id: "arrets", label: "Arrêts navette" },
  { id: "trajets", label: "Trajets" },
  { id: "affectations", label: "Affectations Agents → Arrêts" },
  { id: "config", label: "Emails & Config" },
];

const DIRECTION_LABELS: Record<DirectionTrajet, string> = {
  vers_centrale: "Vers centrale",
  vers_domicile: "Vers domicile",
};

const STATUS_BADGE_CONFIG: Record<
  AffectationAgentArretStatus,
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

function formatTimeShort(value: string | null): string {
  if (!value) {
    return "—";
  }
  return value.length >= 5 ? value.slice(0, 5) : value;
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

interface ArretFormState {
  service_id: string;
  nom: string;
  adresse: string;
  actif: boolean;
}

interface TrajetFormState {
  service_id: string;
  nom: string;
  direction: DirectionTrajet;
  heure_depart: string;
  actif: boolean;
  arrets_ordonnes: number[];
}

interface AffectationFormState {
  service_id: string;
  user_id: string;
  arret_navette_id: string;
  date_debut: string;
  date_fin: string;
}

interface ConfigCardDraft {
  email_transporteur: string;
  email_interne: string;
  actif: boolean;
}

export default function TransportAdminPage() {
  const [activeTab, setActiveTab] = useState<TransportTab>("arrets");

  // Référentiels communs
  const [services, setServices] = useState<Service[]>([]);
  const [allArrets, setAllArrets] = useState<ArretNavette[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);

  const serviceNameById = useMemo(() => {
    const map = new Map<number, string>();
    for (const s of services) {
      map.set(s.id, s.nom);
    }
    return map;
  }, [services]);

  const arretById = useMemo(() => {
    const map = new Map<number, ArretNavette>();
    for (const a of allArrets) {
      map.set(a.id, a);
    }
    return map;
  }, [allArrets]);

  const selectableAgents = useMemo(
    () => agents.filter((agent) => !isVacantAgent(agent)),
    [agents],
  );

  const loadReferenceServicesAndAgents = useCallback(async () => {
    try {
      const [svcRes, agRes] = await Promise.all([
        listServices({ page: 1, page_size: 200 }),
        listAgents({ page: 1, page_size: 500, include_departed: false }),
      ]);
      setServices(svcRes.items);
      setAgents(agRes.items);
    } catch {
      // Erreurs affichées au niveau de chaque onglet si nécessaire
    }
  }, []);

  const loadAllArrets = useCallback(async () => {
    try {
      const res = await listArretsNavette({ page: 1, page_size: 500 });
      setAllArrets(res.items);
    } catch {
      // Silencieux : utilisé pour les sélecteurs des onglets Trajets / Affectations
    }
  }, []);

  useEffect(() => {
    void loadReferenceServicesAndAgents();
    void loadAllArrets();
  }, [loadReferenceServicesAndAgents, loadAllArrets]);

  // -------------------------------------------------------------------------
  // Onglet 1 : Arrêts navette
  // -------------------------------------------------------------------------
  const [arrets, setArrets] = useState<ArretNavette[]>([]);
  const [arretsTotal, setArretsTotal] = useState(0);
  const [arretsPage, setArretsPage] = useState(1);
  const [arretsPages, setArretsPages] = useState(1);
  const [arretsLoading, setArretsLoading] = useState(true);
  const [arretsError, setArretsError] = useState<string | null>(null);
  const [arretsServiceFilter, setArretsServiceFilter] = useState("");
  const [arretsSearch, setArretsSearch] = useState("");
  const [arretsActifFilter, setArretsActifFilter] = useState<"" | "true" | "false">("");

  const [arretModalOpen, setArretModalOpen] = useState(false);
  const [editingArret, setEditingArret] = useState<ArretNavette | null>(null);
  const [arretForm, setArretForm] = useState<ArretFormState>({
    service_id: "",
    nom: "",
    adresse: "",
    actif: true,
  });
  const [arretFormError, setArretFormError] = useState<string | null>(null);
  const [arretSubmitting, setArretSubmitting] = useState(false);

  const [deletingArret, setDeletingArret] = useState<ArretNavette | null>(null);
  const [deleteArretError, setDeleteArretError] = useState<string | null>(null);
  const [deleteArretBlocked, setDeleteArretBlocked] = useState<DeletionBlockContext | null>(null);
  const [deleteArretLoading, setDeleteArretLoading] = useState(false);

  const fetchArrets = useCallback(async () => {
    setArretsLoading(true);
    setArretsError(null);
    try {
      const response = await listArretsNavette({
        page: arretsPage,
        page_size: PAGE_SIZE,
        service_id: arretsServiceFilter ? Number(arretsServiceFilter) : undefined,
        search: arretsSearch.trim() || undefined,
        actif:
          arretsActifFilter === ""
            ? undefined
            : arretsActifFilter === "true",
      });
      setArrets(response.items);
      setArretsTotal(response.total);
      setArretsPages(Math.max(response.pages, 1));
    } catch (err) {
      setArretsError(getErrorMessage(err, "Impossible de charger les arrêts navette."));
    } finally {
      setArretsLoading(false);
    }
  }, [arretsPage, arretsServiceFilter, arretsSearch, arretsActifFilter]);

  useEffect(() => {
    if (activeTab === "arrets") {
      void fetchArrets();
    }
  }, [activeTab, fetchArrets]);

  const openCreateArretModal = () => {
    setEditingArret(null);
    setArretForm({
      service_id: arretsServiceFilter || (services[0] ? String(services[0].id) : ""),
      nom: "",
      adresse: "",
      actif: true,
    });
    setArretFormError(null);
    setArretModalOpen(true);
  };

  const openEditArretModal = (item: ArretNavette) => {
    setEditingArret(item);
    setArretForm({
      service_id: String(item.service_id),
      nom: item.nom,
      adresse: item.adresse ?? "",
      actif: item.actif,
    });
    setArretFormError(null);
    setArretModalOpen(true);
  };

  const closeArretModal = () => {
    if (arretSubmitting) {
      return;
    }
    setArretModalOpen(false);
    setEditingArret(null);
    setArretFormError(null);
  };

  const handleArretSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setArretFormError(null);

    const trimmedNom = arretForm.nom.trim();
    const serviceId = Number(arretForm.service_id);
    if (!arretForm.service_id || Number.isNaN(serviceId)) {
      setArretFormError("Veuillez sélectionner un service.");
      return;
    }
    if (!trimmedNom) {
      setArretFormError("Veuillez renseigner le nom de l'arrêt.");
      return;
    }

    const payload = {
      service_id: serviceId,
      nom: trimmedNom,
      adresse: arretForm.adresse.trim() === "" ? null : arretForm.adresse.trim(),
      actif: arretForm.actif,
    };

    setArretSubmitting(true);
    try {
      if (editingArret) {
        await updateArretNavette(editingArret.id, payload);
      } else {
        await createArretNavette(payload);
      }
      setArretModalOpen(false);
      setEditingArret(null);
      await Promise.all([fetchArrets(), loadAllArrets()]);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.code === "CONFLICT_DUPLICATE") {
        setArretFormError(
          err.message || "Un arrêt portant ce nom existe déjà dans ce service.",
        );
      } else {
        setArretFormError(
          getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."),
        );
      }
    } finally {
      setArretSubmitting(false);
    }
  };

  const handleConfirmDeleteArret = async () => {
    if (!deletingArret) {
      return;
    }
    setDeleteArretLoading(true);
    setDeleteArretError(null);
    setDeleteArretBlocked(null);
    try {
      await deleteArretNavette(deletingArret.id);
      setDeletingArret(null);
      if (arrets.length === 1 && arretsPage > 1) {
        setArretsPage(arretsPage - 1);
        await loadAllArrets();
      } else {
        await Promise.all([fetchArrets(), loadAllArrets()]);
      }
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setDeleteArretBlocked(ctx);
      }
      setDeleteArretError(
        getErrorMessage(err, "Impossible de supprimer cet arrêt navette."),
      );
    } finally {
      setDeleteArretLoading(false);
    }
  };

  // -------------------------------------------------------------------------
  // Onglet 2 : Trajets
  // -------------------------------------------------------------------------
  const [trajets, setTrajets] = useState<Trajet[]>([]);
  const [trajetsTotal, setTrajetsTotal] = useState(0);
  const [trajetsPage, setTrajetsPage] = useState(1);
  const [trajetsPages, setTrajetsPages] = useState(1);
  const [trajetsLoading, setTrajetsLoading] = useState(false);
  const [trajetsError, setTrajetsError] = useState<string | null>(null);
  const [trajetsServiceFilter, setTrajetsServiceFilter] = useState("");
  const [trajetsDirectionFilter, setTrajetsDirectionFilter] = useState<"" | DirectionTrajet>("");
  const [trajetsSearch, setTrajetsSearch] = useState("");

  const [trajetModalOpen, setTrajetModalOpen] = useState(false);
  const [editingTrajet, setEditingTrajet] = useState<Trajet | null>(null);
  const [trajetForm, setTrajetForm] = useState<TrajetFormState>({
    service_id: "",
    nom: "",
    direction: "vers_centrale",
    heure_depart: "",
    actif: true,
    arrets_ordonnes: [],
  });
  const [selectedArretToAdd, setSelectedArretToAdd] = useState("");
  const [trajetFormError, setTrajetFormError] = useState<string | null>(null);
  const [trajetSubmitting, setTrajetSubmitting] = useState(false);

  const [deletingTrajet, setDeletingTrajet] = useState<Trajet | null>(null);
  const [deleteTrajetError, setDeleteTrajetError] = useState<string | null>(null);
  const [deleteTrajetLoading, setDeleteTrajetLoading] = useState(false);

  const fetchTrajets = useCallback(async () => {
    setTrajetsLoading(true);
    setTrajetsError(null);
    try {
      const response = await listTrajets({
        page: trajetsPage,
        page_size: PAGE_SIZE,
        service_id: trajetsServiceFilter ? Number(trajetsServiceFilter) : undefined,
        direction: trajetsDirectionFilter || undefined,
        search: trajetsSearch.trim() || undefined,
      });
      setTrajets(response.items);
      setTrajetsTotal(response.total);
      setTrajetsPages(Math.max(response.pages, 1));
    } catch (err) {
      setTrajetsError(getErrorMessage(err, "Impossible de charger les trajets."));
    } finally {
      setTrajetsLoading(false);
    }
  }, [trajetsPage, trajetsServiceFilter, trajetsDirectionFilter, trajetsSearch]);

  useEffect(() => {
    if (activeTab === "trajets") {
      void fetchTrajets();
    }
  }, [activeTab, fetchTrajets]);

  const trajetServiceArrets = useMemo(() => {
    if (!trajetForm.service_id) {
      return [];
    }
    const svcId = Number(trajetForm.service_id);
    return allArrets.filter((a) => a.service_id === svcId);
  }, [allArrets, trajetForm.service_id]);

  const availableArretsToAdd = useMemo(
    () =>
      trajetServiceArrets.filter(
        (a) => !trajetForm.arrets_ordonnes.includes(a.id),
      ),
    [trajetServiceArrets, trajetForm.arrets_ordonnes],
  );

  const openCreateTrajetModal = () => {
    setEditingTrajet(null);
    setTrajetForm({
      service_id: trajetsServiceFilter || (services[0] ? String(services[0].id) : ""),
      nom: "",
      direction: "vers_centrale",
      heure_depart: "",
      actif: true,
      arrets_ordonnes: [],
    });
    setSelectedArretToAdd("");
    setTrajetFormError(null);
    setTrajetModalOpen(true);
  };

  const openEditTrajetModal = (item: Trajet) => {
    setEditingTrajet(item);
    setTrajetForm({
      service_id: String(item.service_id),
      nom: item.nom,
      direction: item.direction,
      heure_depart: item.heure_depart ? item.heure_depart.slice(0, 5) : "",
      actif: item.actif,
      arrets_ordonnes: [...item.arrets_ordonnes],
    });
    setSelectedArretToAdd("");
    setTrajetFormError(null);
    setTrajetModalOpen(true);
  };

  const closeTrajetModal = () => {
    if (trajetSubmitting) {
      return;
    }
    setTrajetModalOpen(false);
    setEditingTrajet(null);
    setTrajetFormError(null);
  };

  const handleTrajetServiceChange = (newServiceId: string) => {
    const parsedSvc = Number(newServiceId);
    setTrajetForm((prev) => ({
      ...prev,
      service_id: newServiceId,
      arrets_ordonnes: prev.arrets_ordonnes.filter((arretId) => {
        const found = arretById.get(arretId);
        return found ? found.service_id === parsedSvc : false;
      }),
    }));
    setSelectedArretToAdd("");
  };

  const handleAddArretToTrajet = () => {
    const arretId = Number(selectedArretToAdd);
    if (!selectedArretToAdd || Number.isNaN(arretId)) {
      return;
    }
    if (trajetForm.arrets_ordonnes.includes(arretId)) {
      return;
    }
    setTrajetForm((prev) => ({
      ...prev,
      arrets_ordonnes: [...prev.arrets_ordonnes, arretId],
    }));
    setSelectedArretToAdd("");
  };

  const handleRemoveArretFromTrajet = (arretId: number) => {
    setTrajetForm((prev) => ({
      ...prev,
      arrets_ordonnes: prev.arrets_ordonnes.filter((id) => id !== arretId),
    }));
  };

  const handleMoveArret = (index: number, delta: -1 | 1) => {
    setTrajetForm((prev) => {
      const next = [...prev.arrets_ordonnes];
      const targetIndex = index + delta;
      if (targetIndex < 0 || targetIndex >= next.length) {
        return prev;
      }
      const temp = next[index];
      next[index] = next[targetIndex];
      next[targetIndex] = temp;
      return { ...prev, arrets_ordonnes: next };
    });
  };

  const handleTrajetSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setTrajetFormError(null);

    const serviceId = Number(trajetForm.service_id);
    const trimmedNom = trajetForm.nom.trim();
    if (!trajetForm.service_id || Number.isNaN(serviceId)) {
      setTrajetFormError("Veuillez sélectionner un service.");
      return;
    }
    if (!trimmedNom) {
      setTrajetFormError("Veuillez renseigner le nom du trajet.");
      return;
    }

    const payload = {
      service_id: serviceId,
      nom: trimmedNom,
      direction: trajetForm.direction,
      heure_depart:
        trajetForm.heure_depart.trim() === "" ? null : trajetForm.heure_depart.trim(),
      actif: trajetForm.actif,
      arrets_ordonnes: trajetForm.arrets_ordonnes,
    };

    setTrajetSubmitting(true);
    try {
      if (editingTrajet) {
        await updateTrajet(editingTrajet.id, payload);
      } else {
        await createTrajet(payload);
      }
      setTrajetModalOpen(false);
      setEditingTrajet(null);
      await fetchTrajets();
    } catch (err) {
      setTrajetFormError(
        getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement du trajet."),
      );
    } finally {
      setTrajetSubmitting(false);
    }
  };

  const handleConfirmDeleteTrajet = async () => {
    if (!deletingTrajet) {
      return;
    }
    setDeleteTrajetLoading(true);
    setDeleteTrajetError(null);
    try {
      await deleteTrajet(deletingTrajet.id);
      setDeletingTrajet(null);
      if (trajets.length === 1 && trajetsPage > 1) {
        setTrajetsPage(trajetsPage - 1);
      } else {
        await fetchTrajets();
      }
    } catch (err) {
      setDeleteTrajetError(getErrorMessage(err, "Impossible de supprimer ce trajet."));
    } finally {
      setDeleteTrajetLoading(false);
    }
  };

  // -------------------------------------------------------------------------
  // Onglet 3 : Affectations Agents -> Arrêts
  // -------------------------------------------------------------------------
  const [affectations, setAffectations] = useState<AffectationAgentArret[]>([]);
  const [affTotal, setAffTotal] = useState(0);
  const [affPage, setAffPage] = useState(1);
  const [affPages, setAffPages] = useState(1);
  const [affLoading, setAffLoading] = useState(false);
  const [affError, setAffError] = useState<string | null>(null);
  const [affServiceFilter, setAffServiceFilter] = useState("");
  const [affArretFilter, setAffArretFilter] = useState("");
  const [affStatusFilter, setAffStatusFilter] = useState<"" | AffectationAgentArretStatus>("");
  const [affSearch, setAffSearch] = useState("");

  const [affModalOpen, setAffModalOpen] = useState(false);
  const [editingAff, setEditingAff] = useState<AffectationAgentArret | null>(null);
  const [affForm, setAffForm] = useState<AffectationFormState>({
    service_id: "",
    user_id: "",
    arret_navette_id: "",
    date_debut: todayIso(),
    date_fin: "",
  });
  const [affFormError, setAffFormError] = useState<string | null>(null);
  const [affSubmitting, setAffSubmitting] = useState(false);

  const [deletingAff, setDeletingAff] = useState<AffectationAgentArret | null>(null);
  const [deleteAffError, setDeleteAffError] = useState<string | null>(null);
  const [deleteAffLoading, setDeleteAffLoading] = useState(false);

  const fetchAffectations = useCallback(async () => {
    setAffLoading(true);
    setAffError(null);
    try {
      const response = await listAffectationsAgentArret({
        page: affPage,
        page_size: PAGE_SIZE,
        service_id: affServiceFilter ? Number(affServiceFilter) : undefined,
        arret_navette_id: affArretFilter ? Number(affArretFilter) : undefined,
        status: affStatusFilter || undefined,
        search: affSearch.trim() || undefined,
      });
      setAffectations(response.items);
      setAffTotal(response.total);
      setAffPages(Math.max(response.pages, 1));
    } catch (err) {
      setAffError(
        getErrorMessage(err, "Impossible de charger les affectations agents → arrêts."),
      );
    } finally {
      setAffLoading(false);
    }
  }, [affPage, affServiceFilter, affArretFilter, affStatusFilter, affSearch]);

  useEffect(() => {
    if (activeTab === "affectations") {
      void fetchAffectations();
    }
  }, [activeTab, fetchAffectations]);

  const filterArretsForAff = useMemo(() => {
    if (!affServiceFilter) {
      return allArrets;
    }
    const svcId = Number(affServiceFilter);
    return allArrets.filter((a) => a.service_id === svcId);
  }, [allArrets, affServiceFilter]);

  const modalArretsForAff = useMemo(() => {
    if (!affForm.service_id) {
      return allArrets;
    }
    const svcId = Number(affForm.service_id);
    return allArrets.filter((a) => a.service_id === svcId);
  }, [allArrets, affForm.service_id]);

  const modalAgentsForAff = useMemo(() => {
    if (!affForm.service_id) {
      return selectableAgents;
    }
    const svcId = Number(affForm.service_id);
    const matching = selectableAgents.filter((ag) => ag.service_id === svcId);
    // Si un agent en édition n'a pas ce service_id, on le conserve pour l'affichage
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
      arret_navette_id: affArretFilter || "",
      date_debut: todayIso(),
      date_fin: "",
    });
    setAffFormError(null);
    setAffModalOpen(true);
  };

  const openEditAffModal = (item: AffectationAgentArret) => {
    setEditingAff(item);
    setAffForm({
      service_id:
        item.service_id !== null
          ? String(item.service_id)
          : arretById.get(item.arret_navette_id)
            ? String(arretById.get(item.arret_navette_id)!.service_id)
            : "",
      user_id: String(item.user_id),
      arret_navette_id: String(item.arret_navette_id),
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
      arret_navette_id: "",
      user_id: "",
    }));
  };

  const handleAffSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAffFormError(null);

    const userId = Number(affForm.user_id);
    const arretId = Number(affForm.arret_navette_id);
    if (!affForm.user_id || Number.isNaN(userId)) {
      setAffFormError("Veuillez sélectionner un agent.");
      return;
    }
    if (!affForm.arret_navette_id || Number.isNaN(arretId)) {
      setAffFormError("Veuillez sélectionner un arrêt.");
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
        await updateAffectationAgentArret(editingAff.id, {
          arret_navette_id: arretId,
          date_debut: affForm.date_debut,
          date_fin: dateFin,
        });
      } else {
        await createAffectationAgentArret({
          user_id: userId,
          arret_navette_id: arretId,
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
            "Conflit de chevauchement : cet agent possède déjà une affectation d'arrêt sur cette période.",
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
      await deleteAffectationAgentArret(deletingAff.id);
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

  // -------------------------------------------------------------------------
  // Onglet 4 : Emails & Config
  // -------------------------------------------------------------------------
  const [configs, setConfigs] = useState<TransportConfig[]>([]);
  const [configDrafts, setConfigDrafts] = useState<Record<number, ConfigCardDraft>>({});
  const [configsLoading, setConfigsLoading] = useState(false);
  const [configsError, setConfigsError] = useState<string | null>(null);
  const [savingServiceId, setSavingServiceId] = useState<number | null>(null);
  const [savedServiceId, setSavedServiceId] = useState<number | null>(null);
  const [configCardErrors, setConfigCardErrors] = useState<Record<number, string>>({});

  const fetchConfigs = useCallback(async () => {
    setConfigsLoading(true);
    setConfigsError(null);
    try {
      const items = await listTransportConfigs();
      setConfigs(items);
      const nextDrafts: Record<number, ConfigCardDraft> = {};
      for (const cfg of items) {
        nextDrafts[cfg.service_id] = {
          email_transporteur: cfg.email_transporteur ?? "",
          email_interne: cfg.email_interne ?? "",
          actif: cfg.actif,
        };
      }
      setConfigDrafts(nextDrafts);
    } catch (err) {
      setConfigsError(
        getErrorMessage(err, "Impossible de charger la configuration transport."),
      );
    } finally {
      setConfigsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === "config") {
      void fetchConfigs();
    }
  }, [activeTab, fetchConfigs]);

  const updateConfigDraft = (
    serviceId: number,
    patch: Partial<ConfigCardDraft>,
  ) => {
    setConfigDrafts((prev) => ({
      ...prev,
      [serviceId]: {
        ...(prev[serviceId] ?? {
          email_transporteur: "",
          email_interne: "",
          actif: true,
        }),
        ...patch,
      },
    }));
    if (savedServiceId === serviceId) {
      setSavedServiceId(null);
    }
    setConfigCardErrors((prev) => {
      if (!(serviceId in prev)) {
        return prev;
      }
      const next = { ...prev };
      delete next[serviceId];
      return next;
    });
  };

  const handleSaveConfig = async (serviceId: number) => {
    const draft = configDrafts[serviceId] ?? {
      email_transporteur: "",
      email_interne: "",
      actif: true,
    };

    setSavingServiceId(serviceId);
    setSavedServiceId(null);
    setConfigCardErrors((prev) => {
      const next = { ...prev };
      delete next[serviceId];
      return next;
    });

    try {
      const updated = await upsertTransportConfig(serviceId, {
        email_transporteur:
          draft.email_transporteur.trim() === "" ? null : draft.email_transporteur.trim(),
        email_interne:
          draft.email_interne.trim() === "" ? null : draft.email_interne.trim(),
        actif: draft.actif,
      });
      setConfigs((prev) =>
        prev.map((cfg) => (cfg.service_id === serviceId ? updated : cfg)),
      );
      setConfigDrafts((prev) => ({
        ...prev,
        [serviceId]: {
          email_transporteur: updated.email_transporteur ?? "",
          email_interne: updated.email_interne ?? "",
          actif: updated.actif,
        },
      }));
      setSavedServiceId(serviceId);
    } catch (err) {
      const message = getErrorMessage(
        err,
        "Impossible d'enregistrer la configuration de ce service.",
      );
      setConfigCardErrors((prev) => ({ ...prev, [serviceId]: message }));
    } finally {
      setSavingServiceId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* En-tête */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Transport</h1>
          <p className="mt-1 text-sm text-slate-600">
            Référentiels des arrêts navette, trajets, affectations d&apos;agents et configuration
            emails par service.
          </p>
        </div>

        {activeTab === "arrets" && (
          <button
            type="button"
            onClick={openCreateArretModal}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouvel arrêt</span>
          </button>
        )}

        {activeTab === "trajets" && (
          <button
            type="button"
            onClick={openCreateTrajetModal}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouveau trajet</span>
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

      {/* Onglets */}
      <div className="border-b border-slate-200">
        <div
          role="tablist"
          aria-label="Sections transport"
          className="flex flex-wrap gap-2"
        >
          {TRANSPORT_TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`tab-transport-${tab.id}`}
                aria-selected={isActive}
                aria-controls={`panel-transport-${tab.id}`}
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

      {/* Panel 1 : Arrêts navette */}
      {activeTab === "arrets" && (
        <div
          role="tabpanel"
          id="panel-transport-arrets"
          aria-labelledby="tab-transport-arrets"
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
                  value={arretsSearch}
                  onChange={(event) => {
                    setArretsSearch(event.target.value);
                    setArretsPage(1);
                  }}
                  placeholder="Rechercher par nom ou adresse..."
                  aria-label="Rechercher un arrêt navette"
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <select
                value={arretsServiceFilter}
                onChange={(event) => {
                  setArretsServiceFilter(event.target.value);
                  setArretsPage(1);
                }}
                aria-label="Filtrer les arrêts par service"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.nom} ({service.code})
                  </option>
                ))}
              </select>

              <select
                value={arretsActifFilter}
                onChange={(event) => {
                  setArretsActifFilter(event.target.value as "" | "true" | "false");
                  setArretsPage(1);
                }}
                aria-label="Filtrer les arrêts par statut actif"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous</option>
                <option value="true">Actifs</option>
                <option value="false">Inactifs</option>
              </select>
            </div>
          </div>

          {arretsError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{arretsError}</span>
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Nom
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700">
                      Adresse
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Service
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Actif
                    </th>
                    <th scope="col" className="px-4 py-3 text-right font-semibold text-slate-700 whitespace-nowrap">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {arretsLoading ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                        <span className="inline-flex items-center gap-2">
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          <span>Chargement des arrêts navette...</span>
                        </span>
                      </td>
                    </tr>
                  ) : arrets.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                        Aucun arrêt navette trouvé.
                      </td>
                    </tr>
                  ) : (
                    arrets.map((item) => (
                      <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                          {item.nom}
                        </td>
                        <td className="px-4 py-3 text-slate-600 max-w-xs truncate">
                          {item.adresse ?? "—"}
                        </td>
                        <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                          {item.service_nom ??
                            serviceNameById.get(item.service_id) ??
                            `Service #${item.service_id}`}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                              item.actif
                                ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                : "border-slate-200 bg-slate-100 text-slate-600"
                            }`}
                          >
                            {item.actif ? "Actif" : "Inactif"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            <EditIconButton onClick={() => openEditArretModal(item)} />
                            <DeleteIconButton
                              onClick={() => {
                                setDeletingArret(item);
                                setDeleteArretError(null);
                                setDeleteArretBlocked(null);
                              }}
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
              page={arretsPage}
              pages={arretsPages}
              total={arretsTotal}
              pageSize={PAGE_SIZE}
              onPageChange={setArretsPage}
            />
          </div>
        </div>
      )}

      {/* Panel 2 : Trajets */}
      {activeTab === "trajets" && (
        <div
          role="tabpanel"
          id="panel-transport-trajets"
          aria-labelledby="tab-transport-trajets"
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
                  value={trajetsSearch}
                  onChange={(event) => {
                    setTrajetsSearch(event.target.value);
                    setTrajetsPage(1);
                  }}
                  placeholder="Rechercher un trajet..."
                  aria-label="Rechercher un trajet"
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <select
                value={trajetsServiceFilter}
                onChange={(event) => {
                  setTrajetsServiceFilter(event.target.value);
                  setTrajetsPage(1);
                }}
                aria-label="Filtrer les trajets par service"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.nom} ({service.code})
                  </option>
                ))}
              </select>

              <select
                value={trajetsDirectionFilter}
                onChange={(event) => {
                  setTrajetsDirectionFilter(event.target.value as "" | DirectionTrajet);
                  setTrajetsPage(1);
                }}
                aria-label="Filtrer les trajets par direction"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Toutes les directions</option>
                <option value="vers_centrale">Vers centrale</option>
                <option value="vers_domicile">Vers domicile</option>
              </select>
            </div>
          </div>

          {trajetsError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{trajetsError}</span>
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Nom
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Direction
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Heure départ
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700">
                      Arrêts ordonnés
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Service
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Actif
                    </th>
                    <th scope="col" className="px-4 py-3 text-right font-semibold text-slate-700 whitespace-nowrap">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {trajetsLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                        <span className="inline-flex items-center gap-2">
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          <span>Chargement des trajets...</span>
                        </span>
                      </td>
                    </tr>
                  ) : trajets.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                        Aucun trajet trouvé.
                      </td>
                    </tr>
                  ) : (
                    trajets.map((item) => {
                      const orderedLabels =
                        item.arrets_details && item.arrets_details.length > 0
                          ? item.arrets_details.map((d) => d.nom)
                          : item.arrets_ordonnes.map(
                              (id) => arretById.get(id)?.nom ?? `Arrêt #${id}`,
                            );

                      return (
                        <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                            {item.nom}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                                item.direction === "vers_centrale"
                                  ? "border-blue-200 bg-blue-50 text-blue-700"
                                  : "border-amber-200 bg-amber-50 text-amber-700"
                              }`}
                            >
                              {DIRECTION_LABELS[item.direction]}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-700 whitespace-nowrap">
                            {formatTimeShort(item.heure_depart)}
                          </td>
                          <td className="px-4 py-3 text-slate-600 max-w-md">
                            {orderedLabels.length > 0 ? (
                              <span>{orderedLabels.join(" → ")}</span>
                            ) : (
                              <span className="text-slate-400">Aucun arrêt</span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                            {item.service_nom ??
                              serviceNameById.get(item.service_id) ??
                              `Service #${item.service_id}`}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                                item.actif
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                  : "border-slate-200 bg-slate-100 text-slate-600"
                              }`}
                            >
                              {item.actif ? "Actif" : "Inactif"}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1">
                              <EditIconButton onClick={() => openEditTrajetModal(item)} />
                              <DeleteIconButton
                                onClick={() => {
                                  setDeletingTrajet(item);
                                  setDeleteTrajetError(null);
                                }}
                              />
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
              page={trajetsPage}
              pages={trajetsPages}
              total={trajetsTotal}
              pageSize={PAGE_SIZE}
              onPageChange={setTrajetsPage}
            />
          </div>
        </div>
      )}

      {/* Panel 3 : Affectations Agents -> Arrêts */}
      {activeTab === "affectations" && (
        <div
          role="tabpanel"
          id="panel-transport-affectations"
          aria-labelledby="tab-transport-affectations"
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
                  placeholder="Rechercher un agent ou arrêt..."
                  aria-label="Rechercher une affectation"
                  className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <select
                value={affServiceFilter}
                onChange={(event) => {
                  setAffServiceFilter(event.target.value);
                  setAffArretFilter("");
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par service"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les services</option>
                {services.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.nom} ({service.code})
                  </option>
                ))}
              </select>

              <select
                value={affArretFilter}
                onChange={(event) => {
                  setAffArretFilter(event.target.value);
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par arrêt"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les arrêts</option>
                {filterArretsForAff.map((arret) => (
                  <option key={arret.id} value={arret.id}>
                    {arret.nom}
                  </option>
                ))}
              </select>

              <select
                value={affStatusFilter}
                onChange={(event) => {
                  setAffStatusFilter(event.target.value as "" | AffectationAgentArretStatus);
                  setAffPage(1);
                }}
                aria-label="Filtrer les affectations par statut"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Toutes</option>
                <option value="active">En cours</option>
                <option value="upcoming">À venir</option>
                <option value="past">Passées</option>
              </select>
            </div>
          </div>

          {affError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{affError}</span>
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Agent
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Service
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Arrêt
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Période
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Statut
                    </th>
                    <th scope="col" className="px-4 py-3 text-right font-semibold text-slate-700 whitespace-nowrap">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {affLoading ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                        <span className="inline-flex items-center gap-2">
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          <span>Chargement des affectations...</span>
                        </span>
                      </td>
                    </tr>
                  ) : affectations.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                        Aucune affectation agent → arrêt trouvée.
                      </td>
                    </tr>
                  ) : (
                    affectations.map((item) => {
                      const badge = STATUS_BADGE_CONFIG[item.status];
                      const agentLabel =
                        item.user_nom || item.user_prenom
                          ? `${item.user_prenom ?? ""} ${item.user_nom ?? ""}`.trim()
                          : `Agent #${item.user_id}`;

                      return (
                        <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-4 py-3 whitespace-nowrap">
                            <div className="font-medium text-slate-900">{agentLabel}</div>
                            {item.user_matricule && (
                              <div className="text-xs text-slate-500">{item.user_matricule}</div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                            {item.service_nom ??
                              (item.service_id !== null
                                ? serviceNameById.get(item.service_id) ?? `Service #${item.service_id}`
                                : "—")}
                          </td>
                          <td className="px-4 py-3 text-slate-900 whitespace-nowrap">
                            {item.arret_navette_nom ||
                              arretById.get(item.arret_navette_id)?.nom ||
                              `Arrêt #${item.arret_navette_id}`}
                          </td>
                          <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                            {item.date_fin
                              ? `Du ${formatDateFr(item.date_debut)} au ${formatDateFr(item.date_fin)}`
                              : `Depuis le ${formatDateFr(item.date_debut)}`}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.className}`}
                            >
                              {badge.label}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1">
                              <EditIconButton onClick={() => openEditAffModal(item)} />
                              <DeleteIconButton
                                onClick={() => {
                                  setDeletingAff(item);
                                  setDeleteAffError(null);
                                }}
                              />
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
              page={affPage}
              pages={affPages}
              total={affTotal}
              pageSize={PAGE_SIZE}
              onPageChange={setAffPage}
            />
          </div>
        </div>
      )}

      {/* Panel 4 : Emails & Config */}
      {activeTab === "config" && (
        <div
          role="tabpanel"
          id="panel-transport-config"
          aria-labelledby="tab-transport-config"
          className="space-y-4"
        >
          {configsError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{configsError}</span>
            </div>
          )}

          {configsLoading ? (
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-10 text-center text-sm text-slate-500 shadow-sm">
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Chargement des configurations transport...</span>
              </span>
            </div>
          ) : configs.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-10 text-center text-sm text-slate-500 shadow-sm">
              Aucun service disponible.
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {configs.map((cfg) => {
                const draft = configDrafts[cfg.service_id] ?? {
                  email_transporteur: "",
                  email_interne: "",
                  actif: cfg.actif,
                };
                const isSaving = savingServiceId === cfg.service_id;
                const isSaved = savedServiceId === cfg.service_id;
                const cardError = configCardErrors[cfg.service_id];
                const serviceTitle =
                  cfg.service_nom ??
                  serviceNameById.get(cfg.service_id) ??
                  `Service #${cfg.service_id}`;

                return (
                  <section
                    key={cfg.service_id}
                    aria-label={`Configuration ${serviceTitle}`}
                    className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h2 className="text-base font-semibold text-slate-900">
                          {serviceTitle}
                          {cfg.service_code ? ` (${cfg.service_code})` : ""}
                        </h2>
                      </div>
                      <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none">
                        <input
                          type="checkbox"
                          checked={draft.actif}
                          onChange={(event) =>
                            updateConfigDraft(cfg.service_id, {
                              actif: event.target.checked,
                            })
                          }
                          className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                        />
                        <span>Actif</span>
                      </label>
                    </div>

                    {cardError && (
                      <div
                        role="alert"
                        className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
                      >
                        <AlertCircle
                          className="h-4 w-4 mt-0.5 shrink-0 text-red-600"
                          aria-hidden="true"
                        />
                        <span>{cardError}</span>
                      </div>
                    )}

                    {isSaved && (
                      <div
                        role="status"
                        className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800"
                      >
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                        <span>Configuration enregistrée.</span>
                      </div>
                    )}

                    <div className="space-y-3">
                      <div className="space-y-1.5">
                        <label
                          htmlFor={`cfg-transporteur-${cfg.service_id}`}
                          className="block text-sm font-medium text-slate-700"
                        >
                          Email transporteur
                        </label>
                        <input
                          id={`cfg-transporteur-${cfg.service_id}`}
                          type="email"
                          value={draft.email_transporteur}
                          onChange={(event) =>
                            updateConfigDraft(cfg.service_id, {
                              email_transporteur: event.target.value,
                            })
                          }
                          placeholder="transporteur@exemple.nc"
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                        />
                      </div>

                      <div className="space-y-1.5">
                        <label
                          htmlFor={`cfg-interne-${cfg.service_id}`}
                          className="block text-sm font-medium text-slate-700"
                        >
                          Email interne
                        </label>
                        <input
                          id={`cfg-interne-${cfg.service_id}`}
                          type="email"
                          value={draft.email_interne}
                          onChange={(event) =>
                            updateConfigDraft(cfg.service_id, {
                              email_interne: event.target.value,
                            })
                          }
                          placeholder="logistique@enercal.nc"
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                        />
                      </div>
                    </div>

                    <div className="flex justify-end pt-1">
                      <button
                        type="button"
                        onClick={() => void handleSaveConfig(cfg.service_id)}
                        disabled={isSaving}
                        className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {isSaving && (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        )}
                        <span>Enregistrer</span>
                      </button>
                    </div>
                  </section>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Modal Arrêt navette */}
      <Modal
        isOpen={arretModalOpen}
        onClose={closeArretModal}
        title={editingArret ? "Modifier l'arrêt navette" : "Nouvel arrêt navette"}
        size="md"
      >
        <form onSubmit={handleArretSubmit} className="space-y-4">
          {arretFormError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{arretFormError}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="arret-service" className="block text-sm font-medium text-slate-700">
              Service <span className="text-red-600">*</span>
            </label>
            <select
              id="arret-service"
              required
              value={arretForm.service_id}
              onChange={(event) =>
                setArretForm((prev) => ({ ...prev, service_id: event.target.value }))
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un service</option>
              {services.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.nom} ({service.code})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="arret-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="arret-nom"
              type="text"
              required
              maxLength={120}
              value={arretForm.nom}
              onChange={(event) =>
                setArretForm((prev) => ({ ...prev, nom: event.target.value }))
              }
              placeholder="Ex. Gare routière Moselle"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="arret-adresse" className="block text-sm font-medium text-slate-700">
              Adresse
            </label>
            <input
              id="arret-adresse"
              type="text"
              maxLength={255}
              value={arretForm.adresse}
              onChange={(event) =>
                setArretForm((prev) => ({ ...prev, adresse: event.target.value }))
              }
              placeholder="Adresse ou point de repère (optionnel)"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={arretForm.actif}
              onChange={(event) =>
                setArretForm((prev) => ({ ...prev, actif: event.target.checked }))
              }
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Actif</span>
          </label>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={closeArretModal}
              disabled={arretSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={arretSubmitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {arretSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>{editingArret ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal Trajet */}
      <Modal
        isOpen={trajetModalOpen}
        onClose={closeTrajetModal}
        title={editingTrajet ? "Modifier le trajet" : "Nouveau trajet"}
        size="lg"
      >
        <form onSubmit={handleTrajetSubmit} className="space-y-4">
          {trajetFormError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{trajetFormError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="trajet-service" className="block text-sm font-medium text-slate-700">
                Service <span className="text-red-600">*</span>
              </label>
              <select
                id="trajet-service"
                required
                value={trajetForm.service_id}
                onChange={(event) => handleTrajetServiceChange(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un service</option>
                {services.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.nom} ({service.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="trajet-nom" className="block text-sm font-medium text-slate-700">
                Nom <span className="text-red-600">*</span>
              </label>
              <input
                id="trajet-nom"
                type="text"
                required
                maxLength={120}
                value={trajetForm.nom}
                onChange={(event) =>
                  setTrajetForm((prev) => ({ ...prev, nom: event.target.value }))
                }
                placeholder="Ex. Navette Matin Nord"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="trajet-direction"
                className="block text-sm font-medium text-slate-700"
              >
                Direction <span className="text-red-600">*</span>
              </label>
              <select
                id="trajet-direction"
                required
                value={trajetForm.direction}
                onChange={(event) =>
                  setTrajetForm((prev) => ({
                    ...prev,
                    direction:
                      event.target.value === "vers_domicile"
                        ? "vers_domicile"
                        : "vers_centrale",
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="vers_centrale">Vers centrale</option>
                <option value="vers_domicile">Vers domicile</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="trajet-heure-depart"
                className="block text-sm font-medium text-slate-700"
              >
                Heure départ
              </label>
              <input
                id="trajet-heure-depart"
                type="time"
                value={trajetForm.heure_depart}
                onChange={(event) =>
                  setTrajetForm((prev) => ({ ...prev, heure_depart: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={trajetForm.actif}
              onChange={(event) =>
                setTrajetForm((prev) => ({ ...prev, actif: event.target.checked }))
              }
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Actif</span>
          </label>

          {/* Sélecteur d'arrêts ordonnés */}
          <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <p className="text-sm font-medium text-slate-800">Arrêts ordonnés</p>

            <div className="flex flex-col sm:flex-row gap-2">
              <select
                value={selectedArretToAdd}
                onChange={(event) => setSelectedArretToAdd(event.target.value)}
                aria-label="Sélectionner un arrêt à ajouter"
                disabled={!trajetForm.service_id || availableArretsToAdd.length === 0}
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-100 disabled:text-slate-500"
              >
                <option value="">
                  {!trajetForm.service_id
                    ? "Choisissez d'abord un service"
                    : availableArretsToAdd.length === 0
                      ? "Aucun autre arrêt disponible pour ce service"
                      : "Choisir un arrêt à ajouter..."}
                </option>
                {availableArretsToAdd.map((arret) => (
                  <option key={arret.id} value={arret.id}>
                    {arret.nom}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={handleAddArretToTrajet}
                disabled={!selectedArretToAdd}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Ajouter l&apos;arrêt</span>
              </button>
            </div>

            {trajetForm.arrets_ordonnes.length === 0 ? (
              <p className="text-xs text-slate-500 pt-1">
                Aucun arrêt ajouté pour l&apos;instant.
              </p>
            ) : (
              <ol className="space-y-1.5 pt-1">
                {trajetForm.arrets_ordonnes.map((arretId, index) => {
                  const arret = arretById.get(arretId);
                  const label = arret?.nom ?? `Arrêt #${arretId}`;
                  return (
                    <li
                      key={arretId}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
                          {index + 1}
                        </span>
                        <span className="truncate font-medium text-slate-900">{label}</span>
                      </span>
                      <span className="inline-flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => handleMoveArret(index, -1)}
                          disabled={index === 0}
                          aria-label={`Monter ${label}`}
                          title="Monter"
                          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-30"
                        >
                          <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleMoveArret(index, 1)}
                          disabled={index === trajetForm.arrets_ordonnes.length - 1}
                          aria-label={`Descendre ${label}`}
                          title="Descendre"
                          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-30"
                        >
                          <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRemoveArretFromTrajet(arretId)}
                          aria-label={`Retirer ${label}`}
                          title="Retirer"
                          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-400 hover:bg-red-50 hover:text-red-600 focus:outline-none focus:ring-2 focus:ring-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </span>
                    </li>
                  );
                })}
              </ol>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={closeTrajetModal}
              disabled={trajetSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={trajetSubmitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {trajetSubmitting && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>{editingTrajet ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal Affectation Agent -> Arrêt */}
      <Modal
        isOpen={affModalOpen}
        onClose={closeAffModal}
        title={
          editingAff
            ? "Modifier l'affectation agent → arrêt"
            : "Nouvelle affectation agent → arrêt"
        }
        size="md"
      >
        <form onSubmit={handleAffSubmit} className="space-y-4">
          {affFormError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{affFormError}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="aff-service" className="block text-sm font-medium text-slate-700">
              Service <span className="text-red-600">*</span>
            </label>
            <select
              id="aff-service"
              required
              value={affForm.service_id}
              onChange={(event) => handleAffServiceChange(event.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un service</option>
              {services.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.nom} ({service.code})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="aff-arret" className="block text-sm font-medium text-slate-700">
              Arrêt navette <span className="text-red-600">*</span>
            </label>
            <select
              id="aff-arret"
              required
              value={affForm.arret_navette_id}
              onChange={(event) =>
                setAffForm((prev) => ({ ...prev, arret_navette_id: event.target.value }))
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un arrêt</option>
              {modalArretsForAff.map((arret) => (
                <option key={arret.id} value={arret.id}>
                  {arret.nom}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="aff-agent" className="block text-sm font-medium text-slate-700">
              Agent <span className="text-red-600">*</span>
            </label>
            <select
              id="aff-agent"
              required
              value={affForm.user_id}
              onChange={(event) =>
                setAffForm((prev) => ({ ...prev, user_id: event.target.value }))
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un agent</option>
              {modalAgentsForAff.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.prenom} {agent.nom} ({agent.matricule})
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label
                htmlFor="aff-date-debut"
                className="block text-sm font-medium text-slate-700"
              >
                Date début <span className="text-red-600">*</span>
              </label>
              <input
                id="aff-date-debut"
                type="date"
                required
                value={affForm.date_debut}
                onChange={(event) =>
                  setAffForm((prev) => ({ ...prev, date_debut: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="aff-date-fin" className="block text-sm font-medium text-slate-700">
                Date fin
              </label>
              <input
                id="aff-date-fin"
                type="date"
                value={affForm.date_fin}
                onChange={(event) =>
                  setAffForm((prev) => ({ ...prev, date_fin: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={closeAffModal}
              disabled={affSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={affSubmitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {affSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>{editingAff ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialogs de suppression */}
      <ConfirmDialog
        isOpen={deletingArret !== null}
        title="Supprimer l'arrêt navette"
        message={
          deletingArret
            ? `Voulez-vous vraiment supprimer l'arrêt « ${deletingArret.nom} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={deleteArretLoading}
        error={deleteArretError}
        blockedContext={deleteArretBlocked}
        onConfirm={handleConfirmDeleteArret}
        onCancel={() => {
          if (!deleteArretLoading) {
            setDeletingArret(null);
            setDeleteArretError(null);
            setDeleteArretBlocked(null);
          }
        }}
      />

      <ConfirmDialog
        isOpen={deletingTrajet !== null}
        title="Supprimer le trajet"
        message={
          deletingTrajet
            ? `Voulez-vous vraiment supprimer le trajet « ${deletingTrajet.nom} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={deleteTrajetLoading}
        error={deleteTrajetError}
        onConfirm={handleConfirmDeleteTrajet}
        onCancel={() => {
          if (!deleteTrajetLoading) {
            setDeletingTrajet(null);
            setDeleteTrajetError(null);
          }
        }}
      />

      <ConfirmDialog
        isOpen={deletingAff !== null}
        title="Supprimer l'affectation"
        message={
          deletingAff
            ? `Voulez-vous vraiment supprimer l'affectation de ${
                `${deletingAff.user_prenom ?? ""} ${deletingAff.user_nom ?? ""}`.trim() ||
                `l'agent #${deletingAff.user_id}`
              } à l'arrêt « ${deletingAff.arret_navette_nom || `#${deletingAff.arret_navette_id}`} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={deleteAffLoading}
        error={deleteAffError}
        onConfirm={handleConfirmDeleteAff}
        onCancel={() => {
          if (!deleteAffLoading) {
            setDeletingAff(null);
            setDeleteAffError(null);
          }
        }}
      />
    </div>
  );
}
