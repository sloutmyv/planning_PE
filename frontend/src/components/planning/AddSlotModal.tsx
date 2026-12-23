import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import {
  bulkCreateAssignments,
  type BulkCreateAssignmentResult,
  type DemiJournee,
  type PlanningMetaAgent,
  type PlanningMetaShiftType,
} from "../../lib/planningApi";

type SlotChoice = "07-19" | "19-07" | "both";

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
  serviceId: number | null;
  defaultDate?: string | null;
  onClose: () => void;
  onAdded: (result: BulkCreateAssignmentResult) => void;
}

export default function AddSlotModal({
  isOpen,
  agents,
  shiftTypes,
  serviceId,
  defaultDate,
  onClose,
  onAdded,
}: AddSlotModalProps) {
  const agentFieldId = useId();
  const dateDebutFieldId = useId();
  const dateFinFieldId = useId();
  const demiJourneeFieldId = useId();
  const typeHoraireFieldId = useId();
  const heureDebutFieldId = useId();
  const heureFinFieldId = useId();
  const overwriteFieldId = useId();

  const editableAgents = useMemo(() => {
    return agents.filter((agent) => {
      if (!agent.can_edit) return false;
      if (serviceId !== null && agent.service_id !== serviceId) return false;
      return true;
    });
  }, [agents, serviceId]);

  const [userId, setUserId] = useState<string>("");
  const [dateDebut, setDateDebut] = useState<string>("");
  const [dateFin, setDateFin] = useState<string>("");
  const [slotChoice, setSlotChoice] = useState<SlotChoice>("07-19");
  const [typeHoraireId, setTypeHoraireId] = useState<string>("");
  const [heureDebut, setHeureDebut] = useState<string>("07:00");
  const [heureFin, setHeureFin] = useState<string>("19:00");
  const [ecraserExistants, setEcraserExistants] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const initialDate = defaultDate || getTodayIsoLocal();
    setUserId("");
    setDateDebut(initialDate);
    setDateFin(initialDate);
    setSlotChoice("07-19");
    setTypeHoraireId("");
    setHeureDebut("07:00");
    setHeureFin("19:00");
    setEcraserExistants(false);
    setErrorMessage(null);
    setIsSubmitting(false);
  }, [isOpen, defaultDate]);

  const handleSlotChoiceChange = (next: SlotChoice) => {
    setSlotChoice(next);
    if (next === "07-19") {
      setHeureDebut("07:00");
      setHeureFin("19:00");
    } else if (next === "19-07") {
      setHeureDebut("19:00");
      setHeureFin("07:00");
    }
  };

  const selectedShiftType =
    shiftTypes.find((st) => String(st.id) === typeHoraireId) ?? null;

  const isSubmitDisabled =
    isSubmitting || !userId || !dateDebut || !dateFin || !typeHoraireId;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitDisabled) return;

    const parsedUserId = Number(userId);
    const parsedTypeId = Number(typeHoraireId);
    if (!Number.isInteger(parsedUserId) || parsedUserId <= 0) {
      setErrorMessage("Veuillez sélectionner un agent.");
      return;
    }
    if (!Number.isInteger(parsedTypeId) || parsedTypeId <= 0) {
      setErrorMessage("Veuillez sélectionner un type d'horaire.");
      return;
    }
    if (dateFin < dateDebut) {
      setErrorMessage("La date de fin doit être supérieure ou égale à la date de début.");
      return;
    }

    const demiJournees: DemiJournee[] =
      slotChoice === "both" ? ["07-19", "19-07"] : [slotChoice];

    setErrorMessage(null);
    setIsSubmitting(true);

    try {
      const result = await bulkCreateAssignments({
        user_id: parsedUserId,
        date_debut: dateDebut,
        date_fin: dateFin,
        demi_journees: demiJournees,
        type_horaire_id: parsedTypeId,
        heure_debut: slotChoice === "both" ? null : heureDebut || null,
        heure_fin: slotChoice === "both" ? null : heureFin || null,
        ecraser_existants: ecraserExistants,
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
                setDateDebut(event.target.value);
                if (dateFin < event.target.value) {
                  setDateFin(event.target.value);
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

        <div className="space-y-1.5">
          <label
            htmlFor={demiJourneeFieldId}
            className="block text-sm font-medium text-slate-700"
          >
            Demi-journée
          </label>
          <select
            id={demiJourneeFieldId}
            value={slotChoice}
            onChange={(event) => handleSlotChoiceChange(event.target.value as SlotChoice)}
            className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="07-19">Jour (07-19)</option>
            <option value="19-07">Nuit (19-07)</option>
            <option value="both">Journée complète (07-19 + 19-07)</option>
          </select>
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
              {shiftTypes.map((st) => (
                <option key={st.id} value={String(st.id)}>
                  {st.code} — {st.nom}
                </option>
              ))}
            </select>
          </div>
        </div>

        {slotChoice !== "both" && (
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
