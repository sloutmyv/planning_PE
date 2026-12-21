import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, Info, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createPlanRoulement,
  deletePlanRoulement,
  listPlansJournalier,
  listPlansRoulement,
  listSites,
  updatePlanRoulement,
  type PlanJournalier,
  type PlanRoulement,
  type PlanRoulementPayload,
  type SequenceSemaine,
  type Site,
  type TypePlanRoulement,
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

const TYPE_LABELS: Record<TypePlanRoulement, string> = {
  journee: "Journée",
  quart: "Quart",
};

interface PlanRoulementFormState {
  nom: string;
  site_id: string;
  type: TypePlanRoulement;
  temps_pause: string;
  duree_semaines: string;
  description: string;
}

function createEmptyWeek(semaine: number): SequenceSemaine {
  return {
    semaine,
    jours: JOURS_SEMAINE.map(({ jour }) => ({ jour, plan_journalier_id: null })),
  };
}

function normalizeSequence(
  existing: SequenceSemaine[],
  targetWeeks: number,
): SequenceSemaine[] {
  const safeWeeks = Math.min(Math.max(targetWeeks, MIN_SEMAINES), MAX_SEMAINES);
  const weekMap = new Map<number, Map<number, number | null>>();

  for (const w of existing) {
    const dayMap = new Map<number, number | null>();
    for (const d of w.jours) {
      dayMap.set(d.jour, d.plan_journalier_id);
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
        plan_journalier_id: existingDays?.get(jour) ?? null,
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
  site_id: "",
  type: "journee",
  temps_pause: "0",
  duree_semaines: "1",
  description: "",
};

export default function PlansRoulementPage() {
  const [plans, setPlans] = useState<PlanRoulement[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [siteFilter, setSiteFilter] = useState<string>("");
  const [typeFilter, setTypeFilter] = useState<string>("");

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
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadSites() {
      try {
        const sitesRes = await listSites({ page: 1, page_size: 200 });
        if (active) {
          setSites(sitesRes.items);
        }
      } catch {
        // Les erreurs de liste principale sont gérées séparément
      }
    }

    void loadSites();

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
        site_id: siteFilter ? Number(siteFilter) : undefined,
        type:
          typeFilter === "journee" || typeFilter === "quart"
            ? typeFilter
            : undefined,
      });
      setPlans(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des plans roulement."));
    } finally {
      setLoading(false);
    }
  }, [page, search, siteFilter, typeFilter]);

  useEffect(() => {
    void fetchPlans();
  }, [fetchPlans]);

  // Charger les plans journaliers éligibles pour le site sélectionné dans la modal
  useEffect(() => {
    if (!isModalOpen) {
      return;
    }

    const siteId = Number(form.site_id);
    if (!form.site_id || Number.isNaN(siteId)) {
      setEligiblePlans([]);
      setLoadingEligiblePlans(false);
      return;
    }

    let active = true;
    setLoadingEligiblePlans(true);

    async function loadEligiblePlans() {
      try {
        const response = await listPlansJournalier({
          site_id: siteId,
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
              plan_journalier_id:
                day.plan_journalier_id !== null && validIds.has(day.plan_journalier_id)
                  ? day.plan_journalier_id
                  : null,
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
  }, [isModalOpen, form.site_id]);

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

  const handleSiteFilterChange = (value: string) => {
    setSiteFilter(value);
    setPage(1);
  };

  const handleTypeFilterChange = (value: string) => {
    setTypeFilter(value);
    setPage(1);
  };

  const handleDureeChange = (value: string) => {
    setForm((prev) => ({ ...prev, duree_semaines: value }));
    const parsed = Number.parseInt(value, 10);
    if (!Number.isNaN(parsed) && parsed >= MIN_SEMAINES && parsed <= MAX_SEMAINES) {
      setSequence((prev) => normalizeSequence(prev, parsed));
    }
  };

  const handleSequenceCellChange = (
    semaine: number,
    jour: number,
    rawValue: string,
  ) => {
    const planId = rawValue === "" ? null : Number(rawValue);
    setSequence((prev) =>
      prev.map((week) =>
        week.semaine === semaine
          ? {
              ...week,
              jours: week.jours.map((d) =>
                d.jour === jour
                  ? { ...d, plan_journalier_id: Number.isNaN(planId) ? null : planId }
                  : d,
              ),
            }
          : week,
      ),
    );
  };

  const openCreateModal = () => {
    setEditingPlan(null);
    setForm({
      ...INITIAL_FORM_STATE,
      site_id: siteFilter || "",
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
      site_id: String(plan.site_id),
      type: plan.type,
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
    const siteId = Number(form.site_id);
    const tempsPause = Number(form.temps_pause);
    const dureeSemaines = Number(form.duree_semaines);

    if (!trimmedNom || !form.site_id || Number.isNaN(siteId)) {
      setFormError("Veuillez renseigner le nom et le site.");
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
      type: form.type,
      temps_pause: tempsPause,
      duree_semaines: dureeSemaines,
      sequence: finalSequence,
      site_id: siteId,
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
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingPlan(null);
    setDeleteError(null);
  };

  const handleConfirmDelete = async () => {
    if (!deletingPlan) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deletePlanRoulement(deletingPlan.id);
      setDeletingPlan(null);
      if (plans.length === 1 && page > 1) {
        setPage(page - 1);
      } else {
        await fetchPlans();
      }
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce plan roulement."));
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
            Modèles de cycles hebdomadaires combinant les plans journaliers éligibles par site.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau plan roulement</span>
        </button>
      </div>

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
            value={siteFilter}
            onChange={(event) => handleSiteFilterChange(event.target.value)}
            aria-label="Filtrer par site"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les sites</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.nom} ({site.code})
              </option>
            ))}
          </select>

          <select
            value={typeFilter}
            onChange={(event) => handleTypeFilterChange(event.target.value)}
            aria-label="Filtrer par type"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous</option>
            <option value="journee">Journée</option>
            <option value="quart">Quart</option>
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
                  Site
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Type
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
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des plans roulement...</span>
                    </span>
                  </td>
                </tr>
              ) : plans.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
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
                      {plan.site_nom ?? `Site #${plan.site_id}`}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
                          plan.type === "quart"
                            ? "bg-indigo-50 text-indigo-700 ring-indigo-600/20"
                            : "bg-sky-50 text-sky-700 ring-sky-600/20"
                        }`}
                      >
                        {TYPE_LABELS[plan.type]}
                      </span>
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
        size="lg"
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
              <label htmlFor="roulement-site" className="block text-sm font-medium text-slate-700">
                Site <span className="text-red-600">*</span>
              </label>
              <select
                id="roulement-site"
                required
                value={form.site_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, site_id: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un site...</option>
                {sites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.nom} ({site.code})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="roulement-type" className="block text-sm font-medium text-slate-700">
                Type <span className="text-red-600">*</span>
              </label>
              <select
                id="roulement-type"
                required
                value={form.type}
                onChange={(event) =>
                  setForm((prev) => ({
                    ...prev,
                    type: event.target.value === "quart" ? "quart" : "journee",
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="journee">Journée</option>
                <option value="quart">Quart</option>
              </select>
            </div>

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
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
              <h3 className="text-sm font-semibold text-slate-900">Éditeur de séquence</h3>
              {loadingEligiblePlans && (
                <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Chargement des plans journaliers...</span>
                </span>
              )}
            </div>

            <p className="flex items-start gap-1.5 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
              <Info className="h-3.5 w-3.5 mt-0.5 shrink-0 text-slate-500" aria-hidden="true" />
              <span>
                Seuls les plans journaliers associés à un type d&apos;horaire utilisable en
                roulement sont proposés.
              </span>
            </p>

            {!form.site_id ? (
              <p className="rounded-lg border border-dashed border-slate-300 px-3 py-4 text-center text-xs text-slate-500">
                Sélectionnez un site pour configurer la séquence.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50">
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
                          const value =
                            dayEntry && dayEntry.plan_journalier_id !== null
                              ? String(dayEntry.plan_journalier_id)
                              : "";
                          return (
                            <td key={jour} className="px-1 py-1.5 min-w-[115px]">
                              <select
                                aria-label={`Semaine ${week.semaine} - ${label}`}
                                value={value}
                                onChange={(event) =>
                                  handleSequenceCellChange(week.semaine, jour, event.target.value)
                                }
                                className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
                              >
                                <option value="">— Repos / aucun —</option>
                                {eligiblePlans.map((plan) => (
                                  <option key={plan.id} value={plan.id}>
                                    {getPlanOptionLabel(plan)}
                                  </option>
                                ))}
                              </select>
                            </td>
                          );
                        })}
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
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50">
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
                        const selectedPlan =
                          dayEntry && dayEntry.plan_journalier_id !== null
                            ? eligiblePlansById.get(dayEntry.plan_journalier_id)
                            : undefined;

                        if (!selectedPlan) {
                          return (
                            <td key={jour} className="px-1 py-1.5 text-center">
                              <span className="inline-flex w-full flex-col items-center justify-center rounded border border-slate-200 bg-slate-50 px-1.5 py-1 text-[11px] text-slate-400">
                                Repos
                              </span>
                            </td>
                          );
                        }

                        const bgColor = selectedPlan.type_horaire_couleur ?? "#e2e8f0";
                        const textColor = getContrastTextColor(selectedPlan.type_horaire_couleur);
                        const start = formatTime(selectedPlan.heure_debut);
                        const end = formatTime(selectedPlan.heure_fin);

                        return (
                          <td key={jour} className="px-1 py-1.5 text-center">
                            <span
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
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
      />
    </div>
  );
}
