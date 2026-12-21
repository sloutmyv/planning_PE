import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ColorPickerField from "../../components/admin/ColorPickerField";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createDepartement,
  deleteDepartement,
  listDepartements,
  listSites,
  updateDepartement,
  type Departement,
  type DepartementPayload,
  type Site,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

interface DepartementFormState {
  code: string;
  nom: string;
  site_id: string;
  couleur: string | null;
  date_cloture: string;
}

const INITIAL_FORM_STATE: DepartementFormState = {
  code: "",
  nom: "",
  site_id: "",
  couleur: null,
  date_cloture: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function DepartementsPage() {
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [siteFilter, setSiteFilter] = useState<string>("");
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
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadSites() {
      try {
        const response = await listSites({ page: 1, page_size: 200 });
        if (active) {
          setSites(response.items);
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

  const fetchDepartements = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listDepartements({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        site_id: siteFilter ? Number(siteFilter) : undefined,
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
  }, [page, search, siteFilter, includeClosed]);

  useEffect(() => {
    void fetchDepartements();
  }, [fetchDepartements]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleSiteFilterChange = (value: string) => {
    setSiteFilter(value);
    setPage(1);
  };

  const handleIncludeClosedChange = (checked: boolean) => {
    setIncludeClosed(checked);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingDepartement(null);
    setForm({
      ...INITIAL_FORM_STATE,
      site_id: siteFilter || "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (departement: Departement) => {
    setEditingDepartement(departement);
    setForm({
      code: departement.code,
      nom: departement.nom,
      site_id: String(departement.site_id),
      couleur: departement.couleur,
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
    const siteId = Number(form.site_id);

    if (!trimmedCode || !trimmedNom || !form.site_id || Number.isNaN(siteId)) {
      setFormError("Veuillez renseigner le code, le nom et le site.");
      return;
    }

    const payload: DepartementPayload = {
      code: trimmedCode,
      nom: trimmedNom,
      site_id: siteId,
      couleur: form.couleur && form.couleur.trim() !== "" ? form.couleur.trim() : null,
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
      await fetchDepartements();
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (departement: Departement) => {
    setDeletingDepartement(departement);
    setDeleteError(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingDepartement(null);
    setDeleteError(null);
  };

  const handleConfirmDelete = async () => {
    if (!deletingDepartement) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deleteDepartement(deletingDepartement.id);
      setDeletingDepartement(null);
      if (departements.length === 1 && page > 1) {
        setPage(page - 1);
      } else {
        await fetchDepartements();
      }
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce département."));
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
            Gestion des départements rattachés aux sites d&apos;exploitation.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau département</span>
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
              placeholder="Rechercher par code ou nom..."
              aria-label="Rechercher un département"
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
                  Site
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Couleur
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
                      {dept.site_nom ?? `Site #${dept.site_id}`}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {dept.couleur ? (
                        <span className="inline-flex items-center gap-2 text-slate-700">
                          <span
                            className="inline-block h-4 w-4 rounded-full border border-slate-300 shrink-0"
                            style={{ backgroundColor: dept.couleur }}
                            aria-hidden="true"
                          />
                          <span className="font-mono text-xs">{dept.couleur}</span>
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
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
            <label htmlFor="dept-site" className="block text-sm font-medium text-slate-700">
              Site <span className="text-red-600">*</span>
            </label>
            <select
              id="dept-site"
              required
              value={form.site_id}
              onChange={(event) => setForm((prev) => ({ ...prev, site_id: event.target.value }))}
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

          <ColorPickerField
            id="dept-couleur"
            label="Couleur"
            value={form.couleur}
            onChange={(value) => setForm((prev) => ({ ...prev, couleur: value }))}
          />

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
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
      />
    </div>
  );
}
