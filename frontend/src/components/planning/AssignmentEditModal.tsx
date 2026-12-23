import { useEffect, useId, useState, type FormEvent } from "react";
import { AlertTriangle, Loader2, Trash2 } from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import {
  checkAssignmentConflicts,
  createAssignment,
  deleteAssignment,
  updateAssignment,
  type AssignmentConflict,
  type AssignmentOut,
  type AssignmentStatut,
  type DemiJournee,
  type PlanningCellAssignment,
  type PlanningGridRow,
  type PlanningMetaShiftType,
} from "../../lib/planningApi";

export interface AssignmentEditModalProps {
  isOpen: boolean;
  row: PlanningGridRow | null;
  date: string | null;
  demiJournee: DemiJournee | null;
  assignment: PlanningCellAssignment | null;
  existingCellAssignments?: PlanningCellAssignment[];
  shiftTypes: PlanningMetaShiftType[];
  onClose: () => void;
  onSaved: (row: PlanningGridRow, saved: AssignmentOut) => void;
  onDeleted: (
    row: PlanningGridRow,
    date: string,
    demiJournee: DemiJournee,
    deletedId: number,
  ) => void;
}

const STATUT_LABELS: Record<AssignmentStatut, string> = {
  planifie: "Planifié",
  confirme: "Confirmé",
  realise: "Réalisé",
  annule: "Annulé",
  absent: "Absent",
};

function defaultTimesForSlot(demiJournee: DemiJournee): { start: string; end: string } {
  if (demiJournee === "19-07") {
    return { start: "19:00", end: "07:00" };
  }
  return { start: "07:00", end: "19:00" };
}

function smartTimesForOccupiedSlot(
  demiJournee: DemiJournee,
  existing: PlanningCellAssignment[],
): { start: string; end: string } {
  const defaults = defaultTimesForSlot(demiJournee);
  if (existing.length === 0) return defaults;

  if (demiJournee === "07-19") {
    const endsBefore = existing
      .map((a) => (a.heure_fin ? a.heure_fin.slice(0, 5) : "19:00"))
      .filter((t) => t > "07:00" && t < "19:00");
    if (endsBefore.length > 0) {
      endsBefore.sort();
      return { start: endsBefore[endsBefore.length - 1], end: "19:00" };
    }
    return { start: "12:00", end: "19:00" };
  }

  // 19-07
  const endsBefore = existing
    .map((a) => (a.heure_fin ? a.heure_fin.slice(0, 5) : "07:00"))
    .filter((t) => t !== "07:00" && t !== "19:00");
  if (endsBefore.length > 0) {
    return { start: endsBefore[endsBefore.length - 1], end: "07:00" };
  }
  return { start: "01:00", end: "07:00" };
}

function formatIsoDateFrLong(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    return iso;
  }
  const parsed = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

function extractConflictsFromApiError(error: ApiError): AssignmentConflict[] {
  const rawConflicts = error.context?.conflicts;
  if (Array.isArray(rawConflicts) && rawConflicts.length > 0) {
    const normalized: AssignmentConflict[] = [];
    for (const item of rawConflicts) {
      if (item && typeof item === "object") {
        const record = item as Record<string, unknown>;
        const code = typeof record.code === "string" ? record.code : error.code;
        const detail = typeof record.detail === "string" ? record.detail : error.message;
        const context =
          record.context && typeof record.context === "object" && !Array.isArray(record.context)
            ? (record.context as Record<string, unknown>)
            : {};
        normalized.push({ code, detail, context });
      }
    }
    if (normalized.length > 0) {
      return normalized;
    }
  }

  return [
    {
      code: error.code,
      detail: error.message,
      context: error.context ?? {},
    },
  ];
}

export default function AssignmentEditModal({
  isOpen,
  row,
  date,
  demiJournee,
  assignment,
  existingCellAssignments = [],
  shiftTypes,
  onClose,
  onSaved,
  onDeleted,
}: AssignmentEditModalProps) {
  const typeHoraireFieldId = useId();
  const heureDebutFieldId = useId();
  const heureFinFieldId = useId();
  const overrideCheckboxId = useId();
  const overrideReasonFieldId = useId();

  const [typeHoraireId, setTypeHoraireId] = useState<string>("");
  const [heureDebut, setHeureDebut] = useState<string>("07:00");
  const [heureFin, setHeureFin] = useState<string>("19:00");
  const [conflicts, setConflicts] = useState<AssignmentConflict[]>([]);
  const [isCheckingConflicts, setIsCheckingConflicts] = useState(false);
  const [override, setOverride] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  const rowUserId = row?.user_id ?? null;
  const rowEquipeId = row?.equipe_id ?? null;
  const rowCanEdit = row?.can_edit ?? false;
  const assignmentId = assignment?.id ?? null;
  const effectiveStatut: AssignmentStatut = assignment?.statut ?? "planifie";

  useEffect(() => {
    if (!isOpen || !row || !date || !demiJournee) {
      return;
    }

    const defaults =
      !assignment && existingCellAssignments.length > 0
        ? smartTimesForOccupiedSlot(demiJournee, existingCellAssignments)
        : defaultTimesForSlot(demiJournee);
    setTypeHoraireId(assignment ? String(assignment.type_horaire_id) : "");
    setHeureDebut(assignment?.heure_debut ?? defaults.start);
    setHeureFin(assignment?.heure_fin ?? defaults.end);
    setConflicts([]);
    setIsCheckingConflicts(false);
    setOverride(false);
    setOverrideReason(assignment?.override_reason ?? "");
    setErrorMessage(null);
    setIsSubmitting(false);
    setIsDeleting(false);
    // Reset uniquement lors de l'ouverture ou du changement de cellule cible
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, rowUserId, rowEquipeId, date, demiJournee, assignmentId]);

  useEffect(() => {
    if (!isOpen || !rowCanEdit || rowUserId === null || !date || !demiJournee || !typeHoraireId) {
      setConflicts([]);
      return;
    }

    const parsedTypeId = Number(typeHoraireId);
    if (!Number.isInteger(parsedTypeId) || parsedTypeId <= 0) {
      setConflicts([]);
      return;
    }

    let active = true;
    setIsCheckingConflicts(true);

    void checkAssignmentConflicts({
      user_id: rowUserId,
      date,
      demi_journee: demiJournee,
      type_horaire_id: parsedTypeId,
      statut: effectiveStatut,
      heure_debut: heureDebut || null,
      heure_fin: heureFin || null,
      assignment_id: assignmentId,
      replace_mode: "auto",
    })
      .then((result) => {
        if (!active) return;
        setConflicts(result.has_conflicts ? result.conflicts : []);
      })
      .catch(() => {
        if (!active) return;
      })
      .finally(() => {
        if (active) {
          setIsCheckingConflicts(false);
        }
      });

    return () => {
      active = false;
    };
  }, [
    isOpen,
    rowCanEdit,
    rowUserId,
    date,
    demiJournee,
    assignmentId,
    typeHoraireId,
    effectiveStatut,
    heureDebut,
    heureFin,
  ]);

  if (!row || !date || !demiJournee) {
    return null;
  }

  const fullName = `${row.prenom} ${row.nom}`;
  const formattedDate = formatIsoDateFrLong(date);
  const selectedShiftType =
    shiftTypes.find((st) => String(st.id) === typeHoraireId) ?? null;

  const hasConflicts = conflicts.length > 0;
  const trimmedReason = overrideReason.trim();
  const isBlockedByConflict = hasConflicts && (!override || trimmedReason.length === 0);
  const isSaveDisabled =
    isSubmitting || isDeleting || typeHoraireId === "" || isBlockedByConflict;

  const modalTitle = row.can_edit
    ? assignment
      ? "Modifier le créneau"
      : "Créer un créneau"
    : "Détail du créneau";

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!row.can_edit || isSaveDisabled) {
      return;
    }

    const parsedTypeId = Number(typeHoraireId);
    if (!Number.isInteger(parsedTypeId) || parsedTypeId <= 0) {
      setErrorMessage("Veuillez sélectionner un type d'horaire.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);

    try {
      let saved: AssignmentOut;
      if (assignment) {
        saved = await updateAssignment(assignment.id, {
          type_horaire_id: parsedTypeId,
          statut: assignment.statut,
          heure_debut: heureDebut || null,
          heure_fin: heureFin || null,
          override: hasConflicts ? override : undefined,
          override_reason: hasConflicts && override ? trimmedReason : undefined,
        });
      } else {
        saved = await createAssignment({
          user_id: row.user_id,
          date,
          demi_journee: demiJournee,
          type_horaire_id: parsedTypeId,
          equipe_id: row.equipe_id,
          poste_id: row.poste_id,
          heure_debut: heureDebut || null,
          heure_fin: heureFin || null,
          statut: "planifie",
          replace_existing: false,
          override: hasConflicts ? override : undefined,
          override_reason: hasConflicts && override ? trimmedReason : undefined,
        });
      }

      onSaved(row, saved);
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflicts(extractConflictsFromApiError(err));
        setErrorMessage(null);
      } else if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Impossible d'enregistrer le créneau. Veuillez réessayer.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!row.can_edit || !assignment || isSubmitting || isDeleting) {
      return;
    }

    setErrorMessage(null);
    setIsDeleting(true);

    try {
      await deleteAssignment(assignment.id);
      onDeleted(row, date, demiJournee, assignment.id);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Impossible de supprimer le créneau. Veuillez réessayer.");
      }
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={modalTitle} size="md">
      {!row.can_edit ? (
        <div className="space-y-5">
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
            <p className="font-semibold text-slate-900">{fullName}</p>
            <p className="text-xs text-slate-500">
              {row.matricule} · {row.poste_nom ?? "Poste non défini"} ·{" "}
              {row.equipe_nom ?? "Équipe non définie"}
            </p>
          </div>

          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-xs font-medium text-slate-500">Date</dt>
              <dd className="mt-1 font-medium text-slate-900 capitalize">{formattedDate}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-slate-500">Demi-journée</dt>
              <dd className="mt-1 font-medium text-slate-900">{demiJournee}</dd>
            </div>

            {assignment ? (
              <>
                <div className="sm:col-span-2">
                  <dt className="text-xs font-medium text-slate-500">Type d&apos;horaire</dt>
                  <dd className="mt-1 flex items-center gap-2 font-medium text-slate-900">
                    <span
                      aria-hidden="true"
                      className="inline-block h-3.5 w-3.5 rounded-full border border-black/15 shrink-0"
                      style={{ backgroundColor: assignment.type_horaire_couleur }}
                    />
                    <span>
                      {assignment.type_horaire_code} — {assignment.type_horaire_nom}
                    </span>
                  </dd>
                </div>

                <div>
                  <dt className="text-xs font-medium text-slate-500">Horaires</dt>
                  <dd className="mt-1 font-medium text-slate-900">
                    {assignment.heure_debut ?? "—"} – {assignment.heure_fin ?? "—"}
                  </dd>
                </div>

                <div>
                  <dt className="text-xs font-medium text-slate-500">Statut</dt>
                  <dd className="mt-1 font-medium text-slate-900">
                    {STATUT_LABELS[assignment.statut]}
                  </dd>
                </div>

                {assignment.is_manual && (
                  <div className="sm:col-span-2 space-y-2">
                    <span className="inline-flex items-center rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                      Modification manuelle
                    </span>
                    {assignment.override_reason && (
                      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                        <p className="text-xs font-medium text-slate-500">Justification</p>
                        <p className="mt-0.5 text-sm text-slate-800">
                          {assignment.override_reason}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div className="sm:col-span-2">
                <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-600">
                  Aucun créneau affecté sur cette demi-journée.
                </p>
              </div>
            )}
          </dl>

          <div className="flex items-center justify-end border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="inline-flex h-10 items-center justify-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600"
            >
              Fermer
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
            <p className="font-semibold text-slate-900">{fullName}</p>
            <p className="text-xs text-slate-600 capitalize">
              {formattedDate} · {demiJournee}
            </p>
            <p className="text-xs text-slate-500">
              {row.poste_nom ?? "Poste non défini"} · {row.equipe_nom ?? "Équipe non définie"}
            </p>
          </div>

          {!assignment && existingCellAssignments.length > 0 && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
              Créneau(x) déjà présent(s) :{" "}
              {existingCellAssignments
                .map((item) => {
                  const range =
                    item.heure_debut && item.heure_fin
                      ? ` ${item.heure_debut.slice(0, 5)}–${item.heure_fin.slice(0, 5)}`
                      : "";
                  return `${item.type_horaire_code}${range}`;
                })
                .join(", ")}
              . Le créneau existant sera automatiquement ajusté si nécessaire.
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor={typeHoraireFieldId}
              className="block text-sm font-medium text-slate-700"
            >
              Type d&apos;horaire
            </label>
            <div className="flex items-center gap-2.5">
              <span
                aria-hidden="true"
                className="h-5 w-5 shrink-0 rounded-full border border-black/15"
                style={{
                  backgroundColor: selectedShiftType?.couleur ?? "#e2e8f0",
                }}
              />
              <select
                id={typeHoraireFieldId}
                value={typeHoraireId}
                onChange={(event) => setTypeHoraireId(event.target.value)}
                required
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Sélectionner un type d&apos;horaire…</option>
                {shiftTypes.map((st) => (
                  <option key={st.id} value={String(st.id)}>
                    {st.code} — {st.nom}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label
                htmlFor={heureDebutFieldId}
                className="block text-sm font-medium text-slate-700"
              >
                Heure début
              </label>
              <input
                id={heureDebutFieldId}
                type="time"
                value={heureDebut}
                onChange={(event) => setHeureDebut(event.target.value)}
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor={heureFinFieldId}
                className="block text-sm font-medium text-slate-700"
              >
                Heure fin
              </label>
              <input
                id={heureFinFieldId}
                type="time"
                value={heureFin}
                onChange={(event) => setHeureFin(event.target.value)}
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          {isCheckingConflicts && (
            <div className="flex items-center gap-2 text-xs text-slate-500" role="status">
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              <span>Vérification des conflits…</span>
            </div>
          )}

          {hasConflicts && (
            <div
              role="alert"
              className="space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-sm text-amber-950"
            >
              <div className="flex items-start gap-2">
                <AlertTriangle
                  className="mt-0.5 h-4 w-4 shrink-0 text-amber-600"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="font-semibold text-amber-900">Conflit détecté</p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-amber-900">
                    {conflicts.map((conflict, index) => (
                      <li key={`${conflict.code}-${index}`}>{conflict.detail}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <label
                htmlFor={overrideCheckboxId}
                className="flex items-center gap-2 text-sm font-medium text-amber-950 cursor-pointer"
              >
                <input
                  id={overrideCheckboxId}
                  type="checkbox"
                  checked={override}
                  onChange={(event) => setOverride(event.target.checked)}
                  className="h-4 w-4 rounded border-amber-400 text-amber-600 focus:ring-amber-600"
                />
                <span>Forcer l&apos;affectation</span>
              </label>

              {override && (
                <div className="space-y-1.5">
                  <label
                    htmlFor={overrideReasonFieldId}
                    className="block text-xs font-medium text-amber-950"
                  >
                    Justification <span className="text-red-600">*</span>
                  </label>
                  <textarea
                    id={overrideReasonFieldId}
                    value={overrideReason}
                    onChange={(event) => setOverrideReason(event.target.value)}
                    required
                    rows={2}
                    placeholder="Motif obligatoire du forçage…"
                    className="w-full rounded-md border border-amber-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-amber-600 focus:outline-none focus:ring-2 focus:ring-amber-600/20"
                  />
                </div>
              )}
            </div>
          )}

          {errorMessage && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
            >
              {errorMessage}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-4">
            <div>
              {assignment && (
                <button
                  type="button"
                  onClick={handleDelete}
                  disabled={isSubmitting || isDeleting}
                  className="inline-flex h-10 items-center gap-1.5 rounded-md border border-red-200 bg-white px-3 text-sm font-medium text-red-700 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-600 disabled:opacity-50"
                >
                  {isDeleting ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>Supprimer le créneau</span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting || isDeleting}
                className="inline-flex h-10 items-center justify-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-50"
              >
                Annuler
              </button>
              <button
                type="submit"
                disabled={isSaveDisabled}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-md bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-50"
              >
                {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                <span>Enregistrer</span>
              </button>
            </div>
          </div>
        </form>
      )}
    </Modal>
  );
}
