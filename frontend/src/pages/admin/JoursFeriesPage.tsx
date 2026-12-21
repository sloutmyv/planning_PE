import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createJourFerie,
  deleteJourFerie,
  detachJourFerieLinks,
  extractDeletionBlockContext,
  listJoursFeries,
  listServices,
  updateJourFerie,
  type DeletionBlockContext,
  type JourFerie,
  type JourFeriePayload,
  type Service,
  type TypeJourFerie,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";
import { formatJourFerieDate, MAX_DAYS_BY_MONTH, MOIS_FR } from "../../lib/holidays";

const PAGE_SIZE = 20;

interface JourFerieFormState {
  nom: string;
  type: TypeJourFerie;
  jour: string;
  mois: string;
  date: string;
  service_id: string;
}

const INITIAL_FORM_STATE: JourFerieFormState = {
  nom: "",
  type: "date_annuel",
  jour: "1",
  mois: "1",
  date: "",
  service_id: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function JoursFeriesPage() {
  const [services, setServices] = useState<Service[]>([]);

  // Section 1 : Fixes annuels (date_annuel)
  const [annuels, setAnnuels] = useState<JourFerie[]>([]);
  const [totalAnnuel, setTotalAnnuel] = useState(0);
  const [pageAnnuel, setPageAnnuel] = useState(1);
  const [pagesAnnuel, setPagesAnnuel] = useState(1);
  const [loadingAnnuel, setLoadingAnnuel] = useState(true);
  const [errorAnnuel, setErrorAnnuel] = useState<string | null>(null);

  // Section 2 : Spécifiques datés (chome_specifique)
  const [specifiques, setSpecifiques] = useState<JourFerie[]>([]);
  const [totalSpecifique, setTotalSpecifique] = useState(0);
  const [pageSpecifique, setPageSpecifique] = useState(1);
  const [pagesSpecifique, setPagesSpecifique] = useState(1);
  const [loadingSpecifique, setLoadingSpecifique] = useState(true);
  const [errorSpecifique, setErrorSpecifique] = useState<string | null>(null);

  // Filtres communs
  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState<string>("");

  // Modale création / édition
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<JourFerie | null>(null);
  const [form, setForm] = useState<JourFerieFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Dialog de suppression
  const [deletingItem, setDeletingItem] = useState<JourFerie | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadServices() {
      try {
        const response = await listServices({ page: 1, page_size: 200 });
        if (active) {
          setServices(response.items);
        }
      } catch {
        // Les erreurs de liste principale sont gérées séparément
      }
    }

    void loadServices();

    return () => {
      active = false;
    };
  }, []);

  const fetchAnnuels = useCallback(async () => {
    setLoadingAnnuel(true);
    setErrorAnnuel(null);
    try {
      const parsedServiceId = serviceFilter ? Number(serviceFilter) : undefined;
      const response = await listJoursFeries({
        page: pageAnnuel,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: parsedServiceId,
        type: "date_annuel",
      });
      setAnnuels(response.items);
      setTotalAnnuel(response.total);
      setPagesAnnuel(Math.max(response.pages, 1));
    } catch (err) {
      setErrorAnnuel(
        getErrorMessage(err, "Impossible de charger les jours fériés fixes annuels."),
      );
    } finally {
      setLoadingAnnuel(false);
    }
  }, [pageAnnuel, search, serviceFilter]);

  const fetchSpecifiques = useCallback(async () => {
    setLoadingSpecifique(true);
    setErrorSpecifique(null);
    try {
      const parsedServiceId = serviceFilter ? Number(serviceFilter) : undefined;
      const response = await listJoursFeries({
        page: pageSpecifique,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: parsedServiceId,
        type: "chome_specifique",
      });
      setSpecifiques(response.items);
      setTotalSpecifique(response.total);
      setPagesSpecifique(Math.max(response.pages, 1));
    } catch (err) {
      setErrorSpecifique(
        getErrorMessage(err, "Impossible de charger les jours fériés spécifiques."),
      );
    } finally {
      setLoadingSpecifique(false);
    }
  }, [pageSpecifique, search, serviceFilter]);

  useEffect(() => {
    void fetchAnnuels();
  }, [fetchAnnuels]);

  useEffect(() => {
    void fetchSpecifiques();
  }, [fetchSpecifiques]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPageAnnuel(1);
    setPageSpecifique(1);
  };

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setPageAnnuel(1);
    setPageSpecifique(1);
  };

  const openCreateModal = (type: TypeJourFerie) => {
    setEditingItem(null);
    setForm({
      ...INITIAL_FORM_STATE,
      type,
      service_id: serviceFilter || "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (item: JourFerie) => {
    setEditingItem(item);
    setForm({
      nom: item.nom,
      type: item.type,
      jour: item.jour !== null ? String(item.jour) : "1",
      mois: item.mois !== null ? String(item.mois) : "1",
      date: item.date ?? "",
      service_id: item.service_id !== null ? String(item.service_id) : "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingItem(null);
    setFormError(null);
  };

  const handleMoisChange = (newMoisValue: string) => {
    const moisNum = Number(newMoisValue);
    const maxDay = MAX_DAYS_BY_MONTH[moisNum - 1] ?? 31;
    setForm((prev) => {
      const currentJour = Number(prev.jour);
      const nextJour =
        Number.isNaN(currentJour) || currentJour < 1
          ? 1
          : currentJour > maxDay
            ? maxDay
            : currentJour;
      return {
        ...prev,
        mois: newMoisValue,
        jour: String(nextJour),
      };
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedNom = form.nom.trim();
    if (!trimmedNom) {
      setFormError("Veuillez renseigner le nom.");
      return;
    }

    let serviceId: number | null = null;
    if (form.service_id.trim() !== "") {
      const parsed = Number(form.service_id);
      if (Number.isNaN(parsed)) {
        setFormError("Le service sélectionné est invalide.");
        return;
      }
      serviceId = parsed;
    }

    let payload: JourFeriePayload;
    if (form.type === "date_annuel") {
      const jourNum = Number(form.jour);
      const moisNum = Number(form.mois);
      const maxDay = MAX_DAYS_BY_MONTH[moisNum - 1] ?? 31;
      if (
        !Number.isInteger(moisNum) ||
        moisNum < 1 ||
        moisNum > 12 ||
        !Number.isInteger(jourNum) ||
        jourNum < 1 ||
        jourNum > maxDay
      ) {
        setFormError("Veuillez sélectionner un jour et un mois valides.");
        return;
      }
      payload = {
        nom: trimmedNom,
        type: "date_annuel",
        jour: jourNum,
        mois: moisNum,
        date: null,
        service_id: serviceId,
      };
    } else {
      const trimmedDate = form.date.trim();
      if (!trimmedDate) {
        setFormError("Veuillez renseigner la date.");
        return;
      }
      payload = {
        nom: trimmedNom,
        type: "chome_specifique",
        date: trimmedDate,
        jour: null,
        mois: null,
        service_id: serviceId,
      };
    }

    setIsSubmitting(true);
    try {
      if (editingItem) {
        await updateJourFerie(editingItem.id, payload);
      } else {
        await createJourFerie(payload);
      }
      setIsModalOpen(false);
      setEditingItem(null);
      await Promise.all([fetchAnnuels(), fetchSpecifiques()]);
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (item: JourFerie) => {
    setDeletingItem(item);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingItem(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleAfterDelete = async (deletedType: TypeJourFerie) => {
    setDeletingItem(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (deletedType === "date_annuel") {
      if (annuels.length === 1 && pageAnnuel > 1) {
        setPageAnnuel(pageAnnuel - 1);
      } else {
        await fetchAnnuels();
      }
    } else {
      if (specifiques.length === 1 && pageSpecifique > 1) {
        setPageSpecifique(pageSpecifique - 1);
      } else {
        await fetchSpecifiques();
      }
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingItem) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteJourFerie(deletingItem.id);
      await handleAfterDelete(deletingItem.type);
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce jour férié."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (_targetId: number | null) => {
    if (!deletingItem) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachJourFerieLinks(deletingItem.id);
      await deleteJourFerie(deletingItem.id);
      await handleAfterDelete(deletingItem.type);
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(
        getErrorMessage(err, "Impossible de détacher les liens et supprimer ce jour férié."),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const selectedMoisNum = Number(form.mois);
  const maxDayForSelectedMois = MAX_DAYS_BY_MONTH[selectedMoisNum - 1] ?? 31;
  const dayOptions = Array.from({ length: maxDayForSelectedMois }, (_, idx) => idx + 1);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Jours fériés</h1>
        <p className="mt-1 text-sm text-slate-600">
          Référentiel des jours fériés fixes annuels (récurrents) et des jours fériés spécifiques
          (datés), globaux ou par service.
        </p>
      </div>

      {/* Barre de filtres commune */}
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
              aria-label="Rechercher un jour férié"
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

      {/* Section 1 : Jours fériés fixes annuels */}
      <section className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Jours fériés fixes annuels (récurrents)
            </h2>
            <p className="text-sm text-slate-600">
              Revenant chaque année à la même date (jour et mois, sans année).
            </p>
          </div>
          <button
            type="button"
            onClick={() => openCreateModal("date_annuel")}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouveau jour fixe</span>
          </button>
        </div>

        {errorAnnuel && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{errorAnnuel}</span>
          </div>
        )}

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th
                    scope="col"
                    className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                  >
                    Jour / Mois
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
                    Portée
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
                {loadingAnnuel ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Chargement des jours fixes annuels...</span>
                      </span>
                    </td>
                  </tr>
                ) : annuels.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      Aucun jour férié fixe annuel trouvé.
                    </td>
                  </tr>
                ) : (
                  annuels.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                        {formatJourFerieDate(item)}
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                        {item.nom}
                      </td>
                      <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                        {item.service_id === null ? (
                          <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            Global
                          </span>
                        ) : (
                          (item.service_nom ?? `Service #${item.service_id}`)
                        )}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => openEditModal(item)}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Modifier</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => openDeleteDialog(item)}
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
            page={pageAnnuel}
            pages={pagesAnnuel}
            total={totalAnnuel}
            pageSize={PAGE_SIZE}
            onPageChange={setPageAnnuel}
          />
        </div>
      </section>

      {/* Section 2 : Jours fériés spécifiques (datés) */}
      <section className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Jours fériés spécifiques (datés)
            </h2>
            <p className="text-sm text-slate-600">
              Jours fériés mobiles, ponts ou fermetures exceptionnelles à une date précise.
            </p>
          </div>
          <button
            type="button"
            onClick={() => openCreateModal("chome_specifique")}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors whitespace-nowrap"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nouveau jour spécifique</span>
          </button>
        </div>

        {errorSpecifique && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{errorSpecifique}</span>
          </div>
        )}

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th
                    scope="col"
                    className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                  >
                    Date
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
                    Portée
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
                {loadingSpecifique ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      <span className="inline-flex items-center gap-2">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Chargement des jours fériés spécifiques...</span>
                      </span>
                    </td>
                  </tr>
                ) : specifiques.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      Aucun jour férié spécifique trouvé.
                    </td>
                  </tr>
                ) : (
                  specifiques.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="px-4 py-3 font-mono text-xs text-slate-700 whitespace-nowrap">
                        {formatJourFerieDate(item)}
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                        {item.nom}
                      </td>
                      <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                        {item.service_id === null ? (
                          <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            Global
                          </span>
                        ) : (
                          (item.service_nom ?? `Service #${item.service_id}`)
                        )}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => openEditModal(item)}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Modifier</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => openDeleteDialog(item)}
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
            page={pageSpecifique}
            pages={pagesSpecifique}
            total={totalSpecifique}
            pageSize={PAGE_SIZE}
            onPageChange={setPageSpecifique}
          />
        </div>
      </section>

      {/* Modal création / édition */}
      <Modal
        isOpen={isModalOpen}
        onClose={closeModal}
        title={editingItem ? "Modifier le jour férié" : "Nouveau jour férié"}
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
            <label htmlFor="jf-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="jf-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder={
                form.type === "date_annuel" ? "Ex. Fête nationale" : "Ex. Lundi de Pâques 2026"
              }
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="jf-type" className="block text-sm font-medium text-slate-700">
              Catégorie <span className="text-red-600">*</span>
            </label>
            <select
              id="jf-type"
              required
              value={form.type}
              onChange={(event) =>
                setForm((prev) => ({
                  ...prev,
                  type:
                    event.target.value === "chome_specifique"
                      ? "chome_specifique"
                      : "date_annuel",
                }))
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="date_annuel">Fixe annuel (récurrent)</option>
              <option value="chome_specifique">Spécifique (date précise)</option>
            </select>
          </div>

          {form.type === "date_annuel" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label htmlFor="jf-jour" className="block text-sm font-medium text-slate-700">
                  Jour <span className="text-red-600">*</span>
                </label>
                <select
                  id="jf-jour"
                  required
                  value={form.jour}
                  onChange={(event) => setForm((prev) => ({ ...prev, jour: event.target.value }))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  {dayOptions.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="jf-mois" className="block text-sm font-medium text-slate-700">
                  Mois <span className="text-red-600">*</span>
                </label>
                <select
                  id="jf-mois"
                  required
                  value={form.mois}
                  onChange={(event) => handleMoisChange(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                >
                  {MOIS_FR.map((label, idx) => (
                    <option key={label} value={idx + 1}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label htmlFor="jf-date" className="block text-sm font-medium text-slate-700">
                Date <span className="text-red-600">*</span>
              </label>
              <input
                id="jf-date"
                type="date"
                required
                value={form.date}
                onChange={(event) => setForm((prev) => ({ ...prev, date: event.target.value }))}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="jf-service" className="block text-sm font-medium text-slate-700">
              Portée / Service
            </label>
            <select
              id="jf-service"
              value={form.service_id}
              onChange={(event) => setForm((prev) => ({ ...prev, service_id: event.target.value }))}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Global (tous les services)</option>
              {services.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.nom} ({service.code})
                </option>
              ))}
            </select>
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
              <span>{editingItem ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingItem !== null}
        title="Supprimer le jour férié"
        message={
          deletingItem
            ? `Voulez-vous vraiment supprimer le jour férié « ${deletingItem.nom} » (${formatJourFerieDate(deletingItem)}) ?`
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
