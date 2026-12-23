import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import {
  bulkCreateAssignments,
  type BulkCreateAssignmentResult,
  type PlanningMetaAgent,
  type PlanningMetaPlanJournalier,
  type PlanningMetaShiftType,
} from "../../lib/planningApi";
import { formatDurationHours } from "./slotGeometry";

type SlotMode = "plan" | "custom";

function getTodayIsoLocal(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export interface AddSlotModalProps {
  isOpen: boolean;
  agents: PlanningMetaAgent[];
  shiftTypes: PlanningMetaShiftType[];
  plansJournalier?: PlanningMetaPlanJournalier[];
  serviceId: number | null;
  defaultDate?: string | null;
  onClose: () => void;
  onAdded: (result: BulkCreateAssignmentResult) => void;
}

export default function AddSlotModal({
  isOpen,
  agents,
  shiftTypes,
  plansJournalier = [],
  serviceId,
  defaultDate,
  onClose,
  onAdded,
}: AddSlotModalProps) {
  const agentFieldId = useId();
  const planFieldId = useId();
  const dateDebutFieldId = useId();
  const heureDebutFieldId = useId();
  const dateFinFieldId = useId();
  const heureFinFieldId = useId();
  const typeHoraireFieldId = useId();
  const descriptionFieldId = useId();
  const overwriteFieldId = useId();

  const sortedShiftTypes = useMemo(
    () =>
      [...shiftTypes].sort((a, b) =>
        a.code.localeCompare(b.code, "fr", { sensitivity: "base" }),
      ),
    [shiftTypes],
  );

  const editableAgents = useMemo(() => {
    return agents.filter((agent) => {
      if (!agent.can_edit) return false;
      if (serviceId !== null && agent.service_id !== serviceId) return false;
      return true;
    });
  }, [agents, serviceId]);

  const effectivePlans = useMemo(() => {
    if (serviceId === null) return plansJournalier;
    const filtered = plansJournalier.filter((p) => p.service_id === serviceId);
    return filtered.length > 0 ? filtered : plansJournalier;
  }, [plansJournalier, serviceId]);

  const [mode, setMode] = useState<SlotMode>("custom");
  const [planJournalierId, setPlanJournalierId] = useState<string>("");
  const [userId, setUserId] = useState<string>("");
  const [dateDebut, setDateDebut] = useState<string>("");
  const [heureDebut, setHeureDebut] = useState<string>("07:00");
  const [dateFin, setDateFin] = useState<string>("");
  const [heureFin, setHeureFin] = useState<string>("19:00");
  const [typeHoraireId, setTypeHoraireId] = useState<string>("");
  const [description, setDescription] = useState<string>("");
  const [ecraserExistants, setEcraserExistants] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const initialDate = defaultDate || getTodayIsoLocal();
    setMode(effectivePlans.length > 0 ? "plan" : "custom");
    setPlanJournalierId("");
    setUserId("");
    setDateDebut(initialDate);
    setHeureDebut("07:00");
    setDateFin(initialDate);
    setHeureFin("19:00");
    setTypeHoraireId("");
    setDescription("");
    setEcraserExistants(false);
    setErrorMessage(null);
    setIsSubmitting(false);
  }, [isOpen, defaultDate, effectivePlans.length]);

  const selectedPlan =
    effectivePlans.find((p) => String(p.id) === planJournalierId) ?? null;
  const selectedShiftType =
    shiftTypes.find((st) => String(st.id) === typeHoraireId) ?? null;

  const isSubmitDisabled =
    isSubmitting ||
    !userId ||
    !dateDebut ||
    !dateFin ||
    (mode === "plan"
      ? !selectedPlan
      : !heureDebut || !heureFin || !typeHoraireId);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitDisabled) return;

    const parsedUserId = Number(userId);
    if (!Number.isInteger(parsedUserId) || parsedUserId <= 0) {
      setErrorMessage("Veuillez sélectionner un agent.");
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
        const result = await bulkCreateAssignments({
          user_id: parsedUserId,
          date_debut: dateDebut,
          date_fin: dateFin,
          heure_debut: selectedPlan.heure_debut.slice(0, 5),
          heure_fin: selectedPlan.heure_fin.slice(0, 5),
          type_horaire_id: selectedPlan.type_horaire_id,
          plan_journalier_id: selectedPlan.id,
          ecraser_existants: ecraserExistants,
          mode: "per_day",
        });
        onAdded(result);
        onClose();
      } catch (err) {
        if (err instanceof ApiError) {
          setErrorMessage(err.message);
        } else {
          setErrorMessage("Impossible d'ajouter les créneaux. Veuillez réessayer.");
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
      const result = await bulkCreateAssignments({
        user_id: parsedUserId,
        date_debut: dateDebut,
        date_fin: dateFin,
        heure_debut: heureDebut,
        heure_fin: heureFin,
        type_horaire_id: parsedTypeId,
        plan_journalier_id: null,
        description: description.trim() || null,
        ecraser_existants: ecraserExistants,
        mode: "continuous",
      });
      onAdded(result);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Impossible d'ajouter les créneaux. Veuillez réessayer.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Ajouter un créneau" size="md">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label htmlFor={agentFieldId} className="block text-sm font-medium text-slate-700">
            Agent
          </label>
          <select
            id={agentFieldId}
            value={userId}
            onChange={(event) => setUserId(event.target.value)}
            required
            className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Sélectionner un agent…</option>
            {editableAgents.map((agent) => (
              <option key={agent.id} value={String(agent.id)}>
                {agent.prenom} {agent.nom} ({agent.matricule})
              </option>
            ))}
          </select>
        </div>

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
          <>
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
          </>
        ) : (
          <>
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

        <label
          htmlFor={overwriteFieldId}
          className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer"
        >
          <input
            id={overwriteFieldId}
            type="checkbox"
            checked={ecraserExistants}
            onChange={(event) => setEcraserExistants(event.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />
          <span>Écraser les créneaux planifiés sur la période</span>
        </label>

        {errorMessage && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {errorMessage}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 border-t border-slate-200 pt-4">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="inline-flex h-10 items-center justify-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-50"
          >
            Annuler
          </button>
          <button
            type="submit"
            disabled={isSubmitDisabled}
            className="inline-flex h-10 items-center justify-center gap-1.5 rounded-md bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600 disabled:opacity-50"
          >
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>Enregistrer</span>
          </button>
        </div>
      </form>
    </Modal>
  );
}
