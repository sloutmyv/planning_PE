import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { Loader2, Trash2 } from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import {
  createAssignment,
  deleteAssignment,
  updateAssignment,
  type AssignmentOut,
  type AssignmentStatut,
  type DemiJournee,
  type PlanningCellAssignment,
  type PlanningGridRow,
  type PlanningMetaPlanJournalier,
  type PlanningMetaShiftType,
} from "../../lib/planningApi";
import {
  assignmentToDateTimeRange,
  computeGroupDateTimeRange,
  formatDurationHours,
} from "./slotGeometry";

type SlotMode = "plan" | "custom";

export interface AssignmentSavedContext {
  originalAssignmentId?: number;
  originalGroupId?: string | null;
  originalCells?: { date: string; demi_journee: DemiJournee }[];
}

export interface AssignmentEditModalProps {
  isOpen: boolean;
  row: PlanningGridRow | null;
  date: string | null;
  demiJournee: DemiJournee | null;
  assignment: PlanningCellAssignment | null;
  existingCellAssignments?: PlanningCellAssignment[];
  groupAssignments?: PlanningCellAssignment[];
  shiftTypes: PlanningMetaShiftType[];
  plansJournalier?: PlanningMetaPlanJournalier[];
  serviceId?: number | null;
  onClose: () => void;
  onSaved: (
    row: PlanningGridRow,
    saved: AssignmentOut,
    context?: AssignmentSavedContext,
  ) => void;
  onDeleted: (
    row: PlanningGridRow,
    date: string,
    demiJournee: DemiJournee,
    deletedId: number,
    deletedGroupId?: string | null,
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

export default function AssignmentEditModal({
  isOpen,
  row,
  date,
  demiJournee,
  assignment,
  existingCellAssignments = [],
  groupAssignments = [],
  shiftTypes,
  plansJournalier = [],
  serviceId = null,
  onClose,
  onSaved,
  onDeleted,
}: AssignmentEditModalProps) {
  const planFieldId = useId();
  const typeHoraireFieldId = useId();
  const dateDebutFieldId = useId();
  const heureDebutFieldId = useId();
  const dateFinFieldId = useId();
  const heureFinFieldId = useId();
  const descriptionFieldId = useId();

  const sortedShiftTypes = useMemo(
    () =>
      [...shiftTypes].sort((a, b) =>
        a.code.localeCompare(b.code, "fr", { sensitivity: "base" }),
      ),
    [shiftTypes],
  );

  const availablePlans =
    serviceId !== null
      ? plansJournalier.filter((p) => p.service_id === serviceId)
      : plansJournalier;
  const effectivePlans = availablePlans.length > 0 ? availablePlans : plansJournalier;

  const isGroupedEdit = groupAssignments.length >= 2;

  const [mode, setMode] = useState<SlotMode>("custom");
  const [planJournalierId, setPlanJournalierId] = useState<string>("");
  const [typeHoraireId, setTypeHoraireId] = useState<string>("");
  const [dateDebut, setDateDebut] = useState<string>("");
  const [heureDebut, setHeureDebut] = useState<string>("07:00");
  const [dateFin, setDateFin] = useState<string>("");
  const [heureFin, setHeureFin] = useState<string>("19:00");
  const [description, setDescription] = useState<string>("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  const rowUserId = row?.user_id ?? null;
  const rowEquipeId = row?.equipe_id ?? null;
  const assignmentId = assignment?.id ?? null;

  useEffect(() => {
    if (!isOpen || !row || !date || !demiJournee) {
      return;
    }

    const initialRange =
      groupAssignments.length >= 2
        ? computeGroupDateTimeRange(groupAssignments)
        : assignment
          ? assignmentToDateTimeRange(
              assignment.date,
              assignment.demi_journee,
              assignment.heure_debut,
              assignment.heure_fin,
            )
          : existingCellAssignments.length > 0
            ? (() => {
                const smart = smartTimesForOccupiedSlot(demiJournee, existingCellAssignments);
                return assignmentToDateTimeRange(date, demiJournee, smart.start, smart.end);
              })()
            : assignmentToDateTimeRange(date, demiJournee, null, null);

    const hasPlan = Boolean(assignment?.plan_journalier_id);
    setMode(hasPlan ? "plan" : "custom");
    setPlanJournalierId(
      assignment?.plan_journalier_id ? String(assignment.plan_journalier_id) : "",
    );
    setTypeHoraireId(assignment ? String(assignment.type_horaire_id) : "");
    setDateDebut(initialRange.dateDebut);
    setHeureDebut(initialRange.heureDebut);
    setDateFin(initialRange.dateFin);
    setHeureFin(initialRange.heureFin);
    setDescription(assignment?.description ?? "");
    setErrorMessage(null);
    setIsSubmitting(false);
    setIsDeleting(false);
    // Reset uniquement lors de l'ouverture ou du changement de cellule cible
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, rowUserId, rowEquipeId, date, demiJournee, assignmentId]);

  if (!row || !date || !demiJournee) {
    return null;
  }

  const fullName = `${row.prenom} ${row.nom}`;
  const formattedDate = formatIsoDateFrLong(date);
  const selectedPlan =
    effectivePlans.find((p) => String(p.id) === planJournalierId) ?? null;
  const selectedShiftType =
    shiftTypes.find((st) => String(st.id) === typeHoraireId) ?? null;

  const isSaveDisabled =
    isSubmitting ||
    isDeleting ||
    !dateDebut ||
    !dateFin ||
    (mode === "plan"
      ? !selectedPlan
      : typeHoraireId === "" || !heureDebut || !heureFin);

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

    if (mode === "plan") {
      if (!selectedPlan) {
        setErrorMessage("Veuillez sélectionner un roulement journalier.");
        return;
      }
      if (dateFin < dateDebut) {
        setErrorMessage("La date de fin doit être postérieure ou égale à la date de début.");
        return;
      }

      setErrorMessage(null);
      setIsSubmitting(true);
      try {
        let saved: AssignmentOut;
        if (assignment) {
          saved = await updateAssignment(assignment.id, {
            type_horaire_id: selectedPlan.type_horaire_id,
            plan_journalier_id: selectedPlan.id,
            apply_to_group: isGroupedEdit ? true : undefined,
            statut: assignment.statut,
            date_debut: dateDebut,
            date_fin: dateFin,
            heure_debut: selectedPlan.heure_debut.slice(0, 5),
            heure_fin: selectedPlan.heure_fin.slice(0, 5),
            description: null,
            check_conflicts: false,
          });
        } else {
          saved = await createAssignment({
            user_id: row.user_id,
            date: dateDebut,
            date_fin: dateFin,
            demi_journee: demiJournee,
            type_horaire_id: selectedPlan.type_horaire_id,
            plan_journalier_id: selectedPlan.id,
            equipe_id: row.equipe_id,
            equipe_poste_id: row.equipe_poste_id ?? null,
            poste_id: row.poste_id,
            heure_debut: selectedPlan.heure_debut.slice(0, 5),
            heure_fin: selectedPlan.heure_fin.slice(0, 5),
            statut: "planifie",
            replace_existing: false,
            check_conflicts: false,
          });
        }
        const savedContext: AssignmentSavedContext | undefined = assignment
          ? {
              originalAssignmentId: assignment.id,
              originalGroupId: isGroupedEdit
                ? (assignment.custom_group_id ?? null)
                : null,
              originalCells: [
                { date, demi_journee: demiJournee },
                ...(isGroupedEdit
                  ? groupAssignments.map((g) => ({
                      date: g.date,
                      demi_journee: g.demi_journee,
                    }))
                  : []),
              ],
            }
          : undefined;
        onSaved(row, saved, savedContext);
        onClose();
      } catch (err) {
        if (err instanceof ApiError) {
          setErrorMessage(err.message);
        } else {
          setErrorMessage("Impossible d'enregistrer le créneau. Veuillez réessayer.");
        }
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    const parsedTypeId = Number(typeHoraireId);
    if (!Number.isInteger(parsedTypeId) || parsedTypeId <= 0) {
      setErrorMessage("Veuillez sélectionner un type d'horaire.");
      return;
    }

    if (`${dateDebut}T${heureDebut}` >= `${dateFin}T${heureFin}`) {
      setErrorMessage(
        "La date et l'heure de fin doivent être strictement postérieures au début.",
      );
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);

    try {
      let saved: AssignmentOut;
      if (assignment) {
        saved = await updateAssignment(assignment.id, {
          type_horaire_id: parsedTypeId,
          plan_journalier_id: null,
          apply_to_group: isGroupedEdit ? true : undefined,
          statut: assignment.statut,
          date_debut: dateDebut,
          date_fin: dateFin,
          heure_debut: heureDebut,
          heure_fin: heureFin,
          description: description.trim() || null,
          check_conflicts: false,
        });
      } else {
        saved = await createAssignment({
          user_id: row.user_id,
          date: dateDebut,
          date_fin: dateFin,
          demi_journee: demiJournee,
          type_horaire_id: parsedTypeId,
          plan_journalier_id: null,
          equipe_id: row.equipe_id,
          equipe_poste_id: row.equipe_poste_id ?? null,
          poste_id: row.poste_id,
          heure_debut: heureDebut,
          heure_fin: heureFin,
          description: description.trim() || null,
          statut: "planifie",
          replace_existing: false,
          check_conflicts: false,
        });
      }

      const savedContext: AssignmentSavedContext | undefined = assignment
        ? {
            originalAssignmentId: assignment.id,
            originalGroupId: isGroupedEdit
              ? (assignment.custom_group_id ?? null)
              : null,
            originalCells: [
              { date, demi_journee: demiJournee },
              ...(isGroupedEdit
                ? groupAssignments.map((g) => ({
                    date: g.date,
                    demi_journee: g.demi_journee,
                  }))
                : []),
            ],
          }
        : undefined;
      onSaved(row, saved, savedContext);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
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
      await deleteAssignment(assignment.id, isGroupedEdit ? { deleteGroup: true } : undefined);
      onDeleted(
        row,
        date,
        demiJournee,
        assignment.id,
        isGroupedEdit ? assignment.custom_group_id : null,
      );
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

                {assignment.description?.trim() && (
                  <div className="sm:col-span-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                    <dt className="text-xs font-medium text-slate-500">Description</dt>
                    <dd className="mt-0.5 text-sm text-slate-800 whitespace-pre-wrap break-words">
                      {assignment.description.trim()}
                    </dd>
                  </div>
                )}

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

          {isGroupedEdit && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
              Créneau groupé ({groupAssignments.length} demi-journées)
            </div>
          )}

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
            </div>
          )}

          <div
            role="tablist"
            aria-label="Mode de saisie du créneau"
            className="grid grid-cols-2 rounded-lg border border-slate-200 bg-slate-100 p-1 text-xs font-medium"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === "plan"}
              onClick={() => setMode("plan")}
              className={`rounded-md px-3 py-1.5 transition-colors ${
                mode === "plan"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Roulement journalier
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "custom"}
              onClick={() => setMode("custom")}
              className={`rounded-md px-3 py-1.5 transition-colors ${
                mode === "custom"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Sur mesure
            </button>
          </div>

          {mode === "plan" ? (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <label
                  htmlFor={planFieldId}
                  className="block text-sm font-medium text-slate-700"
                >
                  Roulement journalier
                </label>
                <div className="flex items-center gap-2.5">
                  <span
                    aria-hidden="true"
                    className="h-5 w-5 shrink-0 rounded-full border border-black/15"
                    style={{
                      backgroundColor: selectedPlan?.type_horaire_couleur ?? "#e2e8f0",
                    }}
                  />
                  <select
                    id={planFieldId}
                    value={planJournalierId}
                    onChange={(event) => setPlanJournalierId(event.target.value)}
                    required
                    className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">Sélectionner un roulement journalier…</option>
                    {effectivePlans.map((plan) => (
                      <option key={plan.id} value={String(plan.id)}>
                        {plan.nom} — {plan.type_horaire_code} ({plan.heure_debut.slice(0, 5)}–
                        {plan.heure_fin.slice(0, 5)} · Travail{" "}
                        {formatDurationHours(plan.duree_travail_minutes)}
                        {plan.duree_pause_minutes > 0
                          ? `, pause ${formatDurationHours(plan.duree_pause_minutes)}`
                          : ""}
                        )
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {selectedPlan && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs text-slate-700 space-y-1">
                  <p>
                    <span className="font-semibold text-slate-900">
                      {selectedPlan.type_horaire_code}
                    </span>{" "}
                    — {selectedPlan.type_horaire_nom}
                  </p>
                  <p>
                    Horaires : {selectedPlan.heure_debut.slice(0, 5)}–
                    {selectedPlan.heure_fin.slice(0, 5)}
                    {selectedPlan.duree_pause_minutes > 0
                      ? ` · Pause : ${formatDurationHours(selectedPlan.duree_pause_minutes)}`
                      : ""}
                    {" · "}Travail effectif :{" "}
                    <span className="font-semibold text-slate-900">
                      {formatDurationHours(selectedPlan.duree_travail_minutes)}
                    </span>
                  </p>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label
                    htmlFor={dateDebutFieldId}
                    className="block text-sm font-medium text-slate-700"
                  >
                    Date début
                  </label>
                  <input
                    id={dateDebutFieldId}
                    type="date"
                    value={dateDebut}
                    onChange={(event) => {
                      const next = event.target.value;
                      setDateDebut(next);
                      if (dateFin < next) {
                        setDateFin(next);
                      }
                    }}
                    required
                    className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor={dateFinFieldId}
                    className="block text-sm font-medium text-slate-700"
                  >
                    Date fin
                  </label>
                  <input
                    id={dateFinFieldId}
                    type="date"
                    value={dateFin}
                    min={dateDebut}
                    onChange={(event) => setDateFin(event.target.value)}
                    required
                    className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>
              </div>
            </div>
          ) : (
            <>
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
                    {sortedShiftTypes.map((st) => (
                      <option key={st.id} value={String(st.id)}>
                        {st.code} — {st.nom}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor={dateDebutFieldId}
                      className="block text-sm font-medium text-slate-700"
                    >
                      Date début
                    </label>
                    <input
                      id={dateDebutFieldId}
                      type="date"
                      value={dateDebut}
                      onChange={(event) => {
                        const next = event.target.value;
                        setDateDebut(next);
                        if (dateFin < next) {
                          setDateFin(next);
                        }
                      }}
                      required
                      className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>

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
                      required
                      className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor={dateFinFieldId}
                      className="block text-sm font-medium text-slate-700"
                    >
                      Date fin
                    </label>
                    <input
                      id={dateFinFieldId}
                      type="date"
                      value={dateFin}
                      min={dateDebut}
                      onChange={(event) => setDateFin(event.target.value)}
                      required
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
                      required
                      className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor={descriptionFieldId}
                  className="block text-sm font-medium text-slate-700"
                >
                  Description
                </label>
                <textarea
                  id={descriptionFieldId}
                  rows={2}
                  maxLength={500}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="Ex. Formation, renfort, précision libre (optionnel)…"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </>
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
                  <span>
                    {isGroupedEdit ? "Supprimer la période" : "Supprimer le créneau"}
                  </span>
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
