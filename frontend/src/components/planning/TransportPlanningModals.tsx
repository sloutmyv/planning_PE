import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Loader2,
  Sparkles,
  Trash2,
} from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import type {
  DemiJournee,
  PlanningGridRow,
  PlanningMeta,
  PlanningMetaAgent,
  PlanningMetaArret,
  PlanningMetaTrajet,
  PlanningTransportIndicator,
} from "../../lib/planningApi";
import {
  createTransport,
  deleteTransport,
  generateTransports,
  updateTransport,
  type TransportGenerateResult,
  type TransportStatut,
  type TypeTransport,
} from "../../lib/transportApi";

function formatHourShort(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^(\d{2}:\d{2})/.exec(value.trim());
  return match ? match[1] : value.trim();
}

function formatDateFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function addDaysIso(dateIso: string, deltaDays: number): string {
  const parts = dateIso.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return dateIso;
  }
  const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + deltaDays));
  return dt.toISOString().slice(0, 10);
}

function getTodayIsoLocal(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function inferDisplaySlot(
  sens: TypeTransport,
  heureSite: string,
  navetteDate: string,
): { displayDate: string; displayDemiJournee: DemiJournee; isPrevNight: boolean } {
  const trimmed = heureSite.trim();
  const match = /^(\d{2}):(\d{2})/.exec(trimmed);
  if (!match) {
    return { displayDate: navetteDate, displayDemiJournee: "07-19", isPrevNight: false };
  }
  const minutes = Number(match[1]) * 60 + Number(match[2]);
  if (sens === "retour" && minutes <= 7 * 60 + 30) {
    return {
      displayDate: addDaysIso(navetteDate, -1),
      displayDemiJournee: "19-07",
      isPrevNight: true,
    };
  }
  if (minutes < 7 * 60 || minutes >= 19 * 60) {
    return { displayDate: navetteDate, displayDemiJournee: "19-07", isPrevNight: false };
  }
  return { displayDate: navetteDate, displayDemiJournee: "07-19", isPrevNight: false };
}

function getErrMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message;
  return fallback;
}

// ---------------------------------------------------------------------------
// 1. Modale Génération des transports (utilisée depuis Admin → Listes de transport)
// ---------------------------------------------------------------------------

export interface TransportGenerateModalProps {
  isOpen: boolean;
  meta?: PlanningMeta | null;
  services?: { id: number; nom: string; code: string }[];
  equipes?: { id: number; nom: string; service_id: number }[];
  serviceId: number | null;
  equipeId?: number | null;
  startDate: string;
  endDate: string;
  onClose: () => void;
  onGenerated: () => void;
}

export function TransportGenerateModal({
  isOpen,
  meta = null,
  services: servicesProp,
  equipes: equipesProp,
  serviceId,
  equipeId = null,
  startDate,
  endDate,
  onClose,
  onGenerated,
}: TransportGenerateModalProps) {
  const services = useMemo(
    () => servicesProp ?? meta?.services ?? [],
    [servicesProp, meta?.services],
  );
  const allEquipes = useMemo(
    () => equipesProp ?? meta?.equipes ?? [],
    [equipesProp, meta?.equipes],
  );

  const [selectedServiceId, setSelectedServiceId] = useState<string>("");
  const [selectedEquipeIds, setSelectedEquipeIds] = useState<number[]>([]);
  const [dateDebut, setDateDebut] = useState(startDate);
  const [dateFin, setDateFin] = useState(endDate);
  const [conserverModifs, setConserverModifs] = useState(true);
  const [preview, setPreview] = useState<TransportGenerateResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isApplyLoading, setIsApplyLoading] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const defaultSvc =
      serviceId ?? meta?.default_service_id ?? (services[0]?.id ?? null);
    setSelectedServiceId(defaultSvc !== null ? String(defaultSvc) : "");
    setSelectedEquipeIds(equipeId !== null ? [equipeId] : []);
    setDateDebut(startDate);
    setDateFin(endDate);
    setConserverModifs(true);
    setPreview(null);
    setError(null);
  }, [isOpen, serviceId, equipeId, startDate, endDate, meta?.default_service_id, services]);

  const serviceTeams = useMemo(() => {
    const svc = Number(selectedServiceId);
    if (!selectedServiceId || Number.isNaN(svc)) return [];
    return allEquipes.filter((eq) => eq.service_id === svc);
  }, [allEquipes, selectedServiceId]);

  const toggleTeam = (teamId: number) => {
    setPreview(null);
    setSelectedEquipeIds((prev) =>
      prev.includes(teamId) ? prev.filter((id) => id !== teamId) : [...prev, teamId],
    );
  };

  const runGenerate = async (dryRun: boolean) => {
    setError(null);
    const svc = Number(selectedServiceId);
    if (!selectedServiceId || Number.isNaN(svc)) {
      setError("Veuillez sélectionner un service.");
      return;
    }
    if (!dateDebut || !dateFin || dateFin < dateDebut) {
      setError("Veuillez sélectionner une période valide.");
      return;
    }
    if (dryRun) {
      setIsPreviewLoading(true);
    } else {
      setIsApplyLoading(true);
    }
    try {
      const result = await generateTransports({
        service_id: svc,
        date_debut: dateDebut,
        date_fin: dateFin,
        equipe_ids: selectedEquipeIds.length > 0 ? selectedEquipeIds : null,
        conserver_modifications: conserverModifs,
        dry_run: dryRun,
      });
      setPreview(result);
      if (!dryRun) {
        onGenerated();
      }
    } catch (err) {
      setError(
        getErrMsg(
          err,
          dryRun
            ? "Impossible de prévisualiser les transports."
            : "Impossible de générer les transports.",
        ),
      );
    } finally {
      setIsPreviewLoading(false);
      setIsApplyLoading(false);
    }
  };

  const busy = isPreviewLoading || isApplyLoading;

  return (
    <Modal
      isOpen={isOpen}
      onClose={busy ? () => {} : onClose}
      title="Générer les transports"
      size="lg"
    >
      <div className="space-y-4">
        <p className="text-xs text-slate-600">
          Génère automatiquement les navettes à partir des créneaux sur site (plans{" "}
          <strong>QUART</strong> et hors QUART) et des heures sur site définies sur les
          trajets. Les astreintes à domicile (<code>AD</code>), le télétravail (<code>JTT</code>),
          les formations/missions extérieures et les repos sont exclus.
        </p>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="gen-tr-service"
              className="block text-xs font-medium text-slate-700"
            >
              Service
            </label>
            <select
              id="gen-tr-service"
              value={selectedServiceId}
              onChange={(event) => {
                setSelectedServiceId(event.target.value);
                setSelectedEquipeIds([]);
                setPreview(null);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Choisir...</option>
              {services.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.nom} ({s.code})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label
              htmlFor="gen-tr-start"
              className="block text-xs font-medium text-slate-700"
            >
              Du
            </label>
            <input
              id="gen-tr-start"
              type="date"
              value={dateDebut}
              onChange={(event) => {
                setDateDebut(event.target.value);
                setPreview(null);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
          <div className="space-y-1">
            <label
              htmlFor="gen-tr-end"
              className="block text-xs font-medium text-slate-700"
            >
              Au
            </label>
            <input
              id="gen-tr-end"
              type="date"
              value={dateFin}
              onChange={(event) => {
                setDateFin(event.target.value);
                setPreview(null);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
        </div>

        {serviceTeams.length > 0 && (
          <fieldset className="space-y-1.5">
            <legend className="text-xs font-medium text-slate-700">
              Équipes (optionnel — laisser vide pour tout le service)
            </legend>
            <div className="flex flex-wrap gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 max-h-28 overflow-y-auto">
              {serviceTeams.map((team) => {
                const checked = selectedEquipeIds.includes(team.id);
                return (
                  <label
                    key={team.id}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-800 cursor-pointer select-none"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleTeam(team.id)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                    />
                    <span>{team.nom}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>
        )}

        <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={conserverModifs}
            onChange={(event) => {
              setConserverModifs(event.target.checked);
              setPreview(null);
            }}
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
          />
          <span>Conserver les modifications manuelles</span>
        </label>

        {preview && (
          <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex items-center gap-2 font-semibold text-slate-900">
              <CheckCircle2
                className={`h-4 w-4 ${preview.dry_run ? "text-blue-600" : "text-emerald-600"}`}
                aria-hidden="true"
              />
              <span>
                {preview.dry_run ? "Aperçu avant génération" : "Génération terminée"}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <div className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1.5 text-emerald-900">
                À créer : <strong>{preview.to_create}</strong>
              </div>
              <div className="rounded border border-blue-200 bg-blue-50 px-2 py-1.5 text-blue-900">
                À mettre à jour : <strong>{preview.to_update}</strong>
              </div>
              <div className="rounded border border-red-200 bg-red-50 px-2 py-1.5 text-red-900">
                À supprimer : <strong>{preview.to_delete}</strong>
              </div>
              <div className="rounded border border-slate-200 bg-white px-2 py-1.5 text-slate-800">
                Conservés (manuels) : <strong>{preview.preserved}</strong>
              </div>
              <div className="rounded border border-amber-200 bg-amber-50 px-2 py-1.5 text-amber-900">
                Sans arrêt : <strong>{preview.skipped_no_arret}</strong>
              </div>
              <div className="rounded border border-amber-200 bg-amber-50 px-2 py-1.5 text-amber-900">
                Sans trajet : <strong>{preview.skipped_no_trajet ?? 0}</strong>
              </div>
            </div>

            {(preview.unmatched_samples?.length ?? 0) > 0 && (
              <div className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-2 text-amber-900 space-y-1">
                <p className="inline-flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Exemples de créneaux sans heure sur site correspondante :</span>
                </p>
                <ul className="list-disc pl-5 space-y-0.5">
                  {preview.unmatched_samples!.map((sample, idx) => (
                    <li key={idx}>{sample}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Fermer
          </button>
          <button
            type="button"
            onClick={() => void runGenerate(true)}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            {isPreviewLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>Aperçu</span>
          </button>
          <button
            type="button"
            onClick={() => void runGenerate(false)}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {isApplyLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            )}
            <span>Générer</span>
          </button>
        </div>
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// 2. Modale Création manuelle d'une navette (Planning → Ajouter → Une navette)
// ---------------------------------------------------------------------------

export interface AddTransportModalProps {
  isOpen: boolean;
  agents: PlanningMetaAgent[];
  arrets: PlanningMetaArret[];
  trajets?: PlanningMetaTrajet[];
  serviceId: number | null;
  defaultDate?: string | null;
  onClose: () => void;
  onAdded: () => void;
}

export function AddTransportModal({
  isOpen,
  agents,
  arrets,
  trajets = [],
  serviceId,
  defaultDate,
  onClose,
  onAdded,
}: AddTransportModalProps) {
  const editableAgents = useMemo(() => {
    return agents.filter((agent) => {
      if (!agent.can_edit) return false;
      if (serviceId !== null && agent.service_id !== serviceId) return false;
      return true;
    });
  }, [agents, serviceId]);

  const [userId, setUserId] = useState("");
  const [date, setDate] = useState("");
  const [sens, setSens] = useState<TypeTransport>("aller");
  const [arretId, setArretId] = useState("");
  const [heureSurSite, setHeureSurSite] = useState("07:00");
  const [heureEstimee, setHeureEstimee] = useState("");
  const [displayDemiJournee, setDisplayDemiJournee] = useState<DemiJournee>("07-19");
  const [displayDate, setDisplayDate] = useState("");
  const [slotOverridden, setSlotOverridden] = useState(false);
  const [trajetId, setTrajetId] = useState("");
  const [commentaire, setCommentaire] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const initDate = defaultDate || getTodayIsoLocal();
    setUserId("");
    setDate(initDate);
    setSens("aller");
    setArretId("");
    setHeureSurSite("07:00");
    setHeureEstimee("");
    setDisplayDemiJournee("07-19");
    setDisplayDate(initDate);
    setSlotOverridden(false);
    setTrajetId("");
    setCommentaire("");
    setError(null);
    setIsSaving(false);
  }, [isOpen, defaultDate]);

  const selectedAgent = useMemo(
    () => editableAgents.find((a) => String(a.id) === userId) ?? null,
    [editableAgents, userId],
  );

  const effectiveServiceId = selectedAgent?.service_id ?? serviceId;

  const availableArrets = useMemo(() => {
    if (effectiveServiceId === null) return arrets;
    return arrets.filter((a) => a.service_id === effectiveServiceId);
  }, [arrets, effectiveServiceId]);

  const availableTrajets = useMemo(() => {
    const dir = sens === "aller" ? "vers_centrale" : "vers_domicile";
    return trajets.filter((t) => {
      if (effectiveServiceId !== null && t.service_id !== effectiveServiceId) return false;
      return t.direction === dir;
    });
  }, [trajets, effectiveServiceId, sens]);

  const inferred = useMemo(
    () => inferDisplaySlot(sens, heureSurSite, date),
    [sens, heureSurSite, date],
  );

  useEffect(() => {
    if (slotOverridden || !date) return;
    setDisplayDate(inferred.displayDate);
    setDisplayDemiJournee(inferred.displayDemiJournee);
  }, [inferred, slotOverridden, date]);

  const handleAgentChange = (newUserId: string) => {
    setUserId(newUserId);
    const ag = editableAgents.find((a) => String(a.id) === newUserId);
    if (ag) {
      if (ag.arret_navette_id) {
        setArretId(String(ag.arret_navette_id));
      } else {
        setArretId("");
      }
      setTrajetId("");
    }
  };

  const handleSensChange = (newSens: TypeTransport) => {
    setSens(newSens);
    setTrajetId("");
    setSlotOverridden(false);
    if (newSens === "aller" && heureSurSite === "16:15") {
      setHeureSurSite("07:00");
    } else if (newSens === "retour" && heureSurSite === "07:00") {
      setHeureSurSite("16:15");
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (!selectedAgent) {
      setError("Veuillez sélectionner un agent.");
      return;
    }
    const targetServiceId = selectedAgent.service_id ?? serviceId;
    if (targetServiceId === null) {
      setError("Impossible de déterminer le service de l'agent.");
      return;
    }
    const parsedArretId = Number(arretId);
    if (!arretId || !Number.isInteger(parsedArretId) || parsedArretId <= 0) {
      setError("Veuillez sélectionner un arrêt navette.");
      return;
    }
    if (!date) {
      setError("Veuillez saisir la date de la navette.");
      return;
    }
    if (!heureSurSite.trim()) {
      setError(
        sens === "aller"
          ? "Veuillez saisir l'heure d'arrivée au service."
          : "Veuillez saisir l'heure de départ du service.",
      );
      return;
    }

    setIsSaving(true);
    try {
      await createTransport({
        user_id: selectedAgent.id,
        service_id: targetServiceId,
        date,
        type: sens,
        arret_navette_id: parsedArretId,
        trajet_id: trajetId ? Number(trajetId) : null,
        heure_sur_site: heureSurSite.trim(),
        heure_estimee: heureEstimee.trim() ? heureEstimee.trim() : null,
        display_date: displayDate || date,
        display_demi_journee: displayDemiJournee,
        commentaire: commentaire.trim() ? commentaire.trim() : null,
      });
      onAdded();
      onClose();
    } catch (err) {
      setError(getErrMsg(err, "Impossible de créer la navette."));
    } finally {
      setIsSaving(false);
    }
  };

  const isAller = sens === "aller";

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSaving ? () => {} : onClose}
      title="Ajouter une navette"
      size="md"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-1">
          <label
            htmlFor="add-tr-agent"
            className="block text-xs font-medium text-slate-700"
          >
            Agent <span className="text-red-600">*</span>
          </label>
          <select
            id="add-tr-agent"
            required
            value={userId}
            onChange={(event) => handleAgentChange(event.target.value)}
            className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Sélectionner un agent…</option>
            {editableAgents.map((agent) => (
              <option key={agent.id} value={String(agent.id)}>
                {agent.prenom} {agent.nom} ({agent.matricule})
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="add-tr-date"
              className="block text-xs font-medium text-slate-700"
            >
              Date de la navette <span className="text-red-600">*</span>
            </label>
            <input
              id="add-tr-date"
              type="date"
              required
              value={date}
              onChange={(event) => {
                setDate(event.target.value);
                setSlotOverridden(false);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1">
            <label
              htmlFor="add-tr-sens"
              className="block text-xs font-medium text-slate-700"
            >
              Sens <span className="text-red-600">*</span>
            </label>
            <select
              id="add-tr-sens"
              value={sens}
              onChange={(event) => handleSensChange(event.target.value as TypeTransport)}
              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="aller">Aller (vers service)</option>
              <option value="retour">Retour (vers domicile)</option>
            </select>
          </div>
        </div>

        <div className="space-y-1">
          <label
            htmlFor="add-tr-arret"
            className="block text-xs font-medium text-slate-700"
          >
            Arrêt navette <span className="text-red-600">*</span>
          </label>
          <select
            id="add-tr-arret"
            required
            value={arretId}
            onChange={(event) => setArretId(event.target.value)}
            className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            <option value="">Sélectionner un arrêt…</option>
            {availableArrets.map((arret) => (
              <option key={arret.id} value={String(arret.id)}>
                {arret.nom}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="add-tr-heure-site"
              className="block text-xs font-medium text-slate-700"
            >
              {isAller ? "Heure d'arrivée au service" : "Heure de départ du service"}{" "}
              <span className="text-red-600">*</span>
            </label>
            <input
              id="add-tr-heure-site"
              type="time"
              required
              value={heureSurSite}
              onChange={(event) => {
                setHeureSurSite(event.target.value);
                setSlotOverridden(false);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1">
            <label
              htmlFor="add-tr-heure-estimee"
              className="block text-xs font-medium text-slate-700"
            >
              Heure de passage à l&apos;arrêt (opt.)
            </label>
            <input
              id="add-tr-heure-estimee"
              type="time"
              value={heureEstimee}
              onChange={(event) => setHeureEstimee(event.target.value)}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="add-tr-slot"
              className="block text-xs font-medium text-slate-700"
            >
              Créneau d&apos;affichage
            </label>
            <select
              id="add-tr-slot"
              value={displayDemiJournee}
              onChange={(event) => {
                setSlotOverridden(true);
                setDisplayDemiJournee(event.target.value as DemiJournee);
              }}
              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="07-19">Jour (07-19)</option>
              <option value="19-07">Nuit (19-07)</option>
            </select>
          </div>

          <div className="space-y-1">
            <label
              htmlFor="add-tr-trajet"
              className="block text-xs font-medium text-slate-700"
            >
              Trajet (optionnel)
            </label>
            <select
              id="add-tr-trajet"
              value={trajetId}
              onChange={(event) => setTrajetId(event.target.value)}
              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">Navette manuelle (hors trajet)</option>
              {availableTrajets.map((t) => (
                <option key={t.id} value={String(t.id)}>
                  {t.nom}
                </option>
              ))}
            </select>
          </div>
        </div>

        {!slotOverridden && inferred.isPrevNight && (
          <p className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800">
            Affiché sur la nuit de la veille ({formatDateFr(inferred.displayDate)}).
          </p>
        )}

        <div className="space-y-1">
          <label
            htmlFor="add-tr-comment"
            className="block text-xs font-medium text-slate-700"
          >
            Commentaire
          </label>
          <textarea
            id="add-tr-comment"
            rows={2}
            value={commentaire}
            onChange={(event) => setCommentaire(event.target.value)}
            placeholder="Précision optionnelle (motif, horaire particulier…)"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          />
        </div>

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Annuler
          </button>
          <button
            type="submit"
            disabled={isSaving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {isSaving && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>Ajouter la navette</span>
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// 3. Modale Ajustement / Annulation d'une navette (clic sur flèche ↑ / ↓)
// ---------------------------------------------------------------------------

export interface TransportEditModalProps {
  isOpen: boolean;
  row: PlanningGridRow | null;
  transport: PlanningTransportIndicator | null;
  arrets?: PlanningMetaArret[];
  onClose: () => void;
  onSaved: () => void;
}

export function TransportEditModal({
  isOpen,
  row,
  transport,
  arrets = [],
  onClose,
  onSaved,
}: TransportEditModalProps) {
  const [statut, setStatut] = useState<TransportStatut>("planifie");
  const [arretId, setArretId] = useState("");
  const [heureSurSite, setHeureSurSite] = useState("");
  const [heureEstimee, setHeureEstimee] = useState("");
  const [commentaire, setCommentaire] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (!isOpen || !transport) return;
    setStatut(transport.statut);
    setArretId(String(transport.arret_navette_id));
    setHeureSurSite(transport.heure_sur_site ? transport.heure_sur_site.slice(0, 5) : "");
    setHeureEstimee(transport.heure_estimee ? transport.heure_estimee.slice(0, 5) : "");
    setCommentaire(transport.commentaire ?? "");
    setError(null);
  }, [isOpen, transport]);

  if (!transport || !row) return null;

  const isAller = transport.type === "aller";
  const agentName = `${row.prenom} ${row.nom}`.trim();
  const busy = isSaving || isDeleting;

  const handleSave = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setIsSaving(true);
    try {
      const payload: Parameters<typeof updateTransport>[1] = {
        statut,
        heure_estimee: heureEstimee.trim() ? heureEstimee.trim() : null,
        heure_sur_site: heureSurSite.trim() ? heureSurSite.trim() : null,
        commentaire: commentaire.trim() ? commentaire.trim() : null,
      };
      if (arretId && Number(arretId) !== transport.arret_navette_id) {
        payload.arret_navette_id = Number(arretId);
      }
      await updateTransport(transport.id, payload);
      onSaved();
      onClose();
    } catch (err) {
      setError(getErrMsg(err, "Impossible de modifier la navette."));
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    setError(null);
    setIsDeleting(true);
    try {
      await deleteTransport(transport.id);
      onSaved();
      onClose();
    } catch (err) {
      setError(getErrMsg(err, "Impossible de supprimer la navette."));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={busy ? () => {} : onClose}
      title={isAller ? "Navette vers service" : "Navette vers domicile"}
      size="md"
    >
      <form onSubmit={handleSave} className="space-y-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs text-slate-700 space-y-1">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            <span
              className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-white ${
                isAller ? "bg-emerald-600" : "bg-amber-600"
              }`}
            >
              {isAller ? (
                <ArrowUp className="h-3 w-3" aria-hidden="true" />
              ) : (
                <ArrowDown className="h-3 w-3" aria-hidden="true" />
              )}
            </span>
            <span>{agentName}</span>
          </div>
          <div>
            Date navette : <strong>{formatDateFr(transport.date)}</strong>
            {transport.heure_sur_site && (
              <>
                {" "}· Heure sur site : <strong>{formatHourShort(transport.heure_sur_site)}</strong>
              </>
            )}
          </div>
          <div>
            Arrêt : <strong>{transport.arret_navette_nom}</strong>
            {transport.trajet_nom && (
              <>
                {" "}· Trajet : <strong>{transport.trajet_nom}</strong>
              </>
            )}
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
          >
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="edit-tr-statut"
              className="block text-xs font-medium text-slate-700"
            >
              Statut
            </label>
            <select
              id="edit-tr-statut"
              value={statut}
              onChange={(event) => setStatut(event.target.value as TransportStatut)}
              className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="planifie">Planifié</option>
              <option value="confirme">Confirmé</option>
              <option value="annule">Annulé</option>
            </select>
          </div>

          {arrets.length > 0 && (
            <div className="space-y-1">
              <label
                htmlFor="edit-tr-arret"
                className="block text-xs font-medium text-slate-700"
              >
                Arrêt navette
              </label>
              <select
                id="edit-tr-arret"
                value={arretId}
                onChange={(event) => setArretId(event.target.value)}
                className="h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                {arrets.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.nom}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="space-y-1">
            <label
              htmlFor="edit-tr-heure-site"
              className="block text-xs font-medium text-slate-700"
            >
              {isAller ? "Arrivée au service" : "Départ du service"}
            </label>
            <input
              id="edit-tr-heure-site"
              type="time"
              value={heureSurSite}
              onChange={(event) => setHeureSurSite(event.target.value)}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          <div className="space-y-1">
            <label
              htmlFor="edit-tr-heure"
              className="block text-xs font-medium text-slate-700"
            >
              Heure de passage estimée
            </label>
            <input
              id="edit-tr-heure"
              type="time"
              value={heureEstimee}
              onChange={(event) => setHeureEstimee(event.target.value)}
              className="h-9 w-full rounded-lg border border-slate-300 px-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
        </div>

        <div className="space-y-1">
          <label
            htmlFor="edit-tr-comment"
            className="block text-xs font-medium text-slate-700"
          >
            Commentaire
          </label>
          <textarea
            id="edit-tr-comment"
            rows={2}
            value={commentaire}
            onChange={(event) => setCommentaire(event.target.value)}
            placeholder="Précision optionnelle..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          />
        </div>

        <div className="flex items-center justify-between gap-2 pt-2">
          <button
            type="button"
            onClick={() => void handleDelete()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
          >
            {isDeleting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Supprimer</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {isSaving && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>Enregistrer</span>
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
