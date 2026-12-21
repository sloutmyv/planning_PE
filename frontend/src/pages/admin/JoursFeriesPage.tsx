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

const PAGE_SIZE = 20;

const TYPE_LABELS: Record<TypeJourFerie, string> = {
  date_annuel: "Annuel (date fixe)",
  chome_specifique: "Chômé spécifique",
};

interface JourFerieFormState {
  nom: string;
  date: string;
  type: TypeJourFerie;
  service_id: string;
}

const INITIAL_FORM_STATE: JourFerieFormState = {
  nom: "",
  date: "",
  type: "date_annuel",
  service_id: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function JoursFeriesPage() {
  const [joursFeries, setJoursFeries] = useState<JourFerie[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState<string>("");
  const [typeFilter, setTypeFilter] = useState<string>("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<JourFerie | null>(null);
  const [form, setForm] = useState<JourFerieFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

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

  const fetchJoursFeries = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const parsedServiceId = serviceFilter ? Number(serviceFilter) : undefined;
      const parsedType: TypeJourFerie | undefined =
        typeFilter === "date_annuel" || typeFilter === "chome_specifique"
          ? typeFilter
          : undefined;
      const response = await listJoursFeries({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: parsedServiceId,
        type: parsedType,
      });
      setJoursFeries(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des jours fériés."));
    } finally {
      setLoading(false);
    }
  }, [page, search, serviceFilter, typeFilter]);

  useEffect(() => {
    void fetchJoursFeries();
  }, [fetchJoursFeries]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setPage(1);
  };

  const handleTypeFilterChange = (value: string) => {
    setTypeFilter(value);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingItem(null);
    setForm({
      ...INITIAL_FORM_STATE,
      service_id: serviceFilter || "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (item: JourFerie) => {
    setEditingItem(item);
    setForm({
      nom: item.nom,
      date: item.date,
      type: item.type,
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

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedNom = form.nom.trim();
    const trimmedDate = form.date.trim();

    if (!trimmedNom || !trimmedDate) {
      setFormError("Veuillez renseigner le nom et la date.");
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

    const payload: JourFeriePayload = {
      nom: trimmedNom,
      date: trimmedDate,
      type: form.type,
      service_id: serviceId,
    };

    setIsSubmitting(true);
    try {
      if (editingItem) {
        await updateJourFerie(editingItem.id, payload);
      } else {
        await createJourFerie(payload);
      }
      setIsModalOpen(false);
      setEditingItem(null);
      await fetchJoursFeries();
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

  const handleAfterDelete = async () => {
    setDeletingItem(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (joursFeries.length === 1 && page > 1) {
      setPage(page - 1);
    } else {
      await fetchJoursFeries();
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
      await handleAfterDelete();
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
      await handleAfterDelete();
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

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Jours fériés</h1>
          <p className="mt-1 text-sm text-slate-600">
            Référentiel des jours fériés annuels et chômés spécifiques, globaux ou par service.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau jour férié</span>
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

          <select
            value={typeFilter}
            onChange={(event) => handleTypeFilterChange(event.target.value)}
            aria-label="Filtrer par type"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les types</option>
            <option value="date_annuel">Annuel (date fixe)</option>
            <option value="chome_specifique">Chômé spécifique</option>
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
                  Type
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
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des jours fériés...</span>
                    </span>
                  </td>
                </tr>
              ) : joursFeries.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                    Aucun jour férié trouvé.
                  </td>
                </tr>
              ) : (
                joursFeries.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-slate-700 whitespace-nowrap">
                      {item.date}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {item.nom}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
                          item.type === "date_annuel"
                            ? "bg-blue-50 text-blue-700 ring-blue-600/20"
                            : "bg-amber-50 text-amber-800 ring-amber-600/20"
                        }`}
                      >
                        {TYPE_LABELS[item.type]}
                      </span>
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
              placeholder="Ex. Jour de l'An"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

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

          <div className="space-y-1.5">
            <label htmlFor="jf-type" className="block text-sm font-medium text-slate-700">
              Type <span className="text-red-600">*</span>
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
              <option value="date_annuel">Annuel (date fixe)</option>
              <option value="chome_specifique">Chômé spécifique</option>
            </select>
          </div>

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
            ? `Voulez-vous vraiment supprimer le jour férié « ${deletingItem.nom} » (${deletingItem.date}) ?`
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
