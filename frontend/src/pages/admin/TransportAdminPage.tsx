import { Fragment, useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import TransportListsTab from "../../components/admin/TransportListsTab";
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
import { computeTrajetPreview, formatHHMM } from "../../lib/trajetSchedule";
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

type TransportTab = "arrets" | "trajets" | "affectations" | "listes" | "config";

interface TabDefinition {
  id: TransportTab;
  label: string;
}

const TRANSPORT_TABS: TabDefinition[] = [
  { id: "arrets", label: "Arrêts navette" },
  { id: "trajets", label: "Trajets" },
  { id: "affectations", label: "Affectations Agents → Arrêts" },
  { id: "listes", label: "Listes de transport" },
  { id: "config", label: "Emails & Config" },
];

const DIRECTION_LABELS: Record<DirectionTrajet, string> = {
  vers_centrale: "Vers service",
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
    label: "Historique",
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

function addDaysIso(dateIso: string, deltaDays: number): string {
  const parts = dateIso.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return dateIso;
  }
  const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + deltaDays));
  return dt.toISOString().slice(0, 10);
}

function formatPeriodeLabel(dateDebut: string, dateFin: string | null): string {
  return dateFin
    ? `Du ${formatDateFr(dateDebut)} au ${formatDateFr(dateFin)}`
    : `Depuis le ${formatDateFr(dateDebut)}`;
}

function getOpenPreviousConflict(
  items: AffectationAgentArret[],
  dateDebut: string,
): AffectationAgentArret | null {
  if (!dateDebut) {
    return null;
  }
  const candidates = items
    .filter((item) => item.date_fin === null && item.date_debut < dateDebut)
    .sort((a, b) => b.date_debut.localeCompare(a.date_debut) || b.id - a.id);
  return candidates[0] ?? null;
}

function getSuggestedNextDateDebut(items: AffectationAgentArret[]): string {
  if (items.length === 0) {
    return todayIso();
  }
  if (items.some((item) => item.date_fin === null)) {
    return todayIso();
  }
  const maxDateFin = items.reduce(
    (max, item) =>
      item.date_fin && item.date_fin > max ? item.date_fin : max,
    items[0].date_fin ?? items[0].date_debut,
  );
  return addDaysIso(maxDateFin, 1);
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

interface TrajetArretFormItem {
  arret_navette_id: number;
  temps_precedent_minutes: number;
}

interface TrajetHoraireFormItem {
  heure_sur_site: string;
  heure_depart_theorique: string;
}

interface TrajetFormState {
  service_id: string;
  nom: string;
  direction: DirectionTrajet;
  parent_trajet_ids: number[];
  temps_vers_service_minutes: number;
  heure_depart: string;
  actif: boolean;
  arrets: TrajetArretFormItem[];
  horaires: TrajetHoraireFormItem[];
}

interface AffectationFormState {
  service_id: string;
  user_id: string;
  arret_navette_id: string;
  date_debut: string;
  date_fin: string;
  close_previous: boolean;
}

interface AgentArretGroup {
  user_id: number;
  agentLabel: string;
  user_nom: string;
  user_prenom: string;
  user_matricule: string | null;
  service_id: number | null;
  service_nom: string | null;
  activeItems: AffectationAgentArret[];
  upcomingItems: AffectationAgentArret[];
  pastItems: AffectationAgentArret[];
  allItems: AffectationAgentArret[];
}

interface InlineAddArretFormState {
  arret_navette_id: string;
  date_debut: string;
  date_fin: string;
  close_previous: boolean;
}

interface InlineEditArretFormState {
  affectation_id: number;
  service_id: number | null;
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
  const [allTrajets, setAllTrajets] = useState<Trajet[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [refError, setRefError] = useState<string | null>(null);

  const serviceNameById = useMemo(() => {
    const map = new Map<number, string>();
    for (const s of services) {
      map.set(s.id, s.nom);
    }
    return map;
  }, [services]);

  const serviceCodeById = useMemo(() => {
    const map = new Map<number, string>();
    for (const s of services) {
      map.set(s.id, s.code);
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

  const loadReferenceData = useCallback(async () => {
    const [svcRes, agRes, arRes, trRes] = await Promise.allSettled([
      fetchAllPages((page, pageSize) => listServices({ page, page_size: pageSize }), 200),
      fetchAllPages(
        (page, pageSize) =>
          listAgents({ page, page_size: pageSize, include_departed: false }),
        200,
      ),
      fetchAllPages(
        (page, pageSize) => listArretsNavette({ page, page_size: pageSize }),
        200,
      ),
      fetchAllPages((page, pageSize) => listTrajets({ page, page_size: pageSize }), 200),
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
    if (arRes.status === "fulfilled") {
      setAllArrets(arRes.value);
    } else {
      errors.push(
        `Arrêts : ${getErrorMessage(arRes.reason, "chargement impossible")}`,
      );
    }
    if (trRes.status === "fulfilled") {
      setAllTrajets(trRes.value);
    } else {
      errors.push(
        `Trajets : ${getErrorMessage(trRes.reason, "chargement impossible")}`,
      );
    }
    setRefError(errors.length > 0 ? errors.join(" • ") : null);
  }, []);

  const loadAllArrets = useCallback(async () => {
    try {
      const items = await fetchAllPages(
        (page, pageSize) => listArretsNavette({ page, page_size: pageSize }),
        200,
      );
      setAllArrets(items);
    } catch (err) {
      setRefError(`Arrêts : ${getErrorMessage(err, "chargement impossible")}`);
    }
  }, []);

  const loadAllTrajets = useCallback(async () => {
    try {
      const items = await fetchAllPages(
        (page, pageSize) => listTrajets({ page, page_size: pageSize }),
        200,
      );
      setAllTrajets(items);
    } catch (err) {
      setRefError(`Trajets : ${getErrorMessage(err, "chargement impossible")}`);
    }
  }, []);

  useEffect(() => {
    void loadReferenceData();
  }, [loadReferenceData]);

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
    parent_trajet_ids: [],
    temps_vers_service_minutes: 0,
    heure_depart: "",
    actif: true,
    arrets: [],
    horaires: [],
  });
  const [selectedArretToAdd, setSelectedArretToAdd] = useState("");
  const [newHoraireSite, setNewHoraireSite] = useState("");
  const [newHoraireDepart, setNewHoraireDepart] = useState("");
  const [editingHoraireIdx, setEditingHoraireIdx] = useState<number | null>(null);
  const [editHoraireSite, setEditHoraireSite] = useState("");
  const [editHoraireDepart, setEditHoraireDepart] = useState("");
  const [trajetFormError, setTrajetFormError] = useState<string | null>(null);
  const [trajetSubmitting, setTrajetSubmitting] = useState(false);

  const [deletingTrajet, setDeletingTrajet] = useState<Trajet | null>(null);
  const [deleteTrajetError, setDeleteTrajetError] = useState<string | null>(null);
  const [deleteTrajetBlocked, setDeleteTrajetBlocked] =
    useState<DeletionBlockContext | null>(null);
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
        (a) => !trajetForm.arrets.some((item) => item.arret_navette_id === a.id),
      ),
    [trajetServiceArrets, trajetForm.arrets],
  );

  const editingTrajetHasEnfants = Boolean(
    editingTrajet && editingTrajet.enfants && editingTrajet.enfants.length > 0,
  );

  const availableParentTrajets = useMemo(() => {
    if (!trajetForm.service_id) {
      return [];
    }
    const svcId = Number(trajetForm.service_id);
    return allTrajets.filter(
      (t) =>
        t.service_id === svcId &&
        t.direction === trajetForm.direction &&
        t.parent_trajet_id === null &&
        (t.parent_trajet_ids?.length ?? 0) === 0 &&
        t.id !== editingTrajet?.id,
    );
  }, [allTrajets, trajetForm.service_id, trajetForm.direction, editingTrajet]);

  const selectedParentTrajets = useMemo(() => {
    if (trajetForm.parent_trajet_ids.length === 0) {
      return [];
    }
    const byId = new Map<number, Trajet>();
    for (const t of allTrajets) {
      byId.set(t.id, t);
    }
    return trajetForm.parent_trajet_ids
      .map((id) => byId.get(id))
      .filter((t): t is Trajet => Boolean(t));
  }, [allTrajets, trajetForm.parent_trajet_ids]);

  const trajetPreview = useMemo(() => {
    const stopsForPreview = trajetForm.arrets.map((item, idx) => ({
      arret_navette_id: item.arret_navette_id,
      nom: arretById.get(item.arret_navette_id)?.nom ?? `Arrêt #${item.arret_navette_id}`,
      temps_precedent_minutes: idx === 0 ? 0 : item.temps_precedent_minutes,
    }));

    const parentInputs = selectedParentTrajets.map((p) => ({
      direction: p.direction,
      arrets:
        p.arrets_details && p.arrets_details.length > 0
          ? p.arrets_details.map((d, idx) => ({
              arret_navette_id: d.id,
              nom: d.nom,
              temps_precedent_minutes: idx === 0 ? 0 : (d.temps_precedent_minutes ?? 0),
            }))
          : p.arrets_ordonnes.map((id) => ({
              arret_navette_id: id,
              nom: arretById.get(id)?.nom ?? `Arrêt #${id}`,
              temps_precedent_minutes: 0,
            })),
      temps_vers_service_minutes: p.temps_vers_service_minutes ?? 0,
      horaires: (p.horaires ?? []).map((h) => ({
        heure_sur_site: formatHHMM(h.heure_sur_site),
        heure_depart_theorique: formatHHMM(h.heure_depart_theorique) || null,
      })),
      horaires_effectifs: p.horaires_effectifs,
    }));

    return computeTrajetPreview({
      direction: trajetForm.direction,
      arrets: stopsForPreview,
      temps_vers_service_minutes:
        trajetForm.direction === "vers_centrale" || trajetForm.parent_trajet_ids.length === 0
          ? 0
          : trajetForm.temps_vers_service_minutes,
      horaires: trajetForm.horaires.map((h) => ({
        heure_sur_site: formatHHMM(h.heure_sur_site),
        heure_depart_theorique: formatHHMM(h.heure_depart_theorique) || null,
      })),
      parents: parentInputs,
    });
  }, [trajetForm, arretById, selectedParentTrajets]);

  const openCreateTrajetModal = () => {
    setEditingTrajet(null);
    setTrajetForm({
      service_id: trajetsServiceFilter || (services[0] ? String(services[0].id) : ""),
      nom: "",
      direction: "vers_centrale",
      parent_trajet_ids: [],
      temps_vers_service_minutes: 0,
      heure_depart: "",
      actif: true,
      arrets: [],
      horaires: [],
    });
    setSelectedArretToAdd("");
    setNewHoraireSite("");
    setNewHoraireDepart("");
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
    setTrajetFormError(null);
    setTrajetModalOpen(true);
  };

  const openEditTrajetModal = (item: Trajet) => {
    setEditingTrajet(item);
    const initialArrets: TrajetArretFormItem[] =
      item.arrets_details && item.arrets_details.length > 0
        ? item.arrets_details.map((d, idx) => ({
            arret_navette_id: d.id,
            temps_precedent_minutes: idx === 0 ? 0 : (d.temps_precedent_minutes ?? 0),
          }))
        : item.arrets_ordonnes.map((id) => ({
            arret_navette_id: id,
            temps_precedent_minutes: 0,
          }));
    const initialHoraires: TrajetHoraireFormItem[] = (item.horaires ?? []).map((h) => ({
      heure_sur_site: formatHHMM(h.heure_sur_site),
      heure_depart_theorique: formatHHMM(h.heure_depart_theorique),
    }));
    const initialParentIds =
      item.parent_trajet_ids && item.parent_trajet_ids.length > 0
        ? [...item.parent_trajet_ids]
        : item.parent_trajet_id !== null && item.parent_trajet_id !== undefined
          ? [item.parent_trajet_id]
          : [];
    setTrajetForm({
      service_id: String(item.service_id),
      nom: item.nom,
      direction: item.direction,
      parent_trajet_ids: initialParentIds,
      temps_vers_service_minutes:
        item.direction === "vers_centrale" || initialParentIds.length === 0
          ? 0
          : (item.temps_vers_service_minutes ?? 0),
      heure_depart: item.heure_depart ? item.heure_depart.slice(0, 5) : "",
      actif: item.actif,
      arrets: initialArrets,
      horaires: initialHoraires,
    });
    setSelectedArretToAdd("");
    setNewHoraireSite("");
    setNewHoraireDepart("");
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
    setTrajetFormError(null);
    setTrajetModalOpen(true);
  };

  const closeTrajetModal = () => {
    if (trajetSubmitting) {
      return;
    }
    setTrajetModalOpen(false);
    setEditingTrajet(null);
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
    setTrajetFormError(null);
  };

  const handleTrajetServiceChange = (newServiceId: string) => {
    const parsedSvc = Number(newServiceId);
    setTrajetForm((prev) => {
      const nextParentIds = prev.parent_trajet_ids.filter((pid) =>
        allTrajets.some(
          (t) =>
            t.id === pid &&
            t.service_id === parsedSvc &&
            t.direction === prev.direction &&
            t.parent_trajet_id === null &&
            (t.parent_trajet_ids?.length ?? 0) === 0,
        ),
      );
      const filtered = prev.arrets.filter((item) => {
        const found = arretById.get(item.arret_navette_id);
        return found ? found.service_id === parsedSvc : false;
      });
      return {
        ...prev,
        service_id: newServiceId,
        parent_trajet_ids: nextParentIds,
        temps_vers_service_minutes:
          prev.direction === "vers_centrale" || nextParentIds.length === 0
            ? 0
            : prev.temps_vers_service_minutes,
        arrets: filtered.map((item, idx) =>
          idx === 0 ? { ...item, temps_precedent_minutes: 0 } : item,
        ),
      };
    });
    setSelectedArretToAdd("");
  };

  const handleTrajetDirectionChange = (newDirection: DirectionTrajet) => {
    setTrajetForm((prev) => {
      const parsedSvc = Number(prev.service_id);
      const nextParentIds = prev.parent_trajet_ids.filter((pid) =>
        allTrajets.some(
          (t) =>
            t.id === pid &&
            t.service_id === parsedSvc &&
            t.direction === newDirection &&
            t.parent_trajet_id === null &&
            (t.parent_trajet_ids?.length ?? 0) === 0,
        ),
      );
      return {
        ...prev,
        direction: newDirection,
        parent_trajet_ids: nextParentIds,
        temps_vers_service_minutes:
          newDirection === "vers_centrale" || nextParentIds.length === 0
            ? 0
            : prev.temps_vers_service_minutes,
      };
    });
  };

  const handleToggleParentTrajet = (parentId: number) => {
    setTrajetForm((prev) => {
      const exists = prev.parent_trajet_ids.includes(parentId);
      const nextParentIds = exists
        ? prev.parent_trajet_ids.filter((id) => id !== parentId)
        : [...prev.parent_trajet_ids, parentId];
      return {
        ...prev,
        parent_trajet_ids: nextParentIds,
        temps_vers_service_minutes:
          prev.direction === "vers_centrale" || nextParentIds.length === 0
            ? 0
            : prev.temps_vers_service_minutes,
      };
    });
  };

  const handleAddArretToTrajet = () => {
    const arretId = Number(selectedArretToAdd);
    if (!selectedArretToAdd || Number.isNaN(arretId)) {
      return;
    }
    if (trajetForm.arrets.some((item) => item.arret_navette_id === arretId)) {
      return;
    }
    setTrajetForm((prev) => ({
      ...prev,
      arrets: [
        ...prev.arrets,
        {
          arret_navette_id: arretId,
          temps_precedent_minutes: 0,
        },
      ],
    }));
    setSelectedArretToAdd("");
  };

  const handleRemoveArretFromTrajet = (arretId: number) => {
    setTrajetForm((prev) => {
      const next = prev.arrets.filter((item) => item.arret_navette_id !== arretId);
      return {
        ...prev,
        arrets: next.map((item, idx) =>
          idx === 0 ? { ...item, temps_precedent_minutes: 0 } : item,
        ),
      };
    });
  };

  const handleMoveArret = (index: number, delta: -1 | 1) => {
    setTrajetForm((prev) => {
      const next = [...prev.arrets];
      const targetIndex = index + delta;
      if (targetIndex < 0 || targetIndex >= next.length) {
        return prev;
      }
      const temp = next[index];
      next[index] = next[targetIndex];
      next[targetIndex] = temp;
      return {
        ...prev,
        arrets: next.map((item, idx) =>
          idx === 0 ? { ...item, temps_precedent_minutes: 0 } : item,
        ),
      };
    });
  };

  const handleArretMinutesChange = (index: number, rawValue: string) => {
    const parsed = rawValue === "" ? 0 : Math.min(1440, Math.max(0, Number(rawValue) || 0));
    setTrajetForm((prev) => ({
      ...prev,
      arrets: prev.arrets.map((item, idx) =>
        idx === index
          ? { ...item, temps_precedent_minutes: idx === 0 ? 0 : parsed }
          : item,
      ),
    }));
  };

  const handleAddHoraire = () => {
    setTrajetFormError(null);
    const site = formatHHMM(newHoraireSite);
    if (!site) {
      setTrajetFormError(
        trajetForm.direction === "vers_centrale"
          ? "Veuillez renseigner une heure d'arrivée sur site valide."
          : "Veuillez renseigner une heure de départ du site valide.",
      );
      return;
    }
    if (trajetForm.horaires.some((h) => formatHHMM(h.heure_sur_site) === site)) {
      setTrajetFormError(`L'horaire ${site} est déjà présent.`);
      return;
    }
    setTrajetForm((prev) => ({
      ...prev,
      horaires: [
        ...prev.horaires,
        {
          heure_sur_site: site,
          heure_depart_theorique: formatHHMM(newHoraireDepart),
        },
      ],
    }));
    setNewHoraireSite("");
    setNewHoraireDepart("");
  };

  const handleStartEditHoraire = (index: number) => {
    const target = trajetForm.horaires[index];
    if (!target) {
      return;
    }
    setTrajetFormError(null);
    setEditingHoraireIdx(index);
    setEditHoraireSite(formatHHMM(target.heure_sur_site));
    setEditHoraireDepart(formatHHMM(target.heure_depart_theorique));
  };

  const handleCancelEditHoraire = () => {
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
    setTrajetFormError(null);
  };

  const handleSaveEditHoraire = () => {
    if (editingHoraireIdx === null) {
      return;
    }
    setTrajetFormError(null);
    const site = formatHHMM(editHoraireSite);
    if (!site) {
      setTrajetFormError(
        trajetForm.direction === "vers_centrale"
          ? "Veuillez renseigner une heure d'arrivée sur site valide."
          : "Veuillez renseigner une heure de départ du site valide.",
      );
      return;
    }
    if (
      trajetForm.horaires.some(
        (h, idx) => idx !== editingHoraireIdx && formatHHMM(h.heure_sur_site) === site,
      )
    ) {
      setTrajetFormError(`L'horaire ${site} est déjà présent.`);
      return;
    }
    const depart = formatHHMM(editHoraireDepart);
    const targetIdx = editingHoraireIdx;
    setTrajetForm((prev) => ({
      ...prev,
      horaires: prev.horaires.map((h, idx) =>
        idx === targetIdx
          ? { heure_sur_site: site, heure_depart_theorique: depart }
          : h,
      ),
    }));
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
  };

  const handleRemoveHoraire = (index: number) => {
    setTrajetForm((prev) => ({
      ...prev,
      horaires: prev.horaires.filter((_, idx) => idx !== index),
    }));
    if (editingHoraireIdx === index) {
      setEditingHoraireIdx(null);
      setEditHoraireSite("");
      setEditHoraireDepart("");
    } else if (editingHoraireIdx !== null && editingHoraireIdx > index) {
      setEditingHoraireIdx(editingHoraireIdx - 1);
    }
  };

  const handleCopyParentHoraires = () => {
    if (selectedParentTrajets.length === 0) {
      return;
    }
    const seen = new Set<string>();
    for (const parent of selectedParentTrajets) {
      const source =
        parent.horaires_effectifs && parent.horaires_effectifs.length > 0
          ? parent.horaires_effectifs
          : parent.horaires ?? [];
      for (const h of source) {
        const site = formatHHMM(h.heure_sur_site);
        if (!site) continue;
        seen.add(site);
      }
    }
    const copied: TrajetHoraireFormItem[] = Array.from(seen)
      .sort((a, b) => a.localeCompare(b))
      .map((site) => ({
        heure_sur_site: site,
        heure_depart_theorique: "",
      }));
    setTrajetForm((prev) => ({ ...prev, horaires: copied }));
    setEditingHoraireIdx(null);
    setEditHoraireSite("");
    setEditHoraireDepart("");
    setTrajetFormError(null);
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

    let horairesSource = trajetForm.horaires;
    if (editingHoraireIdx !== null) {
      const editedSite = formatHHMM(editHoraireSite);
      if (!editedSite) {
        setTrajetFormError(
          trajetForm.direction === "vers_centrale"
            ? "Veuillez renseigner une heure d'arrivée sur site valide."
            : "Veuillez renseigner une heure de départ du site valide.",
        );
        return;
      }
      if (
        trajetForm.horaires.some(
          (h, idx) => idx !== editingHoraireIdx && formatHHMM(h.heure_sur_site) === editedSite,
        )
      ) {
        setTrajetFormError(`L'horaire ${editedSite} est déjà présent.`);
        return;
      }
      const editedDepart = formatHHMM(editHoraireDepart);
      horairesSource = trajetForm.horaires.map((h, idx) =>
        idx === editingHoraireIdx
          ? { heure_sur_site: editedSite, heure_depart_theorique: editedDepart }
          : h,
      );
    }

    const arretsPayload = trajetForm.arrets.map((item, idx) => ({
      arret_navette_id: item.arret_navette_id,
      ordre: idx + 1,
      temps_precedent_minutes: idx === 0 ? 0 : Math.max(0, item.temps_precedent_minutes || 0),
    }));
    const horairesPayload = horairesSource.map((h) => ({
      heure_sur_site: formatHHMM(h.heure_sur_site),
      heure_depart_theorique: formatHHMM(h.heure_depart_theorique) || null,
    }));

    const payload = {
      service_id: serviceId,
      nom: trimmedNom,
      direction: trajetForm.direction,
      parent_trajet_ids: trajetForm.parent_trajet_ids,
      parent_trajet_id: trajetForm.parent_trajet_ids[0] ?? null,
      temps_vers_service_minutes:
        trajetForm.direction === "vers_centrale" || trajetForm.parent_trajet_ids.length === 0
          ? 0
          : Math.max(0, trajetForm.temps_vers_service_minutes || 0),
      actif: trajetForm.actif,
      arrets: arretsPayload,
      arrets_ordonnes: arretsPayload.map((a) => a.arret_navette_id),
      horaires: horairesPayload,
      heure_depart:
        horairesPayload.length === 0 && editingTrajet?.heure_depart
          ? editingTrajet.heure_depart
          : null,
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
      await Promise.all([fetchTrajets(), loadAllTrajets()]);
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
    setDeleteTrajetBlocked(null);
    try {
      await deleteTrajet(deletingTrajet.id);
      setDeletingTrajet(null);
      if (trajets.length === 1 && trajetsPage > 1) {
        setTrajetsPage(trajetsPage - 1);
        await loadAllTrajets();
      } else {
        await Promise.all([fetchTrajets(), loadAllTrajets()]);
      }
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setDeleteTrajetBlocked(ctx);
      }
      setDeleteTrajetError(getErrorMessage(err, "Impossible de supprimer ce trajet."));
    } finally {
      setDeleteTrajetLoading(false);
    }
  };

  // -------------------------------------------------------------------------
  // Onglet 3 : Affectations Agents -> Arrêts (vue regroupée par agent)
  // -------------------------------------------------------------------------
  const [allAffectations, setAllAffectations] = useState<AffectationAgentArret[]>([]);
  const [affPage, setAffPage] = useState(1);
  const [affLoading, setAffLoading] = useState(false);
  const [affError, setAffError] = useState<string | null>(null);
  const [affServiceFilter, setAffServiceFilter] = useState("");
  const [affArretFilter, setAffArretFilter] = useState("");
  const [affStatusFilter, setAffStatusFilter] = useState<"" | AffectationAgentArretStatus>("");
  const [affSearch, setAffSearch] = useState("");

  const [expandedAffUserIds, setExpandedAffUserIds] = useState<Set<number>>(
    () => new Set(),
  );
  const [inlineAddForms, setInlineAddForms] = useState<
    Record<number, InlineAddArretFormState>
  >({});
  const [inlineAddErrors, setInlineAddErrors] = useState<Record<number, string | null>>(
    {},
  );
  const [inlineAddSubmittingUserId, setInlineAddSubmittingUserId] = useState<
    number | null
  >(null);
  const [inlineEditAff, setInlineEditAff] = useState<InlineEditArretFormState | null>(
    null,
  );
  const [inlineEditError, setInlineEditError] = useState<string | null>(null);
  const [inlineEditSubmitting, setInlineEditSubmitting] = useState(false);

  const [affModalOpen, setAffModalOpen] = useState(false);
  const [affForm, setAffForm] = useState<AffectationFormState>({
    service_id: "",
    user_id: "",
    arret_navette_id: "",
    date_debut: todayIso(),
    date_fin: "",
    close_previous: true,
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
      const items = await fetchAllPages(
        (page, pageSize) => listAffectationsAgentArret({ page, page_size: pageSize }),
        200,
      );
      setAllAffectations(items);
    } catch (err) {
      setAffError(
        getErrorMessage(err, "Impossible de charger les affectations agents → arrêts."),
      );
    } finally {
      setAffLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === "affectations") {
      void fetchAffectations();
    }
  }, [activeTab, fetchAffectations]);

  const allAffGroups = useMemo<AgentArretGroup[]>(() => {
    const byUser = new Map<number, AffectationAgentArret[]>();
    for (const aff of allAffectations) {
      const bucket = byUser.get(aff.user_id);
      if (bucket) {
        bucket.push(aff);
      } else {
        byUser.set(aff.user_id, [aff]);
      }
    }

    const groups: AgentArretGroup[] = [];
    for (const [userId, items] of byUser.entries()) {
      const activeItems = items
        .filter((i) => i.status === "active")
        .sort((a, b) => a.date_debut.localeCompare(b.date_debut) || a.id - b.id);
      const upcomingItems = items
        .filter((i) => i.status === "upcoming")
        .sort((a, b) => a.date_debut.localeCompare(b.date_debut) || a.id - b.id);
      const pastItems = items
        .filter((i) => i.status === "past")
        .sort((a, b) => b.date_debut.localeCompare(a.date_debut) || b.id - a.id);
      const primary = activeItems[0] ?? upcomingItems[0] ?? pastItems[0] ?? items[0];
      const userNom = primary.user_nom ?? "";
      const userPrenom = primary.user_prenom ?? "";
      const agentLabel =
        userNom || userPrenom
          ? `${userPrenom} ${userNom}`.trim()
          : `Agent #${userId}`;

      groups.push({
        user_id: userId,
        agentLabel,
        user_nom: userNom,
        user_prenom: userPrenom,
        user_matricule: primary.user_matricule,
        service_id: primary.service_id,
        service_nom: primary.service_nom,
        activeItems,
        upcomingItems,
        pastItems,
        allItems: [...items],
      });
    }

    return groups.sort(
      (a, b) =>
        a.user_nom.localeCompare(b.user_nom, "fr") ||
        a.user_prenom.localeCompare(b.user_prenom, "fr") ||
        a.user_id - b.user_id,
    );
  }, [allAffectations]);

  const filteredAffGroups = useMemo(() => {
    const svcId = affServiceFilter ? Number(affServiceFilter) : null;
    const arretId = affArretFilter ? Number(affArretFilter) : null;
    const needle = affSearch.trim().toLowerCase();

    return allAffGroups.filter((group) => {
      const agentMatchesSearch =
        !needle ||
        group.agentLabel.toLowerCase().includes(needle) ||
        (group.user_matricule ?? "").toLowerCase().includes(needle);

      return group.allItems.some((item) => {
        if (svcId !== null && item.service_id !== svcId) {
          return false;
        }
        if (arretId !== null && item.arret_navette_id !== arretId) {
          return false;
        }
        if (affStatusFilter && item.status !== affStatusFilter) {
          return false;
        }
        if (needle && !agentMatchesSearch) {
          const arretName =
            item.arret_navette_nom ||
            arretById.get(item.arret_navette_id)?.nom ||
            "";
          if (!arretName.toLowerCase().includes(needle)) {
            return false;
          }
        }
        return true;
      });
    });
  }, [
    allAffGroups,
    affServiceFilter,
    affArretFilter,
    affStatusFilter,
    affSearch,
    arretById,
  ]);

  const affTotal = filteredAffGroups.length;
  const affPages = Math.max(1, Math.ceil(affTotal / PAGE_SIZE));
  const currentAffPage = Math.min(affPage, affPages);
  const paginatedAffGroups = useMemo(
    () =>
      filteredAffGroups.slice(
        (currentAffPage - 1) * PAGE_SIZE,
        currentAffPage * PAGE_SIZE,
      ),
    [filteredAffGroups, currentAffPage],
  );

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
    return selectableAgents.filter((ag) => ag.service_id === svcId);
  }, [selectableAgents, affForm.service_id]);

  const modalOpenPrev = useMemo(() => {
    if (!affForm.user_id) {
      return null;
    }
    const userId = Number(affForm.user_id);
    if (Number.isNaN(userId)) {
      return null;
    }
    const userItems = allAffectations.filter((item) => item.user_id === userId);
    return getOpenPreviousConflict(userItems, affForm.date_debut);
  }, [allAffectations, affForm.user_id, affForm.date_debut]);

  const getInlineAddForm = (group: AgentArretGroup): InlineAddArretFormState =>
    inlineAddForms[group.user_id] ?? {
      arret_navette_id: "",
      date_debut: getSuggestedNextDateDebut(group.allItems),
      date_fin: "",
      close_previous: true,
    };

  const updateInlineAddForm = (
    group: AgentArretGroup,
    patch: Partial<InlineAddArretFormState>,
  ) => {
    setInlineAddForms((prev) => ({
      ...prev,
      [group.user_id]: {
        ...(prev[group.user_id] ?? {
          arret_navette_id: "",
          date_debut: getSuggestedNextDateDebut(group.allItems),
          date_fin: "",
          close_previous: true,
        }),
        ...patch,
      },
    }));
    setInlineAddErrors((prev) => ({ ...prev, [group.user_id]: null }));
  };

  const toggleAffGroupExpanded = (userId: number) => {
    setExpandedAffUserIds((prev) => {
      const next = new Set(prev);
      if (next.has(userId)) {
        next.delete(userId);
      } else {
        next.add(userId);
      }
      return next;
    });
  };

  const handleOpenInlineAddForGroup = (group: AgentArretGroup) => {
    setExpandedAffUserIds((prev) => {
      const next = new Set(prev);
      next.add(group.user_id);
      return next;
    });
    setInlineAddForms((prev) => {
      if (prev[group.user_id]) {
        return prev;
      }
      return {
        ...prev,
        [group.user_id]: {
          arret_navette_id: "",
          date_debut: getSuggestedNextDateDebut(group.allItems),
          date_fin: "",
          close_previous: true,
        },
      };
    });
    setInlineAddErrors((prev) => ({ ...prev, [group.user_id]: null }));
    setTimeout(() => {
      document.getElementById(`inline-add-arret-${group.user_id}`)?.focus();
    }, 0);
  };

  const handleInlineAddSubmit = async (
    event: FormEvent<HTMLFormElement>,
    group: AgentArretGroup,
  ) => {
    event.preventDefault();
    const form = getInlineAddForm(group);
    setInlineAddErrors((prev) => ({ ...prev, [group.user_id]: null }));

    const arretId = Number(form.arret_navette_id);
    if (!form.arret_navette_id || Number.isNaN(arretId)) {
      setInlineAddErrors((prev) => ({
        ...prev,
        [group.user_id]: "Veuillez sélectionner un arrêt navette.",
      }));
      return;
    }
    if (!form.date_debut) {
      setInlineAddErrors((prev) => ({
        ...prev,
        [group.user_id]: "Veuillez renseigner la date de début.",
      }));
      return;
    }
    if (form.date_fin && form.date_fin < form.date_debut) {
      setInlineAddErrors((prev) => ({
        ...prev,
        [group.user_id]:
          "La date de fin ne peut pas être antérieure à la date de début.",
      }));
      return;
    }

    const openPrev = getOpenPreviousConflict(group.allItems, form.date_debut);
    const shouldClosePrevious = Boolean(openPrev && form.close_previous);
    const dateFin = form.date_fin.trim() === "" ? null : form.date_fin.trim();

    setInlineAddSubmittingUserId(group.user_id);
    try {
      await createAffectationAgentArret({
        user_id: group.user_id,
        arret_navette_id: arretId,
        date_debut: form.date_debut,
        date_fin: dateFin,
        ...(shouldClosePrevious ? { close_previous: true } : {}),
      });
      setInlineAddForms((prev) => {
        const next = { ...prev };
        delete next[group.user_id];
        return next;
      });
      await fetchAffectations();
    } catch (err) {
      setInlineAddErrors((prev) => ({
        ...prev,
        [group.user_id]: getErrorMessage(
          err,
          "Une erreur est survenue lors de l'ajout de la période.",
        ),
      }));
    } finally {
      setInlineAddSubmittingUserId(null);
    }
  };

  const handleStartInlineEditAff = (item: AffectationAgentArret) => {
    setInlineEditError(null);
    setInlineEditAff({
      affectation_id: item.id,
      service_id: item.service_id,
      arret_navette_id: String(item.arret_navette_id),
      date_debut: item.date_debut,
      date_fin: item.date_fin ?? "",
    });
  };

  const handleSaveInlineEditAff = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!inlineEditAff) {
      return;
    }
    setInlineEditError(null);

    const arretId = Number(inlineEditAff.arret_navette_id);
    if (!inlineEditAff.arret_navette_id || Number.isNaN(arretId)) {
      setInlineEditError("Veuillez sélectionner un arrêt navette.");
      return;
    }
    if (!inlineEditAff.date_debut) {
      setInlineEditError("Veuillez renseigner la date de début.");
      return;
    }
    if (inlineEditAff.date_fin && inlineEditAff.date_fin < inlineEditAff.date_debut) {
      setInlineEditError(
        "La date de fin ne peut pas être antérieure à la date de début.",
      );
      return;
    }

    const dateFin =
      inlineEditAff.date_fin.trim() === "" ? null : inlineEditAff.date_fin.trim();

    setInlineEditSubmitting(true);
    try {
      await updateAffectationAgentArret(inlineEditAff.affectation_id, {
        arret_navette_id: arretId,
        date_debut: inlineEditAff.date_debut,
        date_fin: dateFin,
      });
      setInlineEditAff(null);
      await fetchAffectations();
    } catch (err) {
      setInlineEditError(
        getErrorMessage(err, "Impossible de modifier cette période."),
      );
    } finally {
      setInlineEditSubmitting(false);
    }
  };

  const openCreateAffModal = () => {
    const defaultServiceId =
      affServiceFilter || (services[0] ? String(services[0].id) : "");
    setAffForm({
      service_id: defaultServiceId,
      user_id: "",
      arret_navette_id: affArretFilter || "",
      date_debut: todayIso(),
      date_fin: "",
      close_previous: true,
    });
    setAffFormError(null);
    setAffModalOpen(true);
  };

  const closeAffModal = () => {
    if (affSubmitting) {
      return;
    }
    setAffModalOpen(false);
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
    const shouldClosePrevious = Boolean(modalOpenPrev && affForm.close_previous);

    setAffSubmitting(true);
    try {
      await createAffectationAgentArret({
        user_id: userId,
        arret_navette_id: arretId,
        date_debut: affForm.date_debut,
        date_fin: dateFin,
        ...(shouldClosePrevious ? { close_previous: true } : {}),
      });
      setAffModalOpen(false);
      setExpandedAffUserIds((prev) => {
        const next = new Set(prev);
        next.add(userId);
        return next;
      });
      setInlineAddForms((prev) => {
        const next = { ...prev };
        delete next[userId];
        return next;
      });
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
    const deletedId = deletingAff.id;
    setDeleteAffLoading(true);
    setDeleteAffError(null);
    try {
      await deleteAffectationAgentArret(deletedId);
      setDeletingAff(null);
      if (inlineEditAff?.affectation_id === deletedId) {
        setInlineEditAff(null);
        setInlineEditError(null);
      }
      await fetchAffectations();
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
                <option value="vers_centrale">Vers service</option>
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
                    <th scope="col" className="px-3 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Nom
                    </th>
                    <th scope="col" className="px-3 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Direction
                    </th>
                    <th scope="col" className="px-3 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Horaires
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 min-w-[360px] w-full">
                      Arrêts &amp; durée
                    </th>
                    <th scope="col" className="px-3 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Service
                    </th>
                    <th scope="col" className="px-3 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Actif
                    </th>
                    <th scope="col" className="px-3 py-3 text-right font-semibold text-slate-700 whitespace-nowrap">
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
                      const parentNames =
                        item.parents && item.parents.length > 0
                          ? item.parents.map((p) => p.nom)
                          : item.parent_trajet_nom
                            ? [item.parent_trajet_nom]
                            : item.parent_trajet_id !== null &&
                                item.parent_trajet_id !== undefined
                              ? [`Trajet #${item.parent_trajet_id}`]
                              : [];
                      const isChild =
                        (item.parent_trajet_ids?.length ?? 0) > 0 ||
                        (item.parent_trajet_id !== null &&
                          item.parent_trajet_id !== undefined);
                      const endpointLabel = isChild ? "Relais" : "Service";
                      const details =
                        item.arrets_details && item.arrets_details.length > 0
                          ? item.arrets_details
                          : item.arrets_ordonnes.map((id, idx) => ({
                              id,
                              nom: arretById.get(id)?.nom ?? `Arrêt #${id}`,
                              actif: true,
                              ordre: idx + 1,
                              temps_precedent_minutes: 0,
                            }));
                      const tailMin = item.temps_vers_service_minutes ?? 0;

                      const routeSegmentsFallback = (() => {
                        if (details.length === 0) {
                          return [] as string[];
                        }
                        if (item.direction === "vers_centrale") {
                          const parts = details.map((d, idx) => {
                            if (idx === 0) {
                              return isChild ? `${d.nom} (Relais)` : d.nom;
                            }
                            return `${d.nom} (+${d.temps_precedent_minutes ?? 0}m)`;
                          });
                          if (!isChild && tailMin > 0) {
                            parts.push(`Service (+${tailMin}m)`);
                          }
                          return parts;
                        }
                        const showStartEndpoint = tailMin > 0;
                        const parts = showStartEndpoint ? [endpointLabel] : [];
                        details.forEach((d, idx) => {
                          if (idx === 0 && !showStartEndpoint) {
                            parts.push(isChild ? `${d.nom} (Relais)` : d.nom);
                          } else {
                            const delta =
                              idx === 0 ? tailMin : (d.temps_precedent_minutes ?? 0);
                            parts.push(`${d.nom} (+${delta}m)`);
                          }
                        });
                        return parts;
                      })();

                      const effectiveSchedules = item.horaires_effectifs ?? [];
                      const routeLinesSegments = (() => {
                        if (details.length === 0) {
                          return [] as string[][];
                        }
                        if (effectiveSchedules.length > 0) {
                          return effectiveSchedules.map((h) => {
                            const passageByArret = new Map<number, string>();
                            for (const p of h.passages_arrets ?? []) {
                              passageByArret.set(p.arret_navette_id, formatHHMM(p.heure_passage));
                            }
                            if (item.direction === "vers_centrale") {
                              const parts = details.map((d, idx) => {
                                const hhmm = passageByArret.get(d.id);
                                if (idx === 0) {
                                  if (isChild) {
                                    return hhmm
                                      ? `${d.nom} (Relais · ${hhmm})`
                                      : `${d.nom} (Relais)`;
                                  }
                                  return hhmm ? `${d.nom} (${hhmm})` : d.nom;
                                }
                                const delta = d.temps_precedent_minutes ?? 0;
                                return hhmm
                                  ? `${d.nom} (+${delta}m · ${hhmm})`
                                  : `${d.nom} (+${delta}m)`;
                              });
                              if (!isChild && tailMin > 0) {
                                const endTime = formatHHMM(h.heure_sur_site);
                                parts.push(
                                  endTime
                                    ? `Service (+${tailMin}m · ${endTime})`
                                    : `Service (+${tailMin}m)`,
                                );
                              }
                              return parts;
                            }
                            const showStartEndpoint = tailMin > 0;
                            const startTime = formatHHMM(
                              h.heure_correspondance ?? h.heure_depart_effective,
                            );
                            const parts: string[] = showStartEndpoint
                              ? [startTime ? `${endpointLabel} (${startTime})` : endpointLabel]
                              : [];
                            details.forEach((d, idx) => {
                              const hhmm = passageByArret.get(d.id);
                              if (idx === 0 && !showStartEndpoint) {
                                if (isChild) {
                                  parts.push(
                                    hhmm
                                      ? `${d.nom} (Relais · ${hhmm})`
                                      : `${d.nom} (Relais)`,
                                  );
                                } else {
                                  parts.push(hhmm ? `${d.nom} (${hhmm})` : d.nom);
                                }
                              } else {
                                const delta =
                                  idx === 0 ? tailMin : (d.temps_precedent_minutes ?? 0);
                                parts.push(
                                  hhmm
                                    ? `${d.nom} (+${delta}m · ${hhmm})`
                                    : `${d.nom} (+${delta}m)`,
                                );
                              }
                            });
                            return parts;
                          });
                        }
                        return routeSegmentsFallback.length > 0 ? [routeSegmentsFallback] : [];
                      })();

                      const fullServiceName =
                        item.service_nom ??
                        serviceNameById.get(item.service_id) ??
                        `Service #${item.service_id}`;
                      const serviceCodeLabel =
                        serviceCodeById.get(item.service_id) ?? fullServiceName;

                      return (
                        <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-3 py-3 whitespace-nowrap">
                            <div className="font-medium text-slate-900">{item.nom}</div>
                            {item.enfants && item.enfants.length > 0 && (
                              <div className="mt-1">
                                <span className="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                                  Parent · {item.enfants.length} fille
                                  {item.enfants.length > 1 ? "s" : ""}
                                </span>
                              </div>
                            )}
                            {isChild && (
                              <div className="mt-1">
                                <span className="inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-700">
                                  ↳ Fille de {parentNames.join(" + ")}
                                </span>
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-3 whitespace-nowrap">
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
                          <td className="px-3 py-3 whitespace-nowrap">
                            {effectiveSchedules.length > 0 ? (
                              <div className="space-y-1">
                                {effectiveSchedules.map((h, idx) => (
                                  <div
                                    key={`${h.heure_sur_site}-${idx}`}
                                    className="flex items-center gap-1.5 font-mono text-xs font-medium text-slate-800"
                                  >
                                    <span>{formatHHMM(h.heure_depart_effective)}</span>
                                    {h.inherited_from_parent && (
                                      <span className="rounded bg-sky-100 px-1.5 py-0.5 font-sans text-[10px] font-medium text-sky-800">
                                        Hérité
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <span className="font-mono text-xs text-slate-700">
                                {formatTimeShort(item.heure_depart)}
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-600 min-w-[360px] w-full">
                            {routeLinesSegments.length > 0 ? (
                              <div className="space-y-1.5">
                                {routeLinesSegments.map((segments, idx) => (
                                  <div
                                    key={idx}
                                    className="flex flex-wrap items-center gap-x-1 gap-y-0.5 text-xs leading-relaxed"
                                  >
                                    {segments.map((seg, sIdx) => (
                                      <span key={sIdx} className="inline-flex items-center gap-1 whitespace-nowrap">
                                        {sIdx > 0 && (
                                          <span className="text-slate-400" aria-hidden="true">
                                            →
                                          </span>
                                        )}
                                        <span>{seg}</span>
                                      </span>
                                    ))}
                                  </div>
                                ))}
                                {item.duree_totale_minutes > 0 && (
                                  <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                                    Total {item.duree_totale_minutes} min
                                  </span>
                                )}
                              </div>
                            ) : (
                              <span className="text-slate-400">Aucun arrêt</span>
                            )}
                          </td>
                          <td
                            className="px-3 py-3 text-slate-700 whitespace-nowrap font-medium text-xs"
                            title={fullServiceName}
                          >
                            {serviceCodeLabel}
                          </td>
                          <td className="px-3 py-3 whitespace-nowrap">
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
                          <td className="px-3 py-3 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1">
                              <EditIconButton onClick={() => openEditTrajetModal(item)} />
                              <DeleteIconButton
                                onClick={() => {
                                  setDeletingTrajet(item);
                                  setDeleteTrajetError(null);
                                  setDeleteTrajetBlocked(null);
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
                <option value="past">Historique</option>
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
                    <th scope="col" className="w-10 px-2 py-3">
                      <span className="sr-only">Déplier</span>
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Agent
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Service
                    </th>
                    <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap">
                      Arrêt en cours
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
                  ) : paginatedAffGroups.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                        Aucune affectation agent → arrêt trouvée.
                      </td>
                    </tr>
                  ) : (
                    paginatedAffGroups.map((group) => {
                      const isExpanded = expandedAffUserIds.has(group.user_id);
                      const primaryActive = group.activeItems[0] ?? null;
                      const nextUpcoming = group.upcomingItems[0] ?? null;
                      const latestPast = group.pastItems[0] ?? null;
                      const groupStatus: AffectationAgentArretStatus =
                        group.activeItems.length > 0
                          ? "active"
                          : group.upcomingItems.length > 0
                            ? "upcoming"
                            : "past";
                      const badge = STATUS_BADGE_CONFIG[groupStatus];
                      const fullServiceName =
                        group.service_nom ??
                        (group.service_id !== null
                          ? serviceNameById.get(group.service_id) ??
                            `Service #${group.service_id}`
                          : "—");
                      const serviceCodeLabel =
                        group.service_id !== null
                          ? (serviceCodeById.get(group.service_id) ?? fullServiceName)
                          : "—";

                      const currentAndUpcoming = [
                        ...group.activeItems,
                        ...group.upcomingItems,
                      ];
                      const inlineForm = getInlineAddForm(group);
                      const inlineOpenPrev = getOpenPreviousConflict(
                        group.allItems,
                        inlineForm.date_debut,
                      );
                      const inlineAddError = inlineAddErrors[group.user_id] ?? null;
                      const isInlineAddSubmitting =
                        inlineAddSubmittingUserId === group.user_id;
                      const groupArrets =
                        group.service_id !== null
                          ? allArrets.filter((a) => a.service_id === group.service_id)
                          : allArrets;
                      const inlineArretsOptions =
                        groupArrets.length > 0 ? groupArrets : allArrets;

                      const renderPeriodRow = (item: AffectationAgentArret) => {
                        const itemBadge = STATUS_BADGE_CONFIG[item.status];
                        const isEditingThis =
                          inlineEditAff?.affectation_id === item.id;
                        const editArrets =
                          item.service_id !== null
                            ? allArrets.filter((a) => a.service_id === item.service_id)
                            : allArrets;
                        const editArretOptions =
                          editArrets.length > 0 ? editArrets : allArrets;
                        const arretLabel =
                          item.arret_navette_nom ||
                          arretById.get(item.arret_navette_id)?.nom ||
                          `Arrêt #${item.arret_navette_id}`;

                        return (
                          <li key={item.id} className="px-3 py-2 text-xs space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0">
                                <span
                                  className={
                                    item.status === "past"
                                      ? "font-medium text-slate-600"
                                      : "font-medium text-slate-900"
                                  }
                                >
                                  {arretLabel}
                                </span>
                                <span className="text-slate-300" aria-hidden="true">
                                  ·
                                </span>
                                <span className="text-[11px] text-slate-600 whitespace-nowrap">
                                  {formatPeriodeLabel(item.date_debut, item.date_fin)}
                                </span>
                                <span
                                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium ${itemBadge.className}`}
                                >
                                  {itemBadge.label}
                                </span>
                              </div>
                              <div className="inline-flex items-center gap-1 shrink-0">
                                <EditIconButton
                                  label={`Modifier la période ${arretLabel} (${formatDateFr(item.date_debut)})`}
                                  onClick={() => handleStartInlineEditAff(item)}
                                  disabled={inlineEditSubmitting}
                                />
                                <DeleteIconButton
                                  label={`Supprimer la période ${arretLabel} (${formatDateFr(item.date_debut)})`}
                                  onClick={() => {
                                    setDeletingAff(item);
                                    setDeleteAffError(null);
                                  }}
                                  disabled={inlineEditSubmitting}
                                />
                              </div>
                            </div>

                            {isEditingThis && inlineEditAff && (
                              <form
                                onSubmit={(event) =>
                                  void handleSaveInlineEditAff(event)
                                }
                                className="space-y-2 rounded border border-slate-200 bg-slate-50 p-2.5"
                              >
                                {inlineEditError && (
                                  <div
                                    role="alert"
                                    className="flex items-start gap-2 rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-800"
                                  >
                                    <AlertCircle
                                      className="h-3.5 w-3.5 mt-0.5 shrink-0 text-red-600"
                                      aria-hidden="true"
                                    />
                                    <span>{inlineEditError}</span>
                                  </div>
                                )}
                                <div className="flex flex-wrap items-end gap-2">
                                  <div className="min-w-[180px] flex-1">
                                    <label
                                      htmlFor={`edit-aff-arret-${item.id}`}
                                      className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                    >
                                      Arrêt navette
                                    </label>
                                    <select
                                      id={`edit-aff-arret-${item.id}`}
                                      required
                                      value={inlineEditAff.arret_navette_id}
                                      onChange={(event) =>
                                        setInlineEditAff((prev) =>
                                          prev
                                            ? {
                                                ...prev,
                                                arret_navette_id: event.target.value,
                                              }
                                            : null,
                                        )
                                      }
                                      disabled={inlineEditSubmitting}
                                      className="h-8 w-full rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                    >
                                      <option value="">Sélectionner...</option>
                                      {editArretOptions.map((arret) => (
                                        <option key={arret.id} value={arret.id}>
                                          {arret.nom}
                                        </option>
                                      ))}
                                    </select>
                                  </div>
                                  <div>
                                    <label
                                      htmlFor={`edit-aff-debut-${item.id}`}
                                      className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                    >
                                      Date début
                                    </label>
                                    <input
                                      id={`edit-aff-debut-${item.id}`}
                                      type="date"
                                      required
                                      value={inlineEditAff.date_debut}
                                      onChange={(event) =>
                                        setInlineEditAff((prev) =>
                                          prev
                                            ? { ...prev, date_debut: event.target.value }
                                            : null,
                                        )
                                      }
                                      disabled={inlineEditSubmitting}
                                      className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                    />
                                  </div>
                                  <div>
                                    <label
                                      htmlFor={`edit-aff-fin-${item.id}`}
                                      className="block text-[10px] font-medium text-slate-600 mb-0.5"
                                    >
                                      Date fin (opt.)
                                    </label>
                                    <input
                                      id={`edit-aff-fin-${item.id}`}
                                      type="date"
                                      value={inlineEditAff.date_fin}
                                      onChange={(event) =>
                                        setInlineEditAff((prev) =>
                                          prev
                                            ? { ...prev, date_fin: event.target.value }
                                            : null,
                                        )
                                      }
                                      disabled={inlineEditSubmitting}
                                      className="h-8 rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                    />
                                  </div>
                                  <button
                                    type="submit"
                                    disabled={inlineEditSubmitting}
                                    className="h-8 rounded bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    Enregistrer
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setInlineEditAff(null);
                                      setInlineEditError(null);
                                    }}
                                    disabled={inlineEditSubmitting}
                                    className="h-8 rounded border border-slate-300 bg-white px-3 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    Annuler
                                  </button>
                                </div>
                              </form>
                            )}
                          </li>
                        );
                      };

                      return (
                        <Fragment key={group.user_id}>
                          <tr className="hover:bg-slate-50/80 transition-colors">
                            <td className="px-2 py-3 text-center">
                              <button
                                type="button"
                                onClick={() => toggleAffGroupExpanded(group.user_id)}
                                aria-expanded={isExpanded}
                                aria-label={`Afficher les périodes de ${group.agentLabel}`}
                                className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
                              >
                                {isExpanded ? (
                                  <ChevronDown className="h-4 w-4" aria-hidden="true" />
                                ) : (
                                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                                )}
                              </button>
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap">
                              <div className="font-medium text-slate-900">
                                {group.agentLabel}
                              </div>
                              {group.user_matricule && (
                                <div className="text-xs text-slate-500 font-mono">
                                  {group.user_matricule}
                                </div>
                              )}
                            </td>
                            <td
                              className="px-4 py-3 text-slate-700 whitespace-nowrap font-medium text-xs"
                              title={fullServiceName}
                            >
                              {serviceCodeLabel}
                            </td>
                            <td className="px-4 py-3">
                              {primaryActive ? (
                                <div className="space-y-0.5">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="font-medium text-slate-900">
                                      {primaryActive.arret_navette_nom ||
                                        arretById.get(primaryActive.arret_navette_id)
                                          ?.nom ||
                                        `Arrêt #${primaryActive.arret_navette_id}`}
                                    </span>
                                    {group.upcomingItems.length > 0 && (
                                      <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-medium text-blue-700">
                                        +{group.upcomingItems.length} à venir
                                      </span>
                                    )}
                                  </div>
                                  <div className="text-xs text-slate-500">
                                    {formatPeriodeLabel(
                                      primaryActive.date_debut,
                                      primaryActive.date_fin,
                                    )}
                                  </div>
                                </div>
                              ) : nextUpcoming ? (
                                <div className="space-y-0.5">
                                  <div className="text-slate-600 text-xs">
                                    Aucun arrêt en cours
                                  </div>
                                  <div className="text-xs text-blue-700">
                                    Prochain :{" "}
                                    <span className="font-medium">
                                      {nextUpcoming.arret_navette_nom ||
                                        arretById.get(nextUpcoming.arret_navette_id)
                                          ?.nom ||
                                        `Arrêt #${nextUpcoming.arret_navette_id}`}
                                    </span>{" "}
                                    (dès le {formatDateFr(nextUpcoming.date_debut)})
                                  </div>
                                </div>
                              ) : (
                                <div className="space-y-0.5">
                                  <div className="text-slate-500 text-xs">
                                    Aucun arrêt en cours
                                  </div>
                                  {latestPast && (
                                    <div className="text-xs text-slate-400">
                                      Dernier : {latestPast.arret_navette_nom} (jusqu&apos;au{" "}
                                      {formatDateFr(latestPast.date_fin)})
                                    </div>
                                  )}
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap">
                              <span
                                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.className}`}
                              >
                                {badge.label}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-right whitespace-nowrap">
                              <button
                                type="button"
                                onClick={() => handleOpenInlineAddForGroup(group)}
                                aria-label={`Ajouter une période pour ${group.agentLabel}`}
                                className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-600"
                              >
                                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Période</span>
                              </button>
                            </td>
                          </tr>

                          {isExpanded && (
                            <tr className="bg-slate-50/70">
                              <td colSpan={6} className="px-6 py-4 space-y-4">
                                {/* Bloc 1 : Périodes en cours et à venir */}
                                <div className="space-y-2">
                                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                                    Périodes en cours et à venir
                                  </h4>
                                  {currentAndUpcoming.length === 0 ? (
                                    <p className="text-xs text-slate-500">
                                      Aucune période en cours ou à venir.
                                    </p>
                                  ) : (
                                    <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
                                      {currentAndUpcoming.map(renderPeriodRow)}
                                    </ul>
                                  )}
                                </div>

                                {/* Bloc 2 : Formulaire inline + Ajouter une période d'arrêt */}
                                <form
                                  onSubmit={(event) =>
                                    void handleInlineAddSubmit(event, group)
                                  }
                                  className="space-y-2.5 rounded-md border border-slate-200 bg-white p-3"
                                >
                                  <p className="text-xs font-semibold text-slate-700">
                                    + Ajouter une période d&apos;arrêt
                                  </p>
                                  {inlineAddError && (
                                    <div
                                      role="alert"
                                      className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-2.5 py-2 text-xs text-red-800"
                                    >
                                      <AlertCircle
                                        className="h-3.5 w-3.5 mt-0.5 shrink-0 text-red-600"
                                        aria-hidden="true"
                                      />
                                      <span>{inlineAddError}</span>
                                    </div>
                                  )}
                                  <div className="flex flex-col sm:flex-row sm:items-end gap-2">
                                    <div className="flex-1 min-w-[180px]">
                                      <label
                                        htmlFor={`inline-add-arret-${group.user_id}`}
                                        className="block text-[11px] font-medium text-slate-600 mb-1"
                                      >
                                        Arrêt navette
                                      </label>
                                      <select
                                        id={`inline-add-arret-${group.user_id}`}
                                        value={inlineForm.arret_navette_id}
                                        onChange={(event) =>
                                          updateInlineAddForm(group, {
                                            arret_navette_id: event.target.value,
                                          })
                                        }
                                        disabled={isInlineAddSubmitting}
                                        className="h-8 w-full rounded border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                      >
                                        <option value="">Choisir un arrêt...</option>
                                        {inlineArretsOptions.map((arret) => (
                                          <option key={arret.id} value={arret.id}>
                                            {arret.nom}
                                          </option>
                                        ))}
                                      </select>
                                    </div>

                                    <div>
                                      <label
                                        htmlFor={`inline-add-debut-${group.user_id}`}
                                        className="block text-[11px] font-medium text-slate-600 mb-1"
                                      >
                                        Date début
                                      </label>
                                      <input
                                        id={`inline-add-debut-${group.user_id}`}
                                        type="date"
                                        required
                                        value={inlineForm.date_debut}
                                        onChange={(event) =>
                                          updateInlineAddForm(group, {
                                            date_debut: event.target.value,
                                          })
                                        }
                                        disabled={isInlineAddSubmitting}
                                        className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                      />
                                    </div>

                                    <div>
                                      <label
                                        htmlFor={`inline-add-fin-${group.user_id}`}
                                        className="block text-[11px] font-medium text-slate-600 mb-1"
                                      >
                                        Date fin (opt.)
                                      </label>
                                      <input
                                        id={`inline-add-fin-${group.user_id}`}
                                        type="date"
                                        value={inlineForm.date_fin}
                                        onChange={(event) =>
                                          updateInlineAddForm(group, {
                                            date_fin: event.target.value,
                                          })
                                        }
                                        disabled={isInlineAddSubmitting}
                                        className="h-8 rounded border border-slate-300 px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                                      />
                                    </div>

                                    <button
                                      type="submit"
                                      disabled={
                                        isInlineAddSubmitting ||
                                        !inlineForm.arret_navette_id
                                      }
                                      className="h-8 inline-flex items-center justify-center gap-1 rounded bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
                                    >
                                      {isInlineAddSubmitting && (
                                        <Loader2
                                          className="h-3.5 w-3.5 animate-spin"
                                          aria-hidden="true"
                                        />
                                      )}
                                      <span>Ajouter</span>
                                    </button>
                                  </div>

                                  {inlineOpenPrev && (
                                    <label
                                      htmlFor={`inline-close-prev-${group.user_id}`}
                                      className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-2 text-xs text-amber-900 cursor-pointer select-none"
                                    >
                                      <input
                                        id={`inline-close-prev-${group.user_id}`}
                                        type="checkbox"
                                        checked={inlineForm.close_previous}
                                        onChange={(event) =>
                                          updateInlineAddForm(group, {
                                            close_previous: event.target.checked,
                                          })
                                        }
                                        className="mt-0.5 h-3.5 w-3.5 rounded border-amber-300 text-blue-600 focus:ring-blue-600"
                                      />
                                      <span>
                                        Clôturer automatiquement «{" "}
                                        <strong>{inlineOpenPrev.arret_navette_nom}</strong> »
                                        (depuis le {formatDateFr(inlineOpenPrev.date_debut)}) au{" "}
                                        <strong>
                                          {formatDateFr(
                                            addDaysIso(inlineForm.date_debut, -1),
                                          )}
                                        </strong>
                                      </span>
                                    </label>
                                  )}
                                </form>

                                {/* Bloc 3 : Historique */}
                                {group.pastItems.length > 0 && (
                                  <div className="rounded-md border border-slate-200 bg-white/70 p-2.5 space-y-1.5">
                                    <p className="text-[11px] font-semibold text-slate-500">
                                      Historique
                                    </p>
                                    <ul className="divide-y divide-slate-200/70">
                                      {group.pastItems.map(renderPeriodRow)}
                                    </ul>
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
              page={currentAffPage}
              pages={affPages}
              total={affTotal}
              pageSize={PAGE_SIZE}
              onPageChange={setAffPage}
            />
          </div>
        </div>
      )}

      {/* Panel 4 : Listes de transport & Règles de génération */}
      {activeTab === "listes" && (
        <div
          role="tabpanel"
          id="panel-transport-listes"
          aria-labelledby="tab-transport-listes"
        >
          <TransportListsTab services={services} />
        </div>
      )}

      {/* Panel 5 : Emails & Config */}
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
        size="xl"
      >
        <form onSubmit={handleTrajetSubmit} className="space-y-5">
          {trajetFormError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
            >
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
              <span>{trajetFormError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="trajet-service" className="block text-sm font-medium text-slate-700">
                Service <span className="text-red-600">*</span>
              </label>
              <select
                id="trajet-service"
                required
                value={trajetForm.service_id}
                onChange={(event) => handleTrajetServiceChange(event.target.value)}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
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
                className="h-10 w-full rounded-lg border border-slate-300 px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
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
                  handleTrajetDirectionChange(
                    event.target.value === "vers_domicile"
                      ? "vers_domicile"
                      : "vers_centrale",
                  )
                }
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="vers_centrale">Vers service</option>
                <option value="vers_domicile">Vers domicile</option>
              </select>
            </div>

            <fieldset className="space-y-1.5">
              <legend className="block text-sm font-medium text-slate-700">
                Trajet(s) parent(s)
              </legend>
              {editingTrajetHasEnfants ? (
                <p className="rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-xs text-slate-600">
                  Ce trajet possède déjà des trajets fille et ne peut pas devenir fille.
                </p>
              ) : !trajetForm.service_id ? (
                <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
                  Choisissez d&apos;abord un service.
                </p>
              ) : availableParentTrajets.length === 0 ? (
                <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
                  Aucun trajet parent disponible pour ce service et cette direction.
                </p>
              ) : (
                <div className="max-h-28 overflow-y-auto rounded-lg border border-slate-300 bg-white px-2.5 py-2 space-y-1.5">
                  {availableParentTrajets.map((t) => {
                    const checked = trajetForm.parent_trajet_ids.includes(t.id);
                    return (
                      <label
                        key={t.id}
                        htmlFor={`trajet-parent-${t.id}`}
                        className="flex items-center gap-2 text-sm text-slate-800 cursor-pointer select-none"
                      >
                        <input
                          id={`trajet-parent-${t.id}`}
                          type="checkbox"
                          checked={checked}
                          onChange={() => handleToggleParentTrajet(t.id)}
                          className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                        />
                        <span className="truncate">{t.nom}</span>
                      </label>
                    );
                  })}
                </div>
              )}
            </fieldset>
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

          {/* Section 1 : Arrêts ordonnés & temps de route */}
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-800">
                Arrêts ordonnés &amp; temps de route
              </p>
              <span className="inline-flex items-center rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-xs font-medium text-slate-700">
                Durée totale du tronçon : {trajetPreview.dureeTotaleMinutes} min
              </span>
            </div>

            <div className="flex flex-col sm:flex-row gap-2">
              <select
                value={selectedArretToAdd}
                onChange={(event) => setSelectedArretToAdd(event.target.value)}
                aria-label="Sélectionner un arrêt à ajouter"
                disabled={!trajetForm.service_id || availableArretsToAdd.length === 0}
                className="h-10 flex-1 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 disabled:bg-slate-100 disabled:text-slate-500"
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
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Ajouter l&apos;arrêt</span>
              </button>
            </div>

            {/* Temps depuis relais parent (en vers_domicile, affiché uniquement pour un trajet fille) */}
            {trajetForm.direction === "vers_domicile" &&
              trajetForm.parent_trajet_ids.length > 0 && (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2.5">
                <div className="space-y-0.5">
                  <label
                    htmlFor="trajet-temps-vers-service"
                    className="block text-sm font-medium text-amber-900"
                  >
                    Temps de trajet : Relais parent → 1er arrêt (min)
                  </label>
                  <p className="text-xs text-amber-800">
                    Temps mis par la navette pour rejoindre le 1er arrêt depuis le relais du trajet parent.
                  </p>
                </div>
                <input
                  id="trajet-temps-vers-service"
                  type="number"
                  min={0}
                  max={1440}
                  value={trajetForm.temps_vers_service_minutes}
                  onChange={(event) => {
                    const val =
                      event.target.value === ""
                        ? 0
                        : Math.min(1440, Math.max(0, Number(event.target.value) || 0));
                    setTrajetForm((prev) => ({
                      ...prev,
                      temps_vers_service_minutes: val,
                    }));
                  }}
                  className="h-9 w-24 shrink-0 rounded-lg border border-amber-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            )}

            {trajetForm.arrets.length === 0 ? (
              <p className="text-xs text-slate-500 pt-1">
                Aucun arrêt ajouté pour l&apos;instant.
              </p>
            ) : (
              <ol className="space-y-1.5 pt-1">
                {trajetForm.arrets.map((item, index) => {
                  const arret = arretById.get(item.arret_navette_id);
                  const label = arret?.nom ?? `Arrêt #${item.arret_navette_id}`;
                  const arrivalTimes = trajetPreview.horairesEffectifs
                    .map((h) =>
                      h.passages_arrets.find(
                        (p) => p.arret_navette_id === item.arret_navette_id,
                      )?.heure_passage,
                    )
                    .filter((t): t is string => Boolean(t))
                    .map((t) => formatHHMM(t));
                  return (
                    <li
                      key={item.arret_navette_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                    >
                      <span className="flex flex-wrap items-center gap-2 min-w-0">
                        <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
                          {index + 1}
                        </span>
                        <span className="truncate font-medium text-slate-900">{label}</span>
                        {arrivalTimes.length > 0 && (
                          <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                            {arrivalTimes.join(" · ")}
                          </span>
                        )}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        {index === 0 ? (
                          <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                            Départ (0 min)
                          </span>
                        ) : (
                          <label className="inline-flex items-center gap-1.5 text-xs text-slate-600">
                            <span>+min</span>
                            <input
                              type="number"
                              min={0}
                              max={1440}
                              aria-label="Temps depuis arrêt préc. (min)"
                              title="Temps depuis arrêt préc. (min)"
                              value={item.temps_precedent_minutes}
                              onChange={(event) =>
                                handleArretMinutesChange(index, event.target.value)
                              }
                              className="h-8 w-20 rounded-md border border-slate-300 bg-white px-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                            />
                          </label>
                        )}
                        <span className="inline-flex items-center gap-1">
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
                            disabled={index === trajetForm.arrets.length - 1}
                            aria-label={`Descendre ${label}`}
                            title="Descendre"
                            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-30"
                          >
                            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemoveArretFromTrajet(item.arret_navette_id)}
                            aria-label={`Retirer ${label}`}
                            title="Retirer"
                            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-400 hover:bg-red-50 hover:text-red-600 focus:outline-none focus:ring-2 focus:ring-red-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </div>

          {/* Section 2 : Horaires du trajet */}
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-800">Horaires du trajet</p>
              <p className="text-xs text-slate-600">
                {trajetForm.direction === "vers_centrale"
                  ? "L'heure d'arrivée sur site correspond à la prise de poste et permet la planification automatique des navettes."
                  : "L'heure de départ du site correspond à la fin de poste et permet la planification automatique des navettes."}
              </p>
            </div>

            {selectedParentTrajets.length > 0 && (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2.5 text-xs text-sky-900">
                <span>
                  {selectedParentTrajets.length === 1 ? (
                    <>
                      Si la liste ci-dessous reste vide, les horaires du trajet parent «{" "}
                      <strong>{selectedParentTrajets[0].nom}</strong> » sont hérités automatiquement.
                    </>
                  ) : (
                    <>
                      Si la liste ci-dessous reste vide, les horaires des trajets parents «{" "}
                      <strong>{selectedParentTrajets.map((p) => p.nom).join(" + ")}</strong> » sont
                      hérités automatiquement (correspondance sur l&apos;arrivée la plus tardive).
                    </>
                  )}
                </span>
                <button
                  type="button"
                  onClick={handleCopyParentHoraires}
                  className="shrink-0 rounded-md border border-sky-300 bg-white px-2.5 py-1.5 text-xs font-medium text-sky-800 hover:bg-sky-100 focus:outline-none focus:ring-2 focus:ring-sky-600"
                >
                  Copier les horaires des parents
                </button>
              </div>
            )}

            <div className="flex flex-col sm:flex-row sm:items-end gap-2">
              <div className="space-y-1">
                <label
                  htmlFor="trajet-new-horaire-site"
                  className="block text-xs font-medium text-slate-700"
                >
                  {trajetForm.direction === "vers_centrale"
                    ? "Heure d'arrivée sur site"
                    : "Heure de départ du site"}
                </label>
                <input
                  id="trajet-new-horaire-site"
                  type="time"
                  value={newHoraireSite}
                  onChange={(event) => setNewHoraireSite(event.target.value)}
                  className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1">
                <label
                  htmlFor="trajet-new-horaire-depart"
                  className="block text-xs font-medium text-slate-700"
                >
                  Heure de départ navette (opt.)
                </label>
                <input
                  id="trajet-new-horaire-depart"
                  type="time"
                  value={newHoraireDepart}
                  onChange={(event) => setNewHoraireDepart(event.target.value)}
                  className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <button
                type="button"
                onClick={handleAddHoraire}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 whitespace-nowrap"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Ajouter l&apos;horaire</span>
              </button>
            </div>

            {/* Liste unifiée des horaires (édition inline + chronologie avec temps et heures) */}
            {trajetPreview.horairesEffectifs.length > 0 && (
              <div className="space-y-2 pt-2 border-t border-slate-200">
                {trajetPreview.horairesEffectifs.map((h, idx) => {
                  const isEditingThis =
                    !h.inherited_from_parent && editingHoraireIdx === idx;
                  const isChildForm = trajetForm.parent_trajet_ids.length > 0;
                  const endpointLabel = isChildForm ? "Relais" : "Service";
                  const siteTime = formatHHMM(h.heure_sur_site);
                  const depTime = formatHHMM(h.heure_depart_effective);
                  const firstStopTime =
                    h.passages_arrets.length > 0
                      ? formatHHMM(h.passages_arrets[0].heure_passage)
                      : null;
                  const safeTail =
                    trajetForm.direction === "vers_centrale" || !isChildForm
                      ? 0
                      : Math.max(0, trajetForm.temps_vers_service_minutes || 0);
                  const timelineParts: string[] = [];
                  if (trajetForm.direction === "vers_centrale") {
                    h.passages_arrets.forEach((p, pIdx) => {
                      const arretDelta =
                        pIdx === 0
                          ? 0
                          : (trajetForm.arrets[pIdx]?.temps_precedent_minutes ?? 0);
                      const hhmm = formatHHMM(p.heure_passage);
                      if (pIdx === 0) {
                        timelineParts.push(
                          isChildForm
                            ? `${p.arret_nom} (Relais · ${hhmm})`
                            : `${p.arret_nom} (${hhmm})`,
                        );
                      } else {
                        timelineParts.push(`${p.arret_nom} (+${arretDelta}m · ${hhmm})`);
                      }
                    });
                  } else {
                    const showStartEndpoint = safeTail > 0;
                    if (showStartEndpoint) {
                      timelineParts.push(
                        `${endpointLabel} (${formatHHMM(h.heure_correspondance ?? h.heure_depart_effective)})`,
                      );
                    }
                    h.passages_arrets.forEach((p, pIdx) => {
                      const hhmm = formatHHMM(p.heure_passage);
                      if (pIdx === 0 && !showStartEndpoint) {
                        timelineParts.push(
                          isChildForm
                            ? `${p.arret_nom} (Relais · ${hhmm})`
                            : `${p.arret_nom} (${hhmm})`,
                        );
                      } else {
                        const delta =
                          pIdx === 0
                            ? safeTail
                            : (trajetForm.arrets[pIdx]?.temps_precedent_minutes ?? 0);
                        timelineParts.push(`${p.arret_nom} (+${delta}m · ${hhmm})`);
                      }
                    });
                  }

                  return (
                    <div
                      key={`horaire-${h.heure_sur_site}-${idx}`}
                      className="rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs space-y-1.5"
                    >
                      {isEditingThis ? (
                        <div className="flex flex-wrap items-end gap-2">
                          <div className="space-y-1">
                            <label
                              htmlFor={`edit-horaire-site-${idx}`}
                              className="block text-[11px] font-medium text-slate-700"
                            >
                              {trajetForm.direction === "vers_centrale"
                                ? "Heure d'arrivée sur site"
                                : "Heure de départ du site"}
                            </label>
                            <input
                              id={`edit-horaire-site-${idx}`}
                              type="time"
                              value={editHoraireSite}
                              onChange={(event) => setEditHoraireSite(event.target.value)}
                              className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                            />
                          </div>
                          <div className="space-y-1">
                            <label
                              htmlFor={`edit-horaire-depart-${idx}`}
                              className="block text-[11px] font-medium text-slate-700"
                            >
                              Heure de départ navette (opt.)
                            </label>
                            <input
                              id={`edit-horaire-depart-${idx}`}
                              type="time"
                              value={editHoraireDepart}
                              onChange={(event) => setEditHoraireDepart(event.target.value)}
                              className="h-9 rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                            />
                          </div>
                          <button
                            type="button"
                            onClick={handleSaveEditHoraire}
                            className="inline-flex h-9 items-center rounded-md bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600"
                          >
                            Valider
                          </button>
                          <button
                            type="button"
                            onClick={handleCancelEditHoraire}
                            className="inline-flex h-9 items-center rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                          >
                            Annuler
                          </button>
                        </div>
                      ) : (
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            {trajetForm.direction === "vers_centrale" ? (
                              <>
                                <span className="font-mono font-semibold text-slate-900">
                                  Arrivée site {siteTime}
                                </span>
                                <span className="text-slate-400">·</span>
                                <span className="font-mono text-slate-800">
                                  Départ navette {depTime}
                                </span>
                              </>
                            ) : (
                              <>
                                <span className="font-mono font-semibold text-slate-900">
                                  Départ site {siteTime}
                                </span>
                                {depTime !== siteTime && (
                                  <>
                                    <span className="text-slate-400">·</span>
                                    <span className="font-mono text-slate-800">
                                      Départ navette {depTime}
                                    </span>
                                  </>
                                )}
                                {firstStopTime && firstStopTime !== siteTime && (
                                  <>
                                    <span className="text-slate-400">·</span>
                                    <span className="font-mono text-slate-800">
                                      Arrivée 1er arrêt {firstStopTime}
                                    </span>
                                  </>
                                )}
                              </>
                            )}
                            {h.inherited_from_parent && (
                              <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-medium text-sky-800">
                                Hérité
                              </span>
                            )}
                            {h.heure_correspondance && (
                              <span className="font-mono text-[11px] text-sky-700">
                                Relais {formatHHMM(h.heure_correspondance)}
                              </span>
                            )}
                          </div>
                          {!h.inherited_from_parent && (
                            <div className="inline-flex items-center gap-1 shrink-0">
                              <EditIconButton
                                label={`Modifier l'horaire ${siteTime}`}
                                onClick={() => handleStartEditHoraire(idx)}
                              />
                              <DeleteIconButton
                                label={`Supprimer l'horaire ${siteTime}`}
                                onClick={() => handleRemoveHoraire(idx)}
                              />
                            </div>
                          )}
                        </div>
                      )}
                      <div className="text-slate-600">{timelineParts.join(" → ")}</div>
                    </div>
                  );
                })}
              </div>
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
        title="Nouvelle affectation agent → arrêt"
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

          {modalOpenPrev && (
            <label
              htmlFor="aff-close-prev"
              className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900 cursor-pointer select-none"
            >
              <input
                id="aff-close-prev"
                type="checkbox"
                checked={affForm.close_previous}
                onChange={(event) =>
                  setAffForm((prev) => ({
                    ...prev,
                    close_previous: event.target.checked,
                  }))
                }
                className="mt-0.5 h-4 w-4 rounded border-amber-300 text-blue-600 focus:ring-blue-600"
              />
              <span>
                Clôturer automatiquement «{" "}
                <strong>{modalOpenPrev.arret_navette_nom}</strong> » (depuis le{" "}
                {formatDateFr(modalOpenPrev.date_debut)}) au{" "}
                <strong>
                  {formatDateFr(addDaysIso(affForm.date_debut, -1))}
                </strong>
              </span>
            </label>
          )}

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
              <span>Créer</span>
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
        blockedContext={deleteTrajetBlocked}
        onConfirm={handleConfirmDeleteTrajet}
        onCancel={() => {
          if (!deleteTrajetLoading) {
            setDeletingTrajet(null);
            setDeleteTrajetError(null);
            setDeleteTrajetBlocked(null);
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
