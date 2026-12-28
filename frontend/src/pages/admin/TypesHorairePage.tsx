import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Plus, Search } from "lucide-react";
import { DeleteIconButton, EditIconButton } from "../../components/admin/ActionIconButtons";
import ColorPickerField from "../../components/admin/ColorPickerField";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createTypeHoraire,
  deleteTypeHoraire,
  extractDeletionBlockContext,
  listTypesHoraire,
  updateTypeHoraire,
  type DeletionBlockContext,
  type ShiftType,
  type ShiftTypeCategorie,
  type ShiftTypePayload,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;
const DEFAULT_COLOR = "#3B82F6";
const HEX_COLOR_REGEX = /^#[0-9A-Fa-f]{6}$/;

type RoulementFilter = "all" | "true" | "false";
type CategorieFilter = "all" | ShiftTypeCategorie;

interface TypeHoraireFormState {
  code: string;
  nom: string;
  couleur: string | null;
  utilisable_dans_roulement: boolean;
  categorie: ShiftTypeCategorie;
}

const INITIAL_FORM_STATE: TypeHoraireFormState = {
  code: "",
  nom: "",
  couleur: DEFAULT_COLOR,
  utilisable_dans_roulement: true,
  categorie: "travail",
};

function resolveShiftTypeCategorie(shiftType: {
  categorie?: ShiftTypeCategorie;
  est_heure_repos?: boolean;
}): ShiftTypeCategorie {
  return shiftType.categorie ?? (shiftType.est_heure_repos ? "repos" : "travail");
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function TypesHorairePage() {
  const [typesHoraire, setTypesHoraire] = useState<ShiftType[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [roulementFilter, setRoulementFilter] = useState<RoulementFilter>("all");
  const [categorieFilter, setCategorieFilter] = useState<CategorieFilter>("all");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingType, setEditingType] = useState<ShiftType | null>(null);
  const [form, setForm] = useState<TypeHoraireFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingType, setDeletingType] = useState<ShiftType | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [blockedContext, setBlockedContext] = useState<DeletionBlockContext | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const fetchTypesHoraire = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const utilisableDansRoulement =
        roulementFilter === "all" ? undefined : roulementFilter === "true";

      const response = await listTypesHoraire({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        utilisable_dans_roulement: utilisableDansRoulement,
        categorie: categorieFilter === "all" ? undefined : categorieFilter,
      });
      setTypesHoraire(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des types horaire."));
    } finally {
      setLoading(false);
    }
  }, [page, search, roulementFilter, categorieFilter]);

  useEffect(() => {
    void fetchTypesHoraire();
  }, [fetchTypesHoraire]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleRoulementFilterChange = (value: RoulementFilter) => {
    setRoulementFilter(value);
    setPage(1);
  };

  const handleCategorieFilterChange = (value: CategorieFilter) => {
    setCategorieFilter(value);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingType(null);
    setForm(INITIAL_FORM_STATE);
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (shiftType: ShiftType) => {
    setEditingType(shiftType);
    setForm({
      code: shiftType.code,
      nom: shiftType.nom,
      couleur: shiftType.couleur,
      utilisable_dans_roulement: shiftType.utilisable_dans_roulement,
      categorie: resolveShiftTypeCategorie(shiftType),
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingType(null);
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedCode = form.code.trim();
    const trimmedNom = form.nom.trim();
    const trimmedColor = form.couleur ? form.couleur.trim() : "";

    if (!trimmedCode || !trimmedNom) {
      setFormError("Veuillez renseigner le code et le nom.");
      return;
    }

    if (!HEX_COLOR_REGEX.test(trimmedColor)) {
      setFormError("Veuillez renseigner une couleur hexadécimale valide (#RRGGBB).");
      return;
    }

    const payload: ShiftTypePayload = {
      code: trimmedCode,
      nom: trimmedNom,
      couleur: trimmedColor.toUpperCase(),
      utilisable_dans_roulement: form.utilisable_dans_roulement,
      categorie: form.categorie,
      est_heure_repos: form.categorie === "repos",
    };

    setIsSubmitting(true);
    try {
      if (editingType) {
        await updateTypeHoraire(editingType.id, payload);
      } else {
        await createTypeHoraire(payload);
      }
      setIsModalOpen(false);
      setEditingType(null);
      await fetchTypesHoraire();
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (shiftType: ShiftType) => {
    setDeletingType(shiftType);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingType(null);
    setDeleteError(null);
    setBlockedContext(null);
  };

  const handleConfirmDelete = async () => {
    if (!deletingType) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    setBlockedContext(null);
    try {
      await deleteTypeHoraire(deletingType.id);
      setDeletingType(null);
      setBlockedContext(null);
      if (typesHoraire.length === 1 && page > 1) {
        setPage(page - 1);
      } else {
        await fetchTypesHoraire();
      }
    } catch (err) {
      const ctx = extractDeletionBlockContext(err);
      if (ctx) {
        setBlockedContext(ctx);
      }
      setDeleteError(getErrorMessage(err, "Impossible de supprimer ce type horaire."));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Types horaire</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des types de quarts et codes horaires utilisés dans les plans et roulements.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouveau type horaire</span>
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
              aria-label="Rechercher un type horaire"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <select
            value={roulementFilter}
            onChange={(event) => handleRoulementFilterChange(event.target.value as RoulementFilter)}
            aria-label="Filtrer par roulement"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="all">Tous</option>
            <option value="true">Utilisable en roulement</option>
            <option value="false">Non utilisable</option>
          </select>

          <select
            value={categorieFilter}
            onChange={(event) => handleCategorieFilterChange(event.target.value as CategorieFilter)}
            aria-label="Filtrer par catégorie"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="all">Toutes les catégories</option>
            <option value="travail">Travail</option>
            <option value="repos">Repos</option>
            <option value="astreinte">Astreinte</option>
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
                  Couleur
                </th>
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
                  Roulement
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Catégorie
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
                      <span>Chargement des types horaire...</span>
                    </span>
                  </td>
                </tr>
              ) : typesHoraire.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    Aucun type horaire trouvé.
                  </td>
                </tr>
              ) : (
                typesHoraire.map((shiftType) => (
                  <tr key={shiftType.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="inline-flex items-center gap-2 text-slate-700">
                        <span
                          className="inline-block h-4 w-4 rounded-full border border-slate-300 shrink-0"
                          style={{ backgroundColor: shiftType.couleur }}
                          aria-hidden="true"
                        />
                        <span className="font-mono text-xs">{shiftType.couleur}</span>
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {shiftType.code}
                    </td>
                    <td className="px-4 py-3 text-slate-900 whitespace-nowrap">{shiftType.nom}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {shiftType.utilisable_dans_roulement ? (
                        <span className="inline-flex items-center rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                          Oui
                        </span>
                      ) : (
                        <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-inset ring-slate-500/10">
                          Non
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {(() => {
                        const cat = resolveShiftTypeCategorie(shiftType);
                        if (cat === "astreinte") {
                          return (
                            <span className="inline-flex items-center rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20">
                              Astreinte
                            </span>
                          );
                        }
                        if (cat === "repos") {
                          return (
                            <span className="inline-flex items-center rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                              Repos
                            </span>
                          );
                        }
                        return (
                          <span className="inline-flex items-center rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700 ring-1 ring-inset ring-blue-600/20">
                            Travail
                          </span>
                        );
                      })()}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <EditIconButton onClick={() => openEditModal(shiftType)} />
                        <DeleteIconButton onClick={() => openDeleteDialog(shiftType)} />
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
        title={editingType ? "Modifier le type horaire" : "Nouveau type horaire"}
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
            <label htmlFor="type-code" className="block text-sm font-medium text-slate-700">
              Code <span className="text-red-600">*</span>
            </label>
            <input
              id="type-code"
              type="text"
              required
              maxLength={20}
              value={form.code}
              onChange={(event) => setForm((prev) => ({ ...prev, code: event.target.value }))}
              placeholder="Ex. QJ"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="type-nom" className="block text-sm font-medium text-slate-700">
              Nom <span className="text-red-600">*</span>
            </label>
            <input
              id="type-nom"
              type="text"
              required
              maxLength={100}
              value={form.nom}
              onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
              placeholder="Ex. Quart de jour"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <ColorPickerField
            id="type-couleur"
            label="Couleur *"
            value={form.couleur}
            onChange={(value) => setForm((prev) => ({ ...prev, couleur: value }))}
          />

          <div className="space-y-2.5">
            <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={form.utilisable_dans_roulement}
                onChange={(event) =>
                  setForm((prev) => ({
                    ...prev,
                    utilisable_dans_roulement: event.target.checked,
                  }))
                }
                className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
              />
              <span>Utilisable dans roulement</span>
            </label>

            <div className="space-y-1.5">
              <label htmlFor="type-categorie" className="block text-sm font-medium text-slate-700">
                Catégorie
              </label>
              <select
                id="type-categorie"
                value={form.categorie}
                onChange={(event) =>
                  setForm((prev) => ({
                    ...prev,
                    categorie: event.target.value as ShiftTypeCategorie,
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="travail">Travail</option>
                <option value="repos">Repos</option>
                <option value="astreinte">Astreinte</option>
              </select>
              <p className="text-xs text-slate-500">
                {form.categorie === "astreinte"
                  ? "Comptabilisé séparément dans la catégorie Astreinte (non inclus dans les heures travaillées ni les repos)."
                  : form.categorie === "repos"
                    ? "Non comptabilisé dans les heures travaillées (calcul des heures supplémentaires)."
                    : "Comptabilisé dans les heures travaillées effectives."}
              </p>
            </div>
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
              <span>{editingType ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingType !== null}
        title="Supprimer le type horaire"
        message={
          deletingType
            ? `Voulez-vous vraiment supprimer le type horaire « ${deletingType.nom} » (${deletingType.code}) ?`
            : ""
        }
        confirmLabel="Supprimer"
        isLoading={isDeleting}
        error={deleteError}
        blockedContext={blockedContext}
        blockedHint={{
          label: "Voir les plans journaliers",
          to: "/admin/plans-journalier",
        }}
        onConfirm={handleConfirmDelete}
        onCancel={closeDeleteDialog}
      />
    </div>
  );
}
