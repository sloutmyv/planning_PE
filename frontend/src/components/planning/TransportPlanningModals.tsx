import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Bus,
  CheckCircle2,
  FileDown,
  Loader2,
  Sparkles,
  Trash2,
} from "lucide-react";
import Modal from "../admin/Modal";
import { ApiError } from "../../lib/api";
import { downloadPdfExport } from "../../lib/exportApi";
import type {
  PlanningGridRow,
  PlanningMeta,
  PlanningTransportIndicator,
} from "../../lib/planningApi";
import {
  deleteTransport,
  generateTransports,
  getDailyTransportLists,
  updateTransport,
  type DailyTransportDay,
  type TransportGenerateResult,
  type TransportStatut,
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

function formatDateLongFr(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const dt = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
  const label = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(dt);
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function getErrMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message;
  return fallback;
}

// ---------------------------------------------------------------------------
// 1. Modale Génération mensuelle des transports
// ---------------------------------------------------------------------------

export interface TransportGenerateModalProps {
  isOpen: boolean;
  meta: PlanningMeta | null;
  serviceId: number | null;
  equipeId: number | null;
  startDate: string;
  endDate: string;
  onClose: () => void;
  onGenerated: () => void;
}

export function TransportGenerateModal({
  isOpen,
  meta,
  serviceId,
  equipeId,
  startDate,
  endDate,
  onClose,
  onGenerated,
}: TransportGenerateModalProps) {
  const services = meta?.services ?? [];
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
    return (meta?.equipes ?? []).filter((eq) => eq.service_id === svc);
  }, [meta?.equipes, selectedServiceId]);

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
// 2. Modale Ajustement / Annulation d'une navette (clic sur flèche ↑ / ↓)
// ---------------------------------------------------------------------------

export interface TransportEditModalProps {
  isOpen: boolean;
  row: PlanningGridRow | null;
  transport: PlanningTransportIndicator | null;
  onClose: () => void;
  onSaved: () => void;
}

export function TransportEditModal({
  isOpen,
  row,
  transport,
  onClose,
  onSaved,
}: TransportEditModalProps) {
  const [statut, setStatut] = useState<TransportStatut>("planifie");
  const [heureEstimee, setHeureEstimee] = useState("");
  const [commentaire, setCommentaire] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (!isOpen || !transport) return;
    setStatut(transport.statut);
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
      await updateTransport(transport.id, {
        statut,
        heure_estimee: heureEstimee.trim() ? heureEstimee.trim() : null,
        commentaire: commentaire.trim() ? commentaire.trim() : null,
      });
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

// ---------------------------------------------------------------------------
// 3. Modale Listes journalières regroupées + export PDF
// ---------------------------------------------------------------------------

export interface TransportDailyListsModalProps {
  isOpen: boolean;
  serviceId: number | null;
  departementId: number | null;
  equipeId: number | null;
  posteId: number | null;
  startDate: string;
  endDate: string;
  onClose: () => void;
}

export function TransportDailyListsModal({
  isOpen,
  serviceId,
  departementId,
  equipeId,
  posteId,
  startDate,
  endDate,
  onClose,
}: TransportDailyListsModalProps) {
  const [days, setDays] = useState<DailyTransportDay[]>([]);
  const [selectedDay, setSelectedDay] = useState<string>("");
  const [isLoading, setIsLoading] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadLists = useCallback(async () => {
    if (!isOpen || !startDate || !endDate) return;
    setIsLoading(true);
    setError(null);
    try {
      const result = await getDailyTransportLists({
        service_id: serviceId ?? undefined,
        departement_id: departementId ?? undefined,
        equipe_id: equipeId ?? undefined,
        poste_id: posteId ?? undefined,
        date_debut: startDate,
        date_fin: endDate,
      });
      setDays(result);
    } catch (err) {
      setError(getErrMsg(err, "Impossible de charger les listes journalières."));
    } finally {
      setIsLoading(false);
    }
  }, [isOpen, serviceId, departementId, equipeId, posteId, startDate, endDate]);

  useEffect(() => {
    if (!isOpen) return;
    setSelectedDay("");
    void loadLists();
  }, [isOpen, loadLists]);

  const visibleDays = useMemo(
    () => (selectedDay ? days.filter((d) => d.date === selectedDay) : days),
    [days, selectedDay],
  );

  const handleExport = async (targetDay?: string) => {
    setIsExporting(true);
    setError(null);
    try {
      await downloadPdfExport({
        type: "transport",
        start_date: targetDay ?? startDate,
        end_date: targetDay ?? endDate,
        service_id: serviceId,
        departement_id: departementId,
        equipe_id: equipeId,
        poste_id: posteId,
      });
    } catch (err) {
      setError(getErrMsg(err, "Impossible d'exporter le PDF transport."));
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Listes journalières de transport"
      size="xl"
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
              <Bus className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span>
                Du {formatDateFr(startDate)} au {formatDateFr(endDate)}
              </span>
            </span>
            {days.length > 0 && (
              <select
                aria-label="Filtrer par jour"
                value={selectedDay}
                onChange={(event) => setSelectedDay(event.target.value)}
                className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Tous les jours ({days.length})</option>
                {days.map((d) => (
                  <option key={d.date} value={d.date}>
                    {formatDateFr(d.date)} ({d.total_passagers} pass.)
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="flex items-center gap-2">
            {selectedDay && (
              <button
                type="button"
                onClick={() => void handleExport(selectedDay)}
                disabled={isExporting || isLoading}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <FileDown className="h-3.5 w-3.5" aria-hidden="true" />
                <span>PDF du {formatDateFr(selectedDay)}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleExport()}
              disabled={isExporting || isLoading || days.length === 0}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {isExporting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FileDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Exporter PDF (période)</span>
            </button>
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

        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Chargement des listes journalières...</span>
          </div>
        ) : visibleDays.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
            Aucune navette planifiée sur cette période.
          </div>
        ) : (
          <div className="space-y-4 max-h-[60vh] overflow-y-auto pr-1">
            {visibleDays.map((day) => (
              <section
                key={day.date}
                className="rounded-lg border border-slate-200 bg-white overflow-hidden"
              >
                <div className="flex items-center justify-between bg-slate-800 px-3 py-2 text-xs font-semibold text-white">
                  <span>{formatDateLongFr(day.date)}</span>
                  <span>
                    {day.total_passagers} passager{day.total_passagers > 1 ? "s" : ""}
                  </span>
                </div>

                <div className="divide-y divide-slate-200">
                  {day.creneaux.map((slot, sIdx) => {
                    const isAller = slot.type === "aller";
                    return (
                      <div key={`${day.date}-${slot.type}-${slot.heure_sur_site}-${sIdx}`} className="p-3 space-y-2.5">
                        <div className="flex items-center gap-2 text-xs font-semibold text-slate-900">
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
                          <span>
                            {isAller
                              ? `Vers service — Arrivée site ${formatHourShort(slot.heure_sur_site)}`
                              : `Vers domicile — Départ site ${formatHourShort(slot.heure_sur_site)}`}
                          </span>
                          <span className="text-slate-500 font-normal">
                            ({slot.total_passagers} passager{slot.total_passagers > 1 ? "s" : ""})
                          </span>
                        </div>

                        <div className="space-y-2 pl-2">
                          {slot.trajets.map((tr, tIdx) => (
                            <div
                              key={`${tr.trajet_id ?? "none"}-${tIdx}`}
                              className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5 space-y-1.5"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                                <span className="font-semibold text-blue-900">
                                  {tr.trajet_nom}
                                  {tr.heure_depart && (
                                    <span className="ml-1.5 font-mono font-normal text-slate-600">
                                      Départ {formatHourShort(tr.heure_depart)}
                                    </span>
                                  )}
                                </span>
                                <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-700">
                                  {tr.total_passagers} passager{tr.total_passagers > 1 ? "s" : ""}
                                </span>
                              </div>

                              {tr.correspondance_sources.length > 0 && (
                                <p className="text-[11px] text-sky-700">
                                  {isAller
                                    ? `En correspondance depuis : ${tr.correspondance_sources.join(", ")}`
                                    : `Correspondance vers : ${tr.correspondance_sources.join(", ")}`}
                                </p>
                              )}

                              <div className="overflow-x-auto rounded border border-slate-200 bg-white">
                                <table className="min-w-full divide-y divide-slate-100 text-xs">
                                  <thead className="bg-slate-50">
                                    <tr>
                                      <th className="px-2.5 py-1.5 text-left font-medium text-slate-600">
                                        Arrêt
                                      </th>
                                      <th className="px-2.5 py-1.5 text-left font-medium text-slate-600 w-20">
                                        Passage
                                      </th>
                                      <th className="px-2.5 py-1.5 text-left font-medium text-slate-600">
                                        Agents
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-100">
                                    {tr.arrets.map((arret) => (
                                      <tr key={arret.arret_navette_id}>
                                        <td className="px-2.5 py-1.5 font-medium text-slate-800 whitespace-nowrap">
                                          {arret.arret_nom}
                                        </td>
                                        <td className="px-2.5 py-1.5 font-mono text-slate-600 whitespace-nowrap">
                                          {formatHourShort(arret.heure_passage)}
                                        </td>
                                        <td className="px-2.5 py-1.5 text-slate-700">
                                          {arret.passagers.length === 0 ? (
                                            <span className="text-slate-400">—</span>
                                          ) : (
                                            arret.passagers
                                              .map(
                                                (p) =>
                                                  `${p.prenom} ${p.nom}`.trim() +
                                                  (p.equipe_nom ? ` (${p.equipe_nom})` : ""),
                                              )
                                              .join(", ")
                                          )}
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}
