import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  Copy,
  Info,
  Loader2,
  Pencil,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createPlanRoulement,
  deletePlanRoulement,
  detachPlanRoulementLinks,
  extractDeletionBlockContext,
  listPlansJournalier,
  listPlansRoulement,
  listServices,
  updatePlanRoulement,
  type DeletionBlockContext,
  type PlanJournalier,
  type PlanRoulement,
  type PlanRoulementPayload,
  type SequenceSemaine,
  type Service,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;
const MIN_SEMAINES = 1;
const MAX_SEMAINES = 52;

const JOURS_SEMAINE: ReadonlyArray<{ jour: number; label: string; short: string }> = [
  { jour: 1, label: "Lundi", short: "Lun" },
  { jour: 2, label: "Mardi", short: "Mar" },
  { jour: 3, label: "Mercredi", short: "Mer" },
  { jour: 4, label: "Jeudi", short: "Jeu" },
  { jour: 5, label: "Vendredi", short: "Ven" },
  { jour: 6, label: "Samedi", short: "Sam" },
  { jour: 7, label: "Dimanche", short: "Dim" },
];

interface PlanRoulementFormState {
  nom: string;
  service_id: string;
  temps_pause: string;
  duree_semaines: string;
  description: string;
}

function createEmptyWeek(semaine: number): SequenceSemaine {
  return {
    semaine,
    jours: JOURS_SEMAINE.map(({ jour }) => ({ jour, plan_journalier_ids: [] })),
  };
}

function renumberWeeks(weeks: SequenceSemaine[]): SequenceSemaine[] {
  return weeks.map((week, idx) => ({
    semaine: idx + 1,
    jours: week.jours.map((day) => ({
      jour: day.jour,
      plan_journalier_ids: [...day.plan_journalier_ids],
    })),
  }));
}

function extractUniquePlanIds(day: unknown): number[] {
  if (!day || typeof day !== "object") {
    return [];
  }
  const rawIds = (day as { plan_journalier_ids?: unknown }).plan_journalier_ids;
  if (!Array.isArray(rawIds)) {
    return [];
  }
  const seen = new Set<number>();
  const result: number[] = [];
  for (const rawId of rawIds) {
    if (typeof rawId === "number" && Number.isInteger(rawId) && !seen.has(rawId)) {
      seen.add(rawId);
      result.push(rawId);
    }
  }
  return result;
}

function normalizeSequence(
  existing: SequenceSemaine[],
  targetWeeks: number,
): SequenceSemaine[] {
  const safeWeeks = Math.min(Math.max(targetWeeks, MIN_SEMAINES), MAX_SEMAINES);
  const weekMap = new Map<number, Map<number, number[]>>();

  for (const w of existing) {
    const dayMap = new Map<number, number[]>();
    for (const d of w.jours) {
      dayMap.set(d.jour, extractUniquePlanIds(d));
    }
    weekMap.set(w.semaine, dayMap);
  }

  const result: SequenceSemaine[] = [];
  for (let s = 1; s <= safeWeeks; s += 1) {
    const existingDays = weekMap.get(s);
    result.push({
      semaine: s,
      jours: JOURS_SEMAINE.map(({ jour }) => ({
        jour,
        plan_journalier_ids: existingDays?.get(jour) ? [...existingDays.get(jour)!] : [],
      })),
    });
  }
  return result;
}

function formatTime(value: string): string {
  return value.slice(0, 5);
}

function getPlanOptionLabel(plan: PlanJournalier): string {
  const code = plan.type_horaire_code ?? "?";
  return `${plan.nom} (${code} ${formatTime(plan.heure_debut)}–${formatTime(plan.heure_fin)})`;
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

function getContrastTextColor(hexColor: string | null): string {
  if (!hexColor) {
    return "#0f172a";
  }
  const clean = hexColor.replace("#", "");
  if (clean.length !== 6) {
    return "#0f172a";
  }
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) {
    return "#0f172a";
  }
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.6 ? "#0f172a" : "#ffffff";
}

const INITIAL_FORM_STATE: PlanRoulementFormState = {
  nom: "",
  service_id: "",
  temps_pause: "0",
  duree_semaines: "1",
  description: "",
};

export default function PlansRoulementPage() {
  const [plans, setPlans] = useState<PlanRoulement[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [globalEligibleCount, setGlobalEligibleCount] = useState(0);
  const [prereqsLoaded, setPrereqsLoaded] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState<string>("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingPlan, setEditingPlan] = useState<PlanRoulement | null>(null);
  const [form, setForm] = useState<PlanRoulementFormState>(INITIAL_FORM_STATE);
  const [sequence, setSequence] = useState<SequenceSemaine[]>([createEmptyWeek(1)]);
  const [eligiblePlans, setEligiblePlans] = useState<PlanJournalier[]>([]);
  const [loadingEligiblePlans, setLoadingEligiblePlans] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingPlan, setDeletingPlan] = useState<PlanRoulement | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadPrerequisites() {
      try {
        const [servicesRes, eligibleRes] = await Promise.all([
          listServices({ page: 1, page_size: 200 }),
          listPlansJournalier({
            utilisable_dans_roulement: true,
            page: 1,
            page_size: 200,
          }),
        ]);
        if (active) {
          setServices(servicesRes.items);
          setGlobalEligibleCount(eligibleRes.items.length);
        }
      } catch {
        // Les erreurs de liste principale sont gérées séparément
      } finally {
        if (active) {
          setPrereqsLoaded(true);
        }
      }
    }

    void loadPrerequisites();

  return () => {
      active = false;
    };
  }, []);

  const fetchPlans = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listPlansRoulement({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: serviceFilter ? Number(serviceFilter) : undefined,
      });
      setPlans(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des plans roulement."));
    } finally {
      setLoading(false);
    }
  }, [page, search, serviceFilter]);

  useEffect(() => {
    void fetchPlans();
  }, [fetchPlans]);

  // Charger les plans journaliers éligibles pour le service sélectionné dans la modal
  useEffect(() => {
    if (!isModalOpen) {
      return;
    }

    const serviceId = Number(form.service_id);
    if (!form.service_id || Number.isNaN(serviceId)) {
      setEligiblePlans([]);
      setLoadingEligiblePlans(false);
      return;
    }

    let active = true;
    setLoadingEligiblePlans(true);

    async function loadEligiblePlans() {
      try {
        const response = await listPlansJournalier({
          service_id: serviceId,
          utilisable_dans_roulement: true,
          page: 1,
          page_size: 200,
        });
        if (!active) {
          return;
        }
        setEligiblePlans(response.items);
        const validIds = new Set(response.items.map((p) => p.id));
        setSequence((prev) =>
          prev.map((week) => ({
            ...week,
            jours: week.jours.map((day) => ({
              ...day,
              plan_journalier_ids: day.plan_journalier_ids.filter((id) => validIds.has(id)),
            })),
          })),
        );
      } catch {
        if (active) {
          setEligiblePlans([]);
        }
      } finally {
        if (active) {
          setLoadingEligiblePlans(false);
        }
      }
    }

    void loadEligiblePlans();

  return () => {
      active = false;
    };
  }, [isModalOpen, form.service_id]);

  const missingServices = prereqsLoaded && services.length === 0;
  const missingEligiblePlans = prereqsLoaded && globalEligibleCount === 0;
  const missingPrerequisite = missingServices || missingEligiblePlans;

  const eligiblePlansById = useMemo(() => {
    const map = new Map<number, PlanJournalier>();
    for (const plan of eligiblePlans) {
      map.set(plan.id, plan);
    }
    return map;
  }, [eligiblePlans]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setPage(1);
  };

  const handleDureeChange = (value: string) => {
    setForm((prev) => ({ ...prev, duree_semaines: value }));
    const parsed = Number.parseInt(value, 10);
    if (!Number.isNaN(parsed) && parsed >= MIN_SEMAINES && parsed <= MAX_SEMAINES) {
      setSequence((prev) => normalizeSequence(prev, parsed));
    }
  };

  const handleAddWeek = () => {
    setSequence((prev) => {
      if (prev.length >= MAX_SEMAINES) {
        return prev;
      }
      const next = [...prev, createEmptyWeek(prev.length + 1)];
      setForm((f) => ({ ...f, duree_semaines: String(next.length) }));
      return next;
    });
  };

  const handleDuplicateWeek = (weekNumber: number) => {
    setSequence((prev) => {
      if (prev.length >= MAX_SEMAINES) {
        return prev;
      }
      const source = prev.find((w) => w.semaine === weekNumber);
      if (!source) {
        return prev;
      }
      const copy: SequenceSemaine = {
        semaine: prev.length + 1,
        jours: source.jours.map((day) => ({
          jour: day.jour,
          plan_journalier_ids: [...day.plan_journalier_ids],
        })),
      };
      const next = [...prev, copy];
      setForm((f) => ({ ...f, duree_semaines: String(next.length) }));
      return next;
    });
  };

  const handleRemoveWeek = (weekNumber: number) => {
    setSequence((prev) => {
      if (prev.length <= MIN_SEMAINES) {
        return prev;
      }
      const next = renumberWeeks(prev.filter((w) => w.semaine !== weekNumber));
      setForm((f) => ({ ...f, duree_semaines: String(next.length) }));
      return next;
    });
  };

  const handleAddPlanToDay = (semaine: number, jour: number, rawValue: string) => {
    if (rawValue === "") {
      return;
    }
    const planId = Number(rawValue);
    if (Number.isNaN(planId)) {
      return;
    }
    setSequence((prev) =>
      prev.map((week) =>
        week.semaine === semaine
          ? {
              ...week,
              jours: week.jours.map((d) =>
                d.jour === jour && !d.plan_journalier_ids.includes(planId)
                  ? { ...d, plan_journalier_ids: [...d.plan_journalier_ids, planId] }
                  : d,
              ),
            }
          : week,
      ),
    );
  };

  const handleRemovePlanFromDay = (semaine: number, jour: number, planId: number) => {
    setSequence((prev) =>
      prev.map((week) =>
        week.semaine === semaine
          ? {
              ...week,
              jours: week.jours.map((d) =>
                d.jour === jour
                  ? {
                      ...d,
                      plan_journalier_ids: d.plan_journalier_ids.filter((id) => id !== planId),
                    }
                  : d,
              ),
            }
          : week,
      ),
    );
  };

  const openCreateModal = () => {
    if (missingPrerequisite) {
      return;
    }
    setEditingPlan(null);
    setForm({
      ...INITIAL_FORM_STATE,
      service_id: serviceFilter || "",
    });
    setSequence([createEmptyWeek(1)]);
    setEligiblePlans([]);
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (plan: PlanRoulement) => {
    setEditingPlan(plan);
    setForm({
      nom: plan.nom,
      service_id: String(plan.service_id),
      temps_pause: String(plan.temps_pause),
      duree_semaines: String(plan.duree_semaines),
      description: plan.description ?? "",
    });
    setSequence(normalizeSequence(plan.sequence, plan.duree_semaines));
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
    const tempsPause = Number(form.temps_pause);
    const dureeSemaines = sequence.length;

    if (!trimmedNom || !form.service_id || Number.isNaN(serviceId)) {
      setFormError("Veuillez renseigner le nom et le service.");
      return;
    }

    if (!Number.isInteger(tempsPause) || tempsPause < 0) {
      setFormError("Le temps de pause doit être un entier supérieur ou égal à 0.");
      return;
    }

    if (
      !Number.isInteger(dureeSemaines) ||
      dureeSemaines < MIN_SEMAINES ||
      dureeSemaines > MAX_SEMAINES
    ) {
      setFormError(
        `La durée doit être un entier compris entre ${MIN_SEMAINES} et ${MAX_SEMAINES} semaines.`,
      );
      return;
    }

    const finalSequence = normalizeSequence(sequence, dureeSemaines);

    const payload: PlanRoulementPayload = {
      nom: trimmedNom,
      description: form.description.trim() === "" ? null : form.description.trim(),
      temps_pause: tempsPause,
      duree_semaines: dureeSemaines,
      sequence: finalSequence,
      service_id: serviceId,
    };

    setIsSubmitting(true);
    try {
      if (editingPlan) {
        await updatePlanRoulement(editingPlan.id, payload);
      } else {
        await createPlanRoulement(payload);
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

  const openDeleteDialog = (plan: PlanRoulement) => {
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
      await deletePlanRoulement(deletingPlan.id);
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
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce plan roulement."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (_targetId: number | null) => {
    if (!deletingPlan) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachPlanRoulementLinks(deletingPlan.id);
      await deletePlanRoulement(deletingPlan.id);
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
      setDeleteError(
        getErrorMessage(
          err,
          "Impossible de détacher les liens et supprimer ce plan roulement.",
        ),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Plans roulement</h1>
          <p className="mt-1 text-sm text-slate-600">
            Modèles de cycles hebdomadaires combinant les roulements journaliers éligibles par service.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          disabled={missingPrerequisite}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau plan roulement</span>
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
              {missingServices && missingEligiblePlans
                ? "Aucun service ni roulement journalier utilisable en roulement n'est configuré."
                : missingServices
                  ? "Aucun service n'est encore configuré. Créez d'abord un service."
                  : "Aucun roulement journalier utilisable en roulement n'est disponible. Créez-en un d'abord."}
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
            {missingEligiblePlans && (
              <Link
                to="/admin/plans-journalier"
                className="font-semibold text-amber-950 underline hover:text-amber-700"
              >
                Créer un roulement journalier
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
              aria-label="Rechercher un plan roulement"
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
                  Durée
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Pause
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
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des plans roulement...</span>
                    </span>
                  </td>
                </tr>
              ) : plans.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                    Aucun plan roulement trouvé.
                  </td>
                </tr>
              ) : (
                plans.map((plan) => (
                  <tr key={plan.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {plan.nom}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {plan.service_nom ?? `Service #${plan.service_id}`}
                    </td>
                    <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                      {plan.duree_semaines} sem.
                    </td>
                    <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                      {plan.temps_pause} min
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEditModal(plan)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Modifier</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteDialog(plan)}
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
        title={editingPlan ? "Modifier le plan roulement" : "Nouveau plan roulement"}
        size="xl"
      >
        <form onSubmit={handleSubmit} className="space-y-5">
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
              <label htmlFor="roulement-nom" className="block text-sm font-medium text-slate-700">
                Nom <span className="text-red-600">*</span>
              </label>
              <input
                id="roulement-nom"
                type="text"
                required
                maxLength={100}
                value={form.nom}
                onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
                placeholder="Ex. Cycle Quart 3x8"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="roulement-service"
                className="block text-sm font-medium text-slate-700"
              >
                Service <span className="text-red-600">*</span>
              </label>
              <select
                id="roulement-service"
                required
                value={form.service_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, service_id: event.target.value }))
                }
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
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="roulement-pause" className="block text-sm font-medium text-slate-700">
                Temps de pause (min) <span className="text-red-600">*</span>
              </label>
              <input
                id="roulement-pause"
                type="number"
                required
                min={0}
                step={1}
                value={form.temps_pause}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, temps_pause: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="roulement-duree" className="block text-sm font-medium text-slate-700">
                Durée (semaines) <span className="text-red-600">*</span>
              </label>
              <input
                id="roulement-duree"
                type="number"
                required
                min={MIN_SEMAINES}
                max={MAX_SEMAINES}
                step={1}
                value={form.duree_semaines}
                onChange={(event) => handleDureeChange(event.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="roulement-description"
              className="block text-sm font-medium text-slate-700"
            >
              Description
            </label>
            <textarea
              id="roulement-description"
              rows={2}
              value={form.description}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, description: event.target.value }))
              }
              placeholder="Informations complémentaires (optionnel)..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          {/* Éditeur de séquence */}
          <section className="space-y-2.5 border-t border-slate-200 pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-semibold text-slate-900">Éditeur de séquence</h3>
                <span className="inline-flex items-center rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20">
                  Cycle de {sequence.length} semaine(s)
                </span>
              </div>

              <div className="flex items-center gap-2">
                {loadingEligiblePlans && (
                  <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    <span>Chargement...</span>
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleAddWeek}
                  disabled={sequence.length >= MAX_SEMAINES}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-blue-600 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Ajouter une semaine</span>
                </button>
              </div>
            </div>

            <p className="flex items-start gap-1.5 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
              <Info className="h-3.5 w-3.5 mt-0.5 shrink-0 text-slate-500" aria-hidden="true" />
              <span>
                Seuls les roulements journaliers associés à un type d&apos;horaire utilisable en
                roulement sont proposés. Vous pouvez cumuler plusieurs créneaux sur un même jour
                (ex. poste 24h/24).
              </span>
            </p>

            {!form.service_id ? (
              <p className="rounded-lg border border-dashed border-slate-300 px-3 py-4 text-center text-xs text-slate-500">
                Sélectionnez un service pour configurer la séquence.
              </p>
            ) : (
              <div className="max-h-[420px] overflow-y-auto overflow-x-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 sticky top-0 z-10">
                    <tr>
                      <th
                        scope="col"
                        className="px-2 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                      >
                        Sem.
                      </th>
                      {JOURS_SEMAINE.map(({ jour, short }) => (
                        <th
                          key={jour}
                          scope="col"
                          className="px-1.5 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                        >
                          {short}
                        </th>
                      ))}
                      <th
                        scope="col"
                        className="px-2 py-2 text-right font-semibold text-slate-700 whitespace-nowrap"
                      >
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {sequence.map((week) => (
                      <tr key={week.semaine}>
                        <td className="px-2 py-2 font-semibold text-slate-700 whitespace-nowrap">
                          S{week.semaine}
                        </td>
                        {JOURS_SEMAINE.map(({ jour, label }) => {
                          const dayEntry = week.jours.find((d) => d.jour === jour);
                          const selectedIds = dayEntry?.plan_journalier_ids ?? [];
                          const availableForDay = eligiblePlans.filter(
                            (plan) => !selectedIds.includes(plan.id),
                          );
                          return (
                            <td key={jour} className="px-1 py-1.5 align-top min-w-[130px]">
                              <div className="flex flex-col gap-1">
                                {selectedIds.map((planId) => {
                                  const plan = eligiblePlansById.get(planId);
                                  if (!plan) {
                                    return null;
                                  }
                                  const start = formatTime(plan.heure_debut);
                                  const end = formatTime(plan.heure_fin);
                                  return (
                                    <span
                                      key={plan.id}
                                      className="inline-flex items-center justify-between gap-1 rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] text-slate-800"
                                    >
                                      <span className="inline-flex items-center gap-1 min-w-0">
                                        <span
                                          className="inline-block h-2.5 w-2.5 shrink-0 rounded-full border border-slate-300"
                                          style={{
                                            backgroundColor:
                                              plan.type_horaire_couleur ?? "#cbd5e1",
                                          }}
                                          aria-hidden="true"
                                        />
                                        <span className="font-semibold shrink-0">
                                          {plan.type_horaire_code ?? "PLAN"}
                                        </span>
                                        <span className="font-mono text-[10px] text-slate-500 truncate">
                                          {start}–{end}
                                        </span>
                                      </span>
                                      <button
                                        type="button"
                                        onClick={() =>
                                          handleRemovePlanFromDay(week.semaine, jour, plan.id)
                                        }
                                        aria-label={`Retirer ${plan.nom} — Semaine ${week.semaine} - ${label}`}
                                        className="rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 shrink-0"
                                      >
                                        <X className="h-3 w-3" aria-hidden="true" />
                                      </button>
                                    </span>
                                  );
                                })}
                                <select
                                  aria-label={`Ajouter un roulement journalier — Semaine ${week.semaine} - ${label}`}
                                  value=""
                                  disabled={availableForDay.length === 0}
                                  onChange={(event) =>
                                    handleAddPlanToDay(week.semaine, jour, event.target.value)
                                  }
                                  className="h-8 w-full rounded border border-slate-300 bg-white px-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600 disabled:bg-slate-50 disabled:text-slate-400"
                                >
                                  <option value="">
                                    {selectedIds.length === 0 ? "— Repos —" : "+ Ajouter…"}
                                  </option>
                                  {availableForDay.map((plan) => (
                                    <option key={plan.id} value={plan.id}>
                                      {getPlanOptionLabel(plan)}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            </td>
                          );
                        })}
                        <td className="px-2 py-1.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => handleDuplicateWeek(week.semaine)}
                              disabled={sequence.length >= MAX_SEMAINES}
                              aria-label={`Dupliquer la semaine ${week.semaine}`}
                              title="Dupliquer en fin de cycle"
                              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <Copy className="h-3 w-3" aria-hidden="true" />
                              <span>Dupliquer</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRemoveWeek(week.semaine)}
                              disabled={sequence.length <= MIN_SEMAINES}
                              aria-label={`Supprimer la semaine ${week.semaine}`}
                              title="Supprimer cette semaine"
                              className="inline-flex items-center gap-1 rounded border border-red-200 bg-white px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <Trash2 className="h-3 w-3" aria-hidden="true" />
                              <span>Supprimer</span>
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Aperçu calendrier type */}
          <section className="space-y-2.5 border-t border-slate-200 pt-4">
            <h3 className="text-sm font-semibold text-slate-900">Aperçu calendrier type</h3>
            <div className="max-h-[420px] overflow-y-auto overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 sticky top-0 z-10">
                  <tr>
                    <th
                      scope="col"
                      className="px-2 py-2 text-left font-semibold text-slate-700 whitespace-nowrap"
                    >
                      Sem.
                    </th>
                    {JOURS_SEMAINE.map(({ jour, short }) => (
                      <th
                        key={jour}
                        scope="col"
                        className="px-1.5 py-2 text-center font-semibold text-slate-700 whitespace-nowrap"
                      >
                        {short}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {sequence.map((week) => (
                    <tr key={week.semaine}>
                      <td className="px-2 py-2 font-semibold text-slate-700 whitespace-nowrap">
                        S{week.semaine}
                      </td>
                      {JOURS_SEMAINE.map(({ jour }) => {
                        const dayEntry = week.jours.find((d) => d.jour === jour);
                        const selectedPlans = (dayEntry?.plan_journalier_ids ?? [])
                          .map((id) => eligiblePlansById.get(id))
                          .filter((p): p is PlanJournalier => Boolean(p));

                        if (selectedPlans.length === 0) {
                          return (
                            <td key={jour} className="px-1 py-1.5 text-center align-top">
                              <span className="inline-flex w-full flex-col items-center justify-center rounded border border-slate-200 bg-slate-50 px-1.5 py-1 text-[11px] text-slate-400">
                                Repos
                              </span>
                            </td>
                          );
                        }

                        return (
                          <td key={jour} className="px-1 py-1.5 text-center align-top">
                            <div className="flex flex-col gap-1">
                              {selectedPlans.map((selectedPlan) => {
                                const bgColor = selectedPlan.type_horaire_couleur ?? "#e2e8f0";
                                const textColor = getContrastTextColor(
                                  selectedPlan.type_horaire_couleur,
                                );
                                const start = formatTime(selectedPlan.heure_debut);
                                const end = formatTime(selectedPlan.heure_fin);
                                return (
                                  <span
                                    key={selectedPlan.id}
                                    className="inline-flex w-full flex-col items-center justify-center rounded px-1.5 py-1 text-[11px] leading-tight shadow-sm"
                                    style={{ backgroundColor: bgColor, color: textColor }}
                                    title={`${selectedPlan.nom} (${start}–${end})`}
                                  >
                                    <span className="font-bold">
                                      {selectedPlan.type_horaire_code ?? "PLAN"}
                                    </span>
                                    <span className="font-mono text-[10px] opacity-95">
                                      {start}–{end}
                                    </span>
                                  </span>
                                );
                              })}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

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
        title="Supprimer le plan roulement"
        message={
          deletingPlan
            ? `Voulez-vous vraiment supprimer le plan roulement « ${deletingPlan.nom} » ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        allowDetachWithoutTarget
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
