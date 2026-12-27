import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, AlertTriangle, Loader2, Plus, Search } from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import { formatDurationHours } from "../../components/planning/slotGeometry";
import {
  createPlanJournalier,
  deletePlanJournalier,
  extractDeletionBlockContext,
  fetchAllPages,
  listPlansJournalier,
  listServices,
  listTypesHoraire,
  updatePlanJournalier,
  type DeletionBlockContext,
  type PlanJournalier,
  type PlanJournalierPayload,
  type Service,
  type ShiftType,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;
const DEFAULT_HEURE_DEBUT = "07:00";
const DEFAULT_HEURE_FIN = "19:00";

interface PlanJournalierFormState {
  nom: string;
  service_id: string;
  type_horaire_id: string;
  heure_debut: string;
  heure_fin: string;
  pause_debut: string;
  pause_fin: string;
  description: string;
}

const INITIAL_FORM_STATE: PlanJournalierFormState = {
  nom: "",
  service_id: "",
  type_horaire_id: "",
  heure_debut: DEFAULT_HEURE_DEBUT,
  heure_fin: DEFAULT_HEURE_FIN,
  pause_debut: "",
  pause_fin: "",
  description: "",
};

function formatTime(value: string): string {
  return value.slice(0, 5);
}

function parseMinutes(value: string): number | null {
  const hhmm = formatTime(value.trim());
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm);
  if (!match) return null;
  const h = Number(match[1]);
  const m = Number(match[2]);
  if (!Number.isInteger(h) || !Number.isInteger(m) || h < 0 || h > 23 || m < 0 || m > 59) {
    return null;
  }
  return h * 60 + m;
}

interface DurationComputation {
  workMinutes: number;
  pauseMinutes: number;
  error: string | null;
}

function computePlanDurations(
  heureDebut: string,
  heureFin: string,
  pauseDebut: string | null | undefined,
  pauseFin: string | null | undefined,
): DurationComputation {
  const startMin = parseMinutes(heureDebut);
  const endMin = parseMinutes(heureFin);
  if (startMin === null || endMin === null) {
    return { workMinutes: 0, pauseMinutes: 0, error: "Veuillez renseigner les heures de début et de fin." };
  }
  if (startMin === endMin) {
    return { workMinutes: 0, pauseMinutes: 0, error: "L'heure de fin ne peut pas être identique à l'heure de début." };
  }

  const totalShiftMinutes = (endMin - startMin + 1440) % 1440;

  const pStartStr = (pauseDebut ?? "").trim();
  const pEndStr = (pauseFin ?? "").trim();

  if (!pStartStr && !pEndStr) {
    return { workMinutes: totalShiftMinutes, pauseMinutes: 0, error: null };
  }
  if (!pStartStr || !pEndStr) {
    return {
      workMinutes: totalShiftMinutes,
      pauseMinutes: 0,
      error: "Veuillez renseigner à la fois le début et la fin de la pause, ou laisser les deux vides.",
    };
  }

  const pStartMin = parseMinutes(pStartStr);
  const pEndMin = parseMinutes(pEndStr);
  if (pStartMin === null || pEndMin === null) {
    return {
      workMinutes: totalShiftMinutes,
      pauseMinutes: 0,
      error: "Les horaires de pause ne sont pas valides.",
    };
  }

  const offsetPauseStart = (pStartMin - startMin + 1440) % 1440;
  const offsetPauseEnd = (pEndMin - startMin + 1440) % 1440;

  if (
    offsetPauseStart >= totalShiftMinutes ||
    offsetPauseEnd > totalShiftMinutes ||
    offsetPauseEnd <= offsetPauseStart
  ) {
    return {
      workMinutes: totalShiftMinutes,
      pauseMinutes: 0,
      error: "La pause doit être entièrement comprise dans la plage horaire du roulement.",
    };
  }

  const pauseMinutes = offsetPauseEnd - offsetPauseStart;
  const workMinutes = totalShiftMinutes - pauseMinutes;
  if (workMinutes <= 0) {
    return {
      workMinutes: 0,
      pauseMinutes,
      error: "La durée totale de travail doit être strictement positive.",
    };
  }

  return { workMinutes, pauseMinutes, error: null };
}

function isNightShift(heureDebut: string, heureFin: string): boolean {
  const start = formatTime(heureDebut);
  const end = formatTime(heureFin);
  return start !== "" && end !== "" && end < start;
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function PlansJournalierPage() {
  const [plans, setPlans] = useState<PlanJournalier[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [shiftTypes, setShiftTypes] = useState<ShiftType[]>([]);
  const [refsLoaded, setRefsLoaded] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState<string>("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingPlan, setEditingPlan] = useState<PlanJournalier | null>(null);
  const [form, setForm] = useState<PlanJournalierFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingPlan, setDeletingPlan] = useState<PlanJournalier | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadOptions = useCallback(async () => {
    try {
      const [servicesRes, typesRes] = await Promise.allSettled([
        fetchAllPages(
          (pageNum, pageSize) => listServices({ page: pageNum, page_size: pageSize }),
          200,
        ),
        fetchAllPages(
          (pageNum, pageSize) => listTypesHoraire({ page: pageNum, page_size: pageSize }),
          200,
        ),
      ]);
      if (servicesRes.status === "fulfilled") {
        setServices(servicesRes.value);
      }
      if (typesRes.status === "fulfilled") {
        setShiftTypes(typesRes.value);
      }
    } finally {
      setRefsLoaded(true);
    }
  }, []);

  useEffect(() => {
    void loadOptions();
  }, [loadOptions]);

  const fetchPlans = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listPlansJournalier({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: serviceFilter ? Number(serviceFilter) : undefined,
      });
      setPlans(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des roulements journaliers."));
    } finally {
      setLoading(false);
    }
  }, [page, search, serviceFilter]);

  useEffect(() => {
    void fetchPlans();
  }, [fetchPlans]);

  const missingServices = refsLoaded && services.length === 0;
  const missingShiftTypes =
    refsLoaded && !shiftTypes.some((st) => st.utilisable_dans_roulement);
  const missingPrerequisite = missingServices || missingShiftTypes;

  const availableShiftTypes = useMemo(() => {
    const sortByCode = <T extends { code: string }>(list: T[]) =>
      [...list].sort((a, b) =>
        a.code.localeCompare(b.code, "fr", { sensitivity: "base" }),
      );
    const eligible = shiftTypes.filter((st) => st.utilisable_dans_roulement);
    if (
      editingPlan &&
      !eligible.some((st) => st.id === editingPlan.type_horaire_id)
    ) {
      const current = shiftTypes.find((st) => st.id === editingPlan.type_horaire_id);
      if (current) {
        return sortByCode([current, ...eligible]);
      }
    }
    return sortByCode(eligible);
  }, [editingPlan, shiftTypes]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setPage(1);
  };

  const openCreateModal = () => {
    if (missingPrerequisite) {
      return;
    }
    void loadOptions();
    setEditingPlan(null);
    setForm({
      ...INITIAL_FORM_STATE,
      service_id: serviceFilter || "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (plan: PlanJournalier) => {
    void loadOptions();
    setEditingPlan(plan);
    setForm({
      nom: plan.nom,
      service_id: String(plan.service_id),
      type_horaire_id: String(plan.type_horaire_id),
      heure_debut: formatTime(plan.heure_debut),
      heure_fin: formatTime(plan.heure_fin),
      pause_debut: plan.pause_debut ? formatTime(plan.pause_debut) : "",
      pause_fin: plan.pause_fin ? formatTime(plan.pause_fin) : "",
      description: plan.description ?? "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingPlan(null);
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedNom = form.nom.trim();
    const serviceId = Number(form.service_id);
    const typeHoraireId = Number(form.type_horaire_id);
    const heureDebut = formatTime(form.heure_debut.trim());
    const heureFin = formatTime(form.heure_fin.trim());

    if (!trimmedNom || !form.service_id || Number.isNaN(serviceId)) {
      setFormError("Veuillez renseigner le nom et le service.");
      return;
    }

    if (!form.type_horaire_id || Number.isNaN(typeHoraireId)) {
      setFormError("Veuillez sélectionner un type horaire.");
      return;
    }

    const pauseDebut = form.pause_debut.trim() ? formatTime(form.pause_debut.trim()) : null;
    const pauseFin = form.pause_fin.trim() ? formatTime(form.pause_fin.trim()) : null;

    if (!heureDebut || !heureFin) {
      setFormError("Veuillez renseigner les heures de début et de fin.");
      return;
    }

    const durationCheck = computePlanDurations(heureDebut, heureFin, pauseDebut, pauseFin);
    if (durationCheck.error) {
      setFormError(durationCheck.error);
      return;
    }

    const payload: PlanJournalierPayload = {
      nom: trimmedNom,
      description: form.description.trim() === "" ? null : form.description.trim(),
      type_horaire_id: typeHoraireId,
      heure_debut: heureDebut,
      heure_fin: heureFin,
      pause_debut: pauseDebut,
      pause_fin: pauseFin,
      service_id: serviceId,
    };

    setIsSubmitting(true);
    try {
      if (editingPlan) {
        await updatePlanJournalier(editingPlan.id, payload);
      } else {
        await createPlanJournalier(payload);
      }
      setIsModalOpen(false);
      setEditingPlan(null);
      await fetchPlans();
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (plan: PlanJournalier) => {
    setDeletingPlan(plan);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingPlan(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleConfirmDelete = async () => {
    if (!deletingPlan) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deletePlanJournalier(deletingPlan.id);
      setDeletingPlan(null);
      setBlockedContext(null);
      if (plans.length === 1 && page > 1) {
        setPage(page - 1);
      } else {
        await fetchPlans();
      }
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce roulement journalier."));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Roulements journaliers
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Modèles de journées associant un type horaire, un service et des plages horaires.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          disabled={missingPrerequisite}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau roulement journalier</span>
        </button>
      </div>

      {missingPrerequisite && (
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
              {missingServices && missingShiftTypes
                ? "Aucun service ni type d'horaire utilisable en roulement n'est configuré. Créez-les avant d'ajouter un roulement journalier."
                : missingServices
                  ? "Aucun service n'est encore configuré. Créez d'abord un service."
                  : "Aucun type d'horaire utilisable en roulement n'est encore configuré. Créez-en un d'abord."}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            {missingServices && (
              <Link
                to="/admin/services"
                className="font-semibold text-amber-950 underline hover:text-amber-700"
              >
                Créer un service
              </Link>
            )}
            {missingShiftTypes && (
              <Link
                to="/admin/types-horaire"
                className="font-semibold text-amber-950 underline hover:text-amber-700"
              >
                Créer un type horaire
              </Link>
            )}
          </div>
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
              placeholder="Rechercher par nom ou description..."
              aria-label="Rechercher un roulement journalier"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <select
            value={serviceFilter}
            onChange={(event) => handleServiceFilterChange(event.target.value)}
            aria-label="Filtrer par service"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les services</option>
            {services.map((service) => (
              <option key={service.id} value={service.id}>
                {service.nom} ({service.code})
              </option>
            ))}
          </select>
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
                  Nom
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Service
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Type horaire
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Horaires
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Travail / Pause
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
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des roulements journaliers...</span>
                    </span>
                  </td>
                </tr>
              ) : plans.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    Aucun roulement journalier trouvé.
                  </td>
                </tr>
              ) : (
                plans.map((plan) => {
                  const start = formatTime(plan.heure_debut);
                  const end = formatTime(plan.heure_fin);
                  const night = isNightShift(start, end);
                  const computed = computePlanDurations(
                    plan.heure_debut,
                    plan.heure_fin,
                    plan.pause_debut,
                    plan.pause_fin,
                  );
                  const workMin = plan.duree_travail_minutes ?? computed.workMinutes;
                  const pauseMin = plan.duree_pause_minutes ?? computed.pauseMinutes;
                  const titleParts: string[] = [];
                  if (plan.pause_debut && plan.pause_fin) {
                    titleParts.push(
                      `Pause : ${formatTime(plan.pause_debut)} – ${formatTime(plan.pause_fin)}`,
                    );
                  }
                  if (plan.description) {
                    titleParts.push(plan.description);
                  }
                  const workPauseTitle = titleParts.length > 0 ? titleParts.join(" · ") : undefined;
                  return (
                    <tr key={plan.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                        {plan.nom}
                      </td>
                      <td
                        className="px-4 py-3 font-mono text-xs text-slate-700 whitespace-nowrap"
                        title={plan.service_nom ?? undefined}
                      >
                        {plan.service_code ?? plan.service_nom ?? `Service #${plan.service_id}`}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span className="inline-flex items-center gap-2 text-slate-700">
                          {plan.type_horaire_couleur && (
                            <span
                              className="inline-block h-3.5 w-3.5 rounded-full border border-slate-300 shrink-0"
                              style={{ backgroundColor: plan.type_horaire_couleur }}
                              aria-hidden="true"
                            />
                          )}
                          <span>
                            {plan.type_horaire_code && plan.type_horaire_nom
                              ? `${plan.type_horaire_code} — ${plan.type_horaire_nom}`
                              : `Type #${plan.type_horaire_id}`}
                          </span>
                        </span>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span className="inline-flex items-center gap-2 font-mono text-xs text-slate-900">
                          <span>
                            {start} – {end}
                          </span>
                          {night && (
                            <span className="rounded-full bg-indigo-50 px-2 py-0.5 font-sans text-[11px] font-medium text-indigo-700 ring-1 ring-inset ring-indigo-600/20">
                              Nuit
                            </span>
                          )}
                        </span>
                      </td>
                      <td
                        className="px-4 py-3 font-mono text-xs text-slate-700 whitespace-nowrap"
                        title={workPauseTitle}
                      >
                        {formatDurationHours(workMin)} / {formatDurationHours(pauseMin)}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <EditIconButton onClick={() => openEditModal(plan)} />
                          <DeleteIconButton onClick={() => openDeleteDialog(plan)} />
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
        title={editingPlan ? "Modifier le roulement journalier" : "Nouveau roulement journalier"}
        size="md"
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
            <label htmlFor="plan-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="plan-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder="Ex. Quart Jour 12h"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="plan-service" className="block text-sm font-medium text-slate-700">
              Service <span className="text-red-600">*</span>
            </label>
            <select
              id="plan-service"
              required
              value={form.service_id}
              onChange={(event) => setForm((prev) => ({ ...prev, service_id: event.target.value }))}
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
            <label htmlFor="plan-type-horaire" className="block text-sm font-medium text-slate-700">
              Type horaire <span className="text-red-600">*</span>
            </label>
            <select
              id="plan-type-horaire"
              required
              value={form.type_horaire_id}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, type_horaire_id: event.target.value }))
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Sélectionner un type horaire...</option>
              {availableShiftTypes.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.code} — {st.nom}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="plan-heure-debut" className="block text-sm font-medium text-slate-700">
                Heure début <span className="text-red-600">*</span>
              </label>
              <input
                id="plan-heure-debut"
                type="time"
                required
                value={form.heure_debut}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, heure_debut: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="plan-heure-fin" className="block text-sm font-medium text-slate-700">
                Heure fin <span className="text-red-600">*</span>
              </label>
              <input
                id="plan-heure-fin"
                type="time"
                required
                value={form.heure_fin}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, heure_fin: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          {isNightShift(form.heure_debut, form.heure_fin) && (
            <p className="text-xs font-medium text-indigo-700">
              Quart de nuit détecté (l&apos;heure de fin se termine le lendemain).
            </p>
          )}

          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700">Pause</span>
              {(form.pause_debut || form.pause_fin) && (
                <button
                  type="button"
                  onClick={() =>
                    setForm((prev) => ({ ...prev, pause_debut: "", pause_fin: "" }))
                  }
                  className="text-xs font-medium text-slate-500 hover:text-slate-800 underline"
                >
                  Effacer
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="plan-pause-debut"
                  className="block text-sm font-medium text-slate-700"
                >
                  Début pause
                </label>
                <input
                  id="plan-pause-debut"
                  type="time"
                  value={form.pause_debut}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, pause_debut: event.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="plan-pause-fin"
                  className="block text-sm font-medium text-slate-700"
                >
                  Fin pause
                </label>
                <input
                  id="plan-pause-fin"
                  type="time"
                  value={form.pause_fin}
                  onChange={(event) =>
                    setForm((prev) => ({ ...prev, pause_fin: event.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>

            {(() => {
              const live = computePlanDurations(
                form.heure_debut,
                form.heure_fin,
                form.pause_debut,
                form.pause_fin,
              );
              if (live.error) {
                return (
                  <p className="text-xs font-medium text-red-700" role="alert">
                    {live.error}
                  </p>
                );
              }
              return (
                <p className="text-xs font-medium text-slate-700">
                  {live.pauseMinutes > 0
                    ? `Durée totale de travail : ${formatDurationHours(live.workMinutes)} (pause : ${formatDurationHours(live.pauseMinutes)})`
                    : `Durée totale de travail : ${formatDurationHours(live.workMinutes)}`}
                </p>
              );
            })()}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="plan-description" className="block text-sm font-medium text-slate-700">
              Description
            </label>
            <textarea
              id="plan-description"
              rows={3}
              value={form.description}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, description: event.target.value }))
              }
              placeholder="Informations complémentaires (optionnel)..."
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
              <span>{editingPlan ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingPlan !== null}
        title="Supprimer le roulement journalier"
        message={
          deletingPlan
            ? `Voulez-vous vraiment supprimer le roulement journalier « ${deletingPlan.nom} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        blockedHint={{
          label: "Voir les plans de roulement",
          to: "/admin/plans-roulement",
        }}
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
      />
    </div>
  );
}
