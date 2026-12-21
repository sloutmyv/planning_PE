import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, AlertTriangle, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createDepartement,
  deleteDepartement,
  detachDepartementLinks,
  extractDeletionBlockContext,
  listDepartements,
  listServices,
  updateDepartement,
  type DeletionBlockContext,
  type Departement,
  type DepartementPayload,
  type Service,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

interface DepartementFormState {
  code: string;
  nom: string;
  service_id: string;
  ordre: string;
  date_cloture: string;
}

const INITIAL_FORM_STATE: DepartementFormState = {
  code: "",
  nom: "",
  service_id: "",
  ordre: "10",
  date_cloture: "",
};

function getNextOrdre(items: ReadonlyArray<{ ordre: number }>): number {
  if (items.length === 0) {
    return 10;
  }
  const maxOrdre = items.reduce((max, item) => (item.ordre > max ? item.ordre : max), 0);
  return maxOrdre + 10;
}

function getTodayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function DepartementsPage() {
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [allDepartements, setAllDepartements] = useState<Departement[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [servicesLoaded, setServicesLoaded] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState<string>("");
  const [includeClosed, setIncludeClosed] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingDepartement, setEditingDepartement] = useState<Departement | null>(null);
  const [form, setForm] = useState<DepartementFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingDepartement, setDeletingDepartement] = useState<Departement | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadAllDepartements = useCallback(async () => {
    try {
      const response = await listDepartements({ page: 1, page_size: 200 });
      setAllDepartements(response.items);
    } catch {
      // Utilisé uniquement pour la réaffectation lors d'une suppression bloquée
    }
  }, []);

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
      } finally {
        if (active) {
          setServicesLoaded(true);
        }
      }
    }

    void loadServices();
    void loadAllDepartements();

    return () => {
      active = false;
    };
  }, [loadAllDepartements]);

  const fetchDepartements = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listDepartements({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        service_id: serviceFilter ? Number(serviceFilter) : undefined,
        include_closed: includeClosed,
      });
      setDepartements(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des départements."));
    } finally {
      setLoading(false);
    }
  }, [page, search, serviceFilter, includeClosed]);

  useEffect(() => {
    void fetchDepartements();
  }, [fetchDepartements]);

  const missingServicePrerequisite = servicesLoaded && services.length === 0;

  const reassignOptions = useMemo(() => {
    if (!deletingDepartement) {
      return [];
    }
    const source = allDepartements.length > 0 ? allDepartements : departements;
    return source
      .filter((item) => item.id !== deletingDepartement.id)
      .map((item) => ({ id: item.id, label: `${item.nom} (${item.code})` }));
  }, [allDepartements, departements, deletingDepartement]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleServiceFilterChange = (value: string) => {
    setServiceFilter(value);
    setPage(1);
  };

  const handleIncludeClosedChange = (checked: boolean) => {
    setIncludeClosed(checked);
    setPage(1);
  };

  const openCreateModal = () => {
    if (missingServicePrerequisite) {
      return;
    }
    const source = allDepartements.length > 0 ? allDepartements : departements;
    setEditingDepartement(null);
    setForm({
      ...INITIAL_FORM_STATE,
      service_id: serviceFilter || "",
      ordre: String(getNextOrdre(source)),
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (departement: Departement) => {
    setEditingDepartement(departement);
    setForm({
      code: departement.code,
      nom: departement.nom,
      service_id: String(departement.service_id),
      ordre: String(departement.ordre),
      date_cloture: departement.date_cloture ?? "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingDepartement(null);
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedCode = form.code.trim();
    const trimmedNom = form.nom.trim();
    const serviceId = Number(form.service_id);

    if (!trimmedCode || !trimmedNom || !form.service_id || Number.isNaN(serviceId)) {
      setFormError("Veuillez renseigner le code, le nom et le service.");
      return;
    }

    const parsedOrdre = Number(form.ordre);
    if (form.ordre.trim() === "" || !Number.isInteger(parsedOrdre) || parsedOrdre < 0) {
      setFormError("L'ordre doit être un entier positif ou nul.");
      return;
    }

    const payload: DepartementPayload = {
      code: trimmedCode,
      nom: trimmedNom,
      service_id: serviceId,
      ordre: parsedOrdre,
      date_cloture: form.date_cloture.trim() === "" ? null : form.date_cloture.trim(),
    };

    setIsSubmitting(true);
    try {
      if (editingDepartement) {
        await updateDepartement(editingDepartement.id, payload);
      } else {
        await createDepartement(payload);
      }
      setIsModalOpen(false);
      setEditingDepartement(null);
      await Promise.all([fetchDepartements(), loadAllDepartements()]);
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (departement: Departement) => {
    setDeletingDepartement(departement);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingDepartement(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleAfterDelete = async () => {
    setDeletingDepartement(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (departements.length === 1 && page > 1) {
      setPage(page - 1);
      await loadAllDepartements();
    } else {
      await Promise.all([fetchDepartements(), loadAllDepartements()]);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingDepartement) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteDepartement(deletingDepartement.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce département."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleCloseDepartement = async () => {
    if (!deletingDepartement) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await updateDepartement(deletingDepartement.id, {
        code: deletingDepartement.code,
        nom: deletingDepartement.nom,
        service_id: deletingDepartement.service_id,
        ordre: deletingDepartement.ordre,
        date_cloture: getTodayIso(),
      });
      await handleAfterDelete();
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de clôturer ce département."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (targetId: number | null) => {
    if (!deletingDepartement || targetId === null) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachDepartementLinks(deletingDepartement.id, targetId);
      await deleteDepartement(deletingDepartement.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(
        getErrorMessage(
          err,
          "Impossible de réaffecter les éléments liés et supprimer ce département.",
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
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Départements</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des départements rattachés aux services d&apos;exploitation.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          disabled={missingServicePrerequisite}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau département</span>
        </button>
      </div>

      {missingServicePrerequisite && (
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
              Aucun service n&apos;est encore configuré. Créez d&apos;abord un service avant
              d&apos;ajouter un département.
            </span>
          </div>
          <Link
            to="/admin/services"
            className="shrink-0 font-semibold text-amber-950 underline hover:text-amber-700"
          >
            Créer un service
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
              aria-label="Rechercher un département"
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

          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={includeClosed}
              onChange={(event) => handleIncludeClosedChange(event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
            />
            <span>Inclure clôturés</span>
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
                  Service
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
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des départements...</span>
                    </span>
                  </td>
                </tr>
              ) : departements.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    Aucun département trouvé.
                  </td>
                </tr>
              ) : (
                departements.map((dept) => (
                  <tr key={dept.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {dept.code}
                    </td>
                    <td className="px-4 py-3 text-slate-900 whitespace-nowrap">{dept.nom}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {dept.service_nom ?? `Service #${dept.service_id}`}
                    </td>
                    <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                      <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
                        {dept.ordre}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {dept.date_cloture ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEditModal(dept)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Modifier</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteDialog(dept)}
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
        title={editingDepartement ? "Modifier le département" : "Nouveau département"}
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
            <label htmlFor="dept-code" className="block text-sm font-medium text-slate-700">
              Code <span className="text-red-600">*</span>
            </label>
            <input
              id="dept-code"
              type="text"
              required
              maxLength={20}
              value={form.code}
              onChange={(event) => setForm((prev) => ({ ...prev, code: event.target.value }))}
              placeholder="Ex. PROD"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="dept-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="dept-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder="Ex. Production"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="dept-service" className="block text-sm font-medium text-slate-700">
              Service <span className="text-red-600">*</span>
            </label>
            <select
              id="dept-service"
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
            <label htmlFor="dept-ordre" className="block text-sm font-medium text-slate-700">
              Ordre <span className="text-red-600">*</span>
            </label>
            <input
              id="dept-ordre"
              type="number"
              required
              min={0}
              step={10}
              value={form.ordre}
              onChange={(event) => setForm((prev) => ({ ...prev, ordre: event.target.value }))}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
            <p className="text-xs text-slate-500">Ex. 10, 20, 30…</p>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="dept-cloture" className="block text-sm font-medium text-slate-700">
              Date de clôture
            </label>
            <input
              id="dept-cloture"
              type="date"
              value={form.date_cloture}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, date_cloture: event.target.value }))
              }
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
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
              <span>{editingDepartement ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingDepartement !== null}
        title="Supprimer le département"
        message={
          deletingDepartement
            ? `Voulez-vous vraiment supprimer le département « ${deletingDepartement.nom} » (${deletingDepartement.code}) ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        reassignOptions={reassignOptions}
        reassignLabel="Réaffecter les éléments liés vers un autre département"
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
        onCloseEntity={handleCloseDepartement}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
