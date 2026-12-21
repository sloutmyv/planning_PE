import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createService,
  deleteService,
  detachServiceLinks,
  extractDeletionBlockContext,
  listServices,
  updateService,
  type DeletionBlockContext,
  type Service,
  type ServicePayload,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

const TIMEZONE_SUGGESTIONS = [
  "Pacific/Noumea",
  "Europe/Paris",
  "UTC",
  "Australia/Sydney",
  "Pacific/Tahiti",
  "Indian/Reunion",
];

interface ServiceFormState {
  code: string;
  nom: string;
  fuseau_horaire: string;
  adresse: string;
}

const INITIAL_FORM_STATE: ServiceFormState = {
  code: "",
  nom: "",
  fuseau_horaire: "Pacific/Noumea",
  adresse: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function ServicesPage() {
  const [services, setServices] = useState<Service[]>([]);
  const [allServices, setAllServices] = useState<Service[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingService, setEditingService] = useState<Service | null>(null);
  const [form, setForm] = useState<ServiceFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingService, setDeletingService] = useState<Service | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const fetchAllServices = useCallback(async () => {
    try {
      const response = await listServices({ page: 1, page_size: 200 });
      setAllServices(response.items);
    } catch {
      // Utilisé uniquement pour la réaffectation lors d'une suppression bloquée
    }
  }, []);

  const fetchServices = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listServices({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
      });
      setServices(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des services."));
    } finally {
      setLoading(false);
    }
  }, [page, search]);

  useEffect(() => {
    void fetchServices();
  }, [fetchServices]);

  useEffect(() => {
    void fetchAllServices();
  }, [fetchAllServices]);

  const reassignOptions = useMemo(() => {
    if (!deletingService) {
      return [];
    }
    const source = allServices.length > 0 ? allServices : services;
    return source
      .filter((item) => item.id !== deletingService.id)
      .map((item) => ({ id: item.id, label: `${item.nom} (${item.code})` }));
  }, [allServices, services, deletingService]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingService(null);
    setForm(INITIAL_FORM_STATE);
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (service: Service) => {
    setEditingService(service);
    setForm({
      code: service.code,
      nom: service.nom,
      fuseau_horaire: service.fuseau_horaire,
      adresse: service.adresse ?? "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingService(null);
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const payload: ServicePayload = {
      code: form.code.trim(),
      nom: form.nom.trim(),
      fuseau_horaire: form.fuseau_horaire.trim(),
      adresse: form.adresse.trim() === "" ? null : form.adresse.trim(),
    };

    if (!payload.code || !payload.nom || !payload.fuseau_horaire) {
      setFormError("Veuillez renseigner le code, le nom et le fuseau horaire.");
      return;
    }

    setIsSubmitting(true);
    try {
      if (editingService) {
        await updateService(editingService.id, payload);
      } else {
        await createService(payload);
      }
      setIsModalOpen(false);
      setEditingService(null);
      await Promise.all([fetchServices(), fetchAllServices()]);
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (service: Service) => {
    setDeletingService(service);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingService(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleAfterDelete = async () => {
    setDeletingService(null);
    setBlockedContext(null);
    setDeleteError(null);
    if (services.length === 1 && page > 1) {
      setPage(page - 1);
      await fetchAllServices();
    } else {
      await Promise.all([fetchServices(), fetchAllServices()]);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingService) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteService(deletingService.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce service."));
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDetachAndDelete = async (targetId: number | null) => {
    if (!deletingService || targetId === null) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await detachServiceLinks(deletingService.id, targetId);
      await deleteService(deletingService.id);
      await handleAfterDelete();
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(
        getErrorMessage(err, "Impossible de réaffecter les éléments liés et supprimer ce service."),
      );
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Services</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des services d&apos;exploitation et de leurs fuseaux horaires.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau service</span>
        </button>
      </div>

      {/* Barre de recherche */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="relative max-w-md">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => handleSearchChange(event.target.value)}
            placeholder="Rechercher par code ou nom..."
            aria-label="Rechercher un service"
            className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          />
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
                  Fuseau horaire
                </th>
                <th scope="col" className="px-4 py-3 text-left font-semibold text-slate-700">
                  Adresse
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
                      <span>Chargement des services...</span>
                    </span>
                  </td>
                </tr>
              ) : services.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                    Aucun service trouvé.
                  </td>
                </tr>
              ) : (
                services.map((service) => (
                  <tr key={service.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {service.code}
                    </td>
                    <td className="px-4 py-3 text-slate-900 whitespace-nowrap">{service.nom}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {service.fuseau_horaire}
                    </td>
                    <td className="px-4 py-3 text-slate-600 max-w-xs truncate">
                      {service.adresse ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEditModal(service)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Modifier</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteDialog(service)}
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
        title={editingService ? "Modifier le service" : "Nouveau service"}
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
            <label htmlFor="service-code" className="block text-sm font-medium text-slate-700">
              Code <span className="text-red-600">*</span>
            </label>
            <input
              id="service-code"
              type="text"
              required
              maxLength={10}
              value={form.code}
              onChange={(event) => setForm((prev) => ({ ...prev, code: event.target.value }))}
              placeholder="Ex. NOU"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="service-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="service-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder="Ex. Centrale de Nouméa"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="service-fuseau" className="block text-sm font-medium text-slate-700">
              Fuseau horaire <span className="text-red-600">*</span>
            </label>
            <input
              id="service-fuseau"
              type="text"
              required
              list="service-fuseau-suggestions"
              value={form.fuseau_horaire}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, fuseau_horaire: event.target.value }))
              }
              placeholder="Pacific/Noumea"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
            <datalist id="service-fuseau-suggestions">
              {TIMEZONE_SUGGESTIONS.map((tz) => (
                <option key={tz} value={tz} />
              ))}
            </datalist>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="service-adresse" className="block text-sm font-medium text-slate-700">
              Adresse
            </label>
            <textarea
              id="service-adresse"
              rows={3}
              value={form.adresse}
              onChange={(event) => setForm((prev) => ({ ...prev, adresse: event.target.value }))}
              placeholder="Adresse postale (optionnel)"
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
              <span>{editingService ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingService !== null}
        title="Supprimer le service"
        message={
          deletingService
            ? `Voulez-vous vraiment supprimer le service « ${deletingService.nom} » (${deletingService.code}) ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        reassignOptions={reassignOptions}
        reassignLabel="Réaffecter les éléments liés vers un autre service"
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
        onDetachAndDelete={handleDetachAndDelete}
      />
    </div>
  );
}
