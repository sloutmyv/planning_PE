import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import ColorPickerField from "../../components/admin/ColorPickerField";
import ConfirmDialog from "../../components/admin/ConfirmDialog";
import Modal from "../../components/admin/Modal";
import Pagination from "../../components/admin/Pagination";
import {
  createEquipe,
  deleteEquipe,
  listDepartements,
  listEquipes,
  listTeamManagers,
  updateEquipe,
  type Departement,
  type ManagerOption,
  type Team,
  type TeamPayload,
} from "../../lib/adminApi";
import { ApiError } from "../../lib/api";

const PAGE_SIZE = 20;

interface TeamFormState {
  code: string;
  nom: string;
  description: string;
  departement_id: string;
  manager_id: string;
  effectif_cible: string;
  couleur: string | null;
  date_cloture: string;
}

const INITIAL_FORM_STATE: TeamFormState = {
  code: "",
  nom: "",
  description: "",
  departement_id: "",
  manager_id: "",
  effectif_cible: "",
  couleur: null,
  date_cloture: "",
};

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return fallback;
}

export default function EquipesPage() {
  const [equipes, setEquipes] = useState<Team[]>([]);
  const [departements, setDepartements] = useState<Departement[]>([]);
  const [managers, setManagers] = useState<ManagerOption[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);

  const [search, setSearch] = useState("");
  const [departementFilter, setDepartementFilter] = useState<string>("");
  const [includeClosed, setIncludeClosed] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingTeam, setEditingTeam] = useState<Team | null>(null);
  const [form, setForm] = useState<TeamFormState>(INITIAL_FORM_STATE);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [deletingTeam, setDeletingTeam] = useState<Team | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadReferences() {
      try {
        const [deptResponse, managerList] = await Promise.all([
          listDepartements({ page: 1, page_size: 200 }),
          listTeamManagers(),
        ]);
        if (active) {
          setDepartements(deptResponse.items);
          setManagers(managerList);
        }
      } catch {
        // Les erreurs de liste principale sont gérées séparément
      }
    }

    void loadReferences();

    return () => {
      active = false;
    };
  }, []);

  const fetchEquipes = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listEquipes({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        departement_id: departementFilter ? Number(departementFilter) : undefined,
        include_closed: includeClosed,
      });
      setEquipes(response.items);
      setTotal(response.total);
      setPages(Math.max(response.pages, 1));
    } catch (err) {
      setError(getErrorMessage(err, "Impossible de charger la liste des équipes."));
    } finally {
      setLoading(false);
    }
  }, [page, search, departementFilter, includeClosed]);

  useEffect(() => {
    void fetchEquipes();
  }, [fetchEquipes]);

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handleDepartementFilterChange = (value: string) => {
    setDepartementFilter(value);
    setPage(1);
  };

  const handleIncludeClosedChange = (checked: boolean) => {
    setIncludeClosed(checked);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingTeam(null);
    setForm({
      ...INITIAL_FORM_STATE,
      departement_id: departementFilter || "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const openEditModal = (team: Team) => {
    setEditingTeam(team);
    setForm({
      code: team.code,
      nom: team.nom,
      description: team.description ?? "",
      departement_id: String(team.departement_id),
      manager_id: team.manager_id !== null ? String(team.manager_id) : "",
      effectif_cible: team.effectif_cible !== null ? String(team.effectif_cible) : "",
      couleur: team.couleur,
      date_cloture: team.date_cloture ?? "",
    });
    setFormError(null);
    setIsModalOpen(true);
  };

  const closeModal = () => {
    if (isSubmitting) {
      return;
    }
    setIsModalOpen(false);
    setEditingTeam(null);
    setFormError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const trimmedCode = form.code.trim();
    const trimmedNom = form.nom.trim();
    const departementId = Number(form.departement_id);

    if (!trimmedCode || !trimmedNom || !form.departement_id || Number.isNaN(departementId)) {
      setFormError("Veuillez renseigner le code, le nom et le département.");
      return;
    }

    let managerId: number | null = null;
    if (form.manager_id.trim() !== "") {
      const parsedManagerId = Number(form.manager_id);
      if (Number.isNaN(parsedManagerId)) {
        setFormError("Le manager sélectionné est invalide.");
        return;
      }
      managerId = parsedManagerId;
    }

    let effectifCible: number | null = null;
    if (form.effectif_cible.trim() !== "") {
      const parsedEffectif = Number(form.effectif_cible);
      if (!Number.isInteger(parsedEffectif) || parsedEffectif < 0) {
        setFormError("L'effectif cible doit être un entier positif ou nul.");
        return;
      }
      effectifCible = parsedEffectif;
    }

    const payload: TeamPayload = {
      code: trimmedCode,
      nom: trimmedNom,
      description: form.description.trim() === "" ? null : form.description.trim(),
      departement_id: departementId,
      couleur: form.couleur && form.couleur.trim() !== "" ? form.couleur.trim() : null,
      date_cloture: form.date_cloture.trim() === "" ? null : form.date_cloture.trim(),
      manager_id: managerId,
      effectif_cible: effectifCible,
    };

    setIsSubmitting(true);
    try {
      if (editingTeam) {
        await updateEquipe(editingTeam.id, payload);
      } else {
        await createEquipe(payload);
      }
      setIsModalOpen(false);
      setEditingTeam(null);
      await fetchEquipes();
    } catch (err) {
      setFormError(getErrorMessage(err, "Une erreur est survenue lors de l'enregistrement."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDeleteDialog = (team: Team) => {
    setDeletingTeam(team);
    setDeleteError(null);
  };

  const closeDeleteDialog = () => {
    if (isDeleting) {
      return;
    }
    setDeletingTeam(null);
    setDeleteError(null);
  };

  const handleConfirmDelete = async () => {
    if (!deletingTeam) {
      return;
    }
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deleteEquipe(deletingTeam.id);
      setDeletingTeam(null);
      if (equipes.length === 1 && page > 1) {
        setPage(page - 1);
      } else {
        await fetchEquipes();
      }
    } catch (err) {
      setDeleteError(getErrorMessage(err, "Impossible de supprimer cette équipe."));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Équipes</h1>
          <p className="mt-1 text-sm text-slate-600">
            Gestion des équipes rattachées aux départements d&apos;exploitation.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 transition-colors"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Nouvelle équipe</span>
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
              aria-label="Rechercher une équipe"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <select
            value={departementFilter}
            onChange={(event) => handleDepartementFilterChange(event.target.value)}
            aria-label="Filtrer par département"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Tous les départements</option>
            {departements.map((dept) => (
              <option key={dept.id} value={dept.id}>
                {dept.nom} ({dept.code})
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
            <span>Inclure clôturées</span>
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
                  Département
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Manager
                </th>
                <th
                  scope="col"
                  className="px-4 py-3 text-left font-semibold text-slate-700 whitespace-nowrap"
                >
                  Effectif cible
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
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Chargement des équipes...</span>
                    </span>
                  </td>
                </tr>
              ) : equipes.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    Aucune équipe trouvée.
                  </td>
                </tr>
              ) : (
                equipes.map((team) => (
                  <tr key={team.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-900 whitespace-nowrap">
                      {team.code}
                    </td>
                    <td className="px-4 py-3 text-slate-900 whitespace-nowrap">{team.nom}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.departement_nom ?? `Département #${team.departement_id}`}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.manager_nom ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.effectif_cible !== null ? team.effectif_cible : "—"}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {team.couleur ? (
                        <span className="inline-flex items-center gap-2 text-slate-700">
                          <span
                            className="inline-block h-4 w-4 rounded-full border border-slate-300 shrink-0"
                            style={{ backgroundColor: team.couleur }}
                            aria-hidden="true"
                          />
                          <span className="font-mono text-xs">{team.couleur}</span>
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {team.date_cloture ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEditModal(team)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Modifier</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteDialog(team)}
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
        title={editingTeam ? "Modifier l'équipe" : "Nouvelle équipe"}
        size="lg"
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-code" className="block text-sm font-medium text-slate-700">
                Code <span className="text-red-600">*</span>
              </label>
              <input
                id="team-code"
                type="text"
                required
                maxLength={20}
                value={form.code}
                onChange={(event) => setForm((prev) => ({ ...prev, code: event.target.value }))}
                placeholder="Ex. EQ-A"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-nom" className="block text-sm font-medium text-slate-700">
                Nom <span className="text-red-600">*</span>
              </label>
              <input
                id="team-nom"
                type="text"
                required
                maxLength={100}
                value={form.nom}
                onChange={(event) => setForm((prev) => ({ ...prev, nom: event.target.value }))}
                placeholder="Ex. Équipe Quart A"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-departement" className="block text-sm font-medium text-slate-700">
                Département <span className="text-red-600">*</span>
              </label>
              <select
                id="team-departement"
                required
                value={form.departement_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, departement_id: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un département...</option>
                {departements.map((dept) => (
                  <option key={dept.id} value={dept.id}>
                    {dept.nom} ({dept.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-manager" className="block text-sm font-medium text-slate-700">
                Manager
              </label>
              <select
                id="team-manager"
                value={form.manager_id}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, manager_id: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">— Aucun manager —</option>
                {managers.map((manager) => (
                  <option key={manager.id} value={manager.id}>
                    {manager.prenom} {manager.nom} ({manager.matricule})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="team-effectif" className="block text-sm font-medium text-slate-700">
                Effectif cible
              </label>
              <input
                id="team-effectif"
                type="number"
                min={0}
                step={1}
                value={form.effectif_cible}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, effectif_cible: event.target.value }))
                }
                placeholder="Ex. 6"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="team-cloture" className="block text-sm font-medium text-slate-700">
                Date de clôture
              </label>
              <input
                id="team-cloture"
                type="date"
                value={form.date_cloture}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, date_cloture: event.target.value }))
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          <ColorPickerField
            id="team-couleur"
            label="Couleur"
            value={form.couleur}
            onChange={(value) => setForm((prev) => ({ ...prev, couleur: value }))}
          />

          <div className="space-y-1.5">
            <label htmlFor="team-description" className="block text-sm font-medium text-slate-700">
              Description
            </label>
            <textarea
              id="team-description"
              rows={3}
              value={form.description}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, description: event.target.value }))
              }
              placeholder="Informations complémentaires sur l'équipe..."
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
              <span>{editingTeam ? "Enregistrer" : "Créer"}</span>
            </button>
          </div>
        </form>
      </Modal>

      {/* Dialog de confirmation de suppression */}
      <ConfirmDialog
        isOpen={deletingTeam !== null}
        title="Supprimer l'équipe"
        message={
          deletingTeam
            ? `Voulez-vous vraiment supprimer l'équipe « ${deletingTeam.nom} » (${deletingTeam.code}) ?`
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
