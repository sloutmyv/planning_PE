import { apiFetch } from "./api";
import type { ShiftTypeCategorie } from "./adminApi";
import type { TransportStatut, TypeTransport } from "./transportApi";

export type PlanningPeriod = "1j" | "1w" | "1m" | "3m" | "1y" | "custom";
export type PlanningViewMode = "planning" | "base_vie";
export type DemiJournee = "07-19" | "19-07";
export type AssignmentStatut = "planifie" | "confirme" | "realise" | "annule" | "absent";

export interface PlanningMetaService {
  id: number;
  code: string;
  nom: string;
}

export interface PlanningMetaDepartement {
  id: number;
  code: string;
  nom: string;
  service_id: number;
  ordre: number;
}

export interface PlanningMetaTeam {
  id: number;
  nom: string;
  departement_id: number;
  service_id: number;
  couleur: string | null;
  ordre: number;
}

export interface PlanningMetaPoste {
  id: number;
  nom: string;
}

export interface PlanningMetaShiftType {
  id: number;
  code: string;
  nom: string;
  couleur: string;
  utilisable_dans_roulement: boolean;
  est_heure_repos?: boolean;
  categorie?: ShiftTypeCategorie;
}

export interface PlanningMetaPlanJournalier {
  id: number;
  nom: string;
  service_id: number;
  type_horaire_id: number;
  type_horaire_code: string;
  type_horaire_nom: string;
  type_horaire_couleur: string;
  heure_debut: string;
  heure_fin: string;
  pause_debut: string | null;
  pause_fin: string | null;
  duree_travail_minutes: number;
  duree_pause_minutes: number;
}

export interface PlanningMetaArret {
  id: number;
  nom: string;
  service_id: number;
}

export interface PlanningMetaTrajet {
  id: number;
  nom: string;
  direction: "vers_centrale" | "vers_domicile";
  service_id: number;
}

export interface PlanningMetaAgent {
  id: number;
  matricule: string;
  nom: string;
  prenom: string;
  service_id: number | null;
  departement_id: number | null;
  equipe_id: number | null;
  can_edit: boolean;
  arret_navette_id?: number | null;
}

export interface PlanningHoliday {
  date: string;
  nom: string;
}

export interface PlanningMeta {
  services: PlanningMetaService[];
  departements: PlanningMetaDepartement[];
  equipes: PlanningMetaTeam[];
  postes: PlanningMetaPoste[];
  shift_types: PlanningMetaShiftType[];
  plans_journalier?: PlanningMetaPlanJournalier[];
  agents?: PlanningMetaAgent[];
  arrets_navette?: PlanningMetaArret[];
  trajets?: PlanningMetaTrajet[];
  default_service_id: number | null;
  default_departement_id: number | null;
}

export interface PlanningCellAssignment {
  id: number;
  date: string;
  demi_journee: DemiJournee;
  type_horaire_id: number;
  type_horaire_code: string;
  type_horaire_nom: string;
  type_horaire_couleur: string;
  heure_debut: string | null;
  heure_fin: string | null;
  duree_travail_minutes?: number | null;
  duree_pause_minutes?: number | null;
  plan_journalier_id?: number | null;
  est_heure_repos?: boolean;
  categorie?: ShiftTypeCategorie;
  custom_group_id?: string | null;
  statut: AssignmentStatut;
  is_manual: boolean;
  description?: string | null;
  override_reason: string | null;
  equipe_poste_id?: number | null;
  poste_id: number | null;
  equipe_id: number | null;
}

export interface PlanningTransportIndicator {
  id: number;
  date: string;
  type: TypeTransport;
  arret_navette_id: number;
  arret_navette_nom: string;
  trajet_id: number | null;
  trajet_nom: string | null;
  heure_estimee: string | null;
  heure_sur_site?: string | null;
  display_date?: string | null;
  display_demi_journee?: DemiJournee | null;
  is_manual?: boolean;
  commentaire?: string | null;
  statut: TransportStatut;
}

export interface PlanningGridRow {
  user_id: number;
  matricule: string;
  nom: string;
  prenom: string;
  departement_id: number | null;
  departement_nom: string | null;
  equipe_id: number | null;
  equipe_nom: string | null;
  equipe_couleur: string | null;
  equipe_poste_id?: number | null;
  poste_id: number | null;
  poste_nom: string | null;
  poste_ordre: number | null;
  can_edit: boolean;
  is_vacant_placeholder?: boolean;
  n_chambre: string | null;
  arret_navette: string | null;
  assignments: PlanningCellAssignment[];
  transports?: PlanningTransportIndicator[];
}

export interface PlanningDeviation {
  user_id: number;
  date: string;
  regle: string;
  libelle: string;
  detail: string;
  scope: "jour" | "semaine";
  week_start: string | null;
  week_end: string | null;
}

export interface PlanningGrid {
  period: PlanningPeriod;
  reference_date: string;
  period_start: string;
  period_end: string;
  service: PlanningMetaService | null;
  departement: PlanningMetaDepartement | null;
  rows: PlanningGridRow[];
  deviations: PlanningDeviation[];
  holidays?: PlanningHoliday[];
}

export interface GetPlanningGridParams {
  date?: string;
  period?: PlanningPeriod;
  start_date?: string;
  end_date?: string;
  service_id?: number;
  departement_id?: number;
  equipe_id?: number;
  poste_id?: number;
  type_horaire_id?: number;
  include_deviations?: boolean;
}

export async function getPlanningMeta(): Promise<PlanningMeta> {
  return apiFetch<PlanningMeta>("/planning/meta");
}

export interface AssignmentConflict {
  code: string;
  detail: string;
  context: Record<string, unknown>;
}

export interface AssignmentCheckResponse {
  has_conflicts: boolean;
  conflicts: AssignmentConflict[];
}

export interface AssignmentCheckPayload {
  user_id: number;
  date: string;
  demi_journee: DemiJournee;
  type_horaire_id: number;
  statut?: AssignmentStatut;
  heure_debut?: string | null;
  heure_fin?: string | null;
  assignment_id?: number | null;
  replace_mode?: "auto" | "add" | "replace";
}

export interface CreateAssignmentPayload {
  user_id: number;
  date: string;
  date_fin?: string | null;
  demi_journee: DemiJournee;
  type_horaire_id: number;
  plan_journalier_id?: number | null;
  equipe_id?: number | null;
  equipe_poste_id?: number | null;
  poste_id?: number | null;
  heure_debut?: string | null;
  heure_fin?: string | null;
  statut?: AssignmentStatut;
  replace_existing?: boolean;
  check_conflicts?: boolean;
  override?: boolean;
  override_reason?: string | null;
  description?: string | null;
}

export interface UpdateAssignmentPayload {
  type_horaire_id?: number;
  plan_journalier_id?: number | null;
  apply_to_group?: boolean;
  statut?: AssignmentStatut;
  date_debut?: string | null;
  date_fin?: string | null;
  heure_debut?: string | null;
  heure_fin?: string | null;
  check_conflicts?: boolean;
  override?: boolean;
  override_reason?: string | null;
  description?: string | null;
}

export interface AssignmentOut extends PlanningCellAssignment {
  user_id: number;
  cell_assignments?: PlanningCellAssignment[] | null;
  affected_assignments?: PlanningCellAssignment[] | null;
}

export interface BulkCreateAssignmentPayload {
  user_id: number;
  date_debut: string;
  date_fin: string;
  demi_journees?: DemiJournee[];
  type_horaire_id: number;
  plan_journalier_id?: number | null;
  heure_debut?: string | null;
  heure_fin?: string | null;
  ecraser_existants: boolean;
  mode?: "per_day" | "continuous";
  description?: string | null;
}

export interface BulkCreateAssignmentResult {
  created: number;
  updated: number;
  skipped: number;
  assignments: AssignmentOut[];
}

export async function getPlanningGrid(
  params: GetPlanningGridParams = {},
): Promise<PlanningGrid> {
  const query = new URLSearchParams();

  if (params.date !== undefined) query.set("date", params.date);
  if (params.period !== undefined) query.set("period", params.period);
  if (params.start_date !== undefined) query.set("start_date", params.start_date);
  if (params.end_date !== undefined) query.set("end_date", params.end_date);
  if (params.service_id !== undefined) query.set("service_id", String(params.service_id));
  if (params.departement_id !== undefined) {
    query.set("departement_id", String(params.departement_id));
  }
  if (params.equipe_id !== undefined) query.set("equipe_id", String(params.equipe_id));
  if (params.poste_id !== undefined) query.set("poste_id", String(params.poste_id));
  if (params.type_horaire_id !== undefined) {
    query.set("type_horaire_id", String(params.type_horaire_id));
  }
  if (params.include_deviations !== undefined) {
    query.set("include_deviations", String(params.include_deviations));
  }

  const qs = query.toString();
  const path = qs ? `/planning/departement?${qs}` : "/planning/departement";
  return apiFetch<PlanningGrid>(path);
}

export async function getUserDeviations(params: {
  user_id: number;
  date_debut: string;
  date_fin: string;
}): Promise<PlanningDeviation[]> {
  const query = new URLSearchParams({
    user_id: String(params.user_id),
    date_debut: params.date_debut,
    date_fin: params.date_fin,
  });
  return apiFetch<PlanningDeviation[]>(`/planning/deviations?${query.toString()}`);
}

export async function checkAssignmentConflicts(
  payload: AssignmentCheckPayload,
): Promise<AssignmentCheckResponse> {
  return apiFetch<AssignmentCheckResponse>("/assignments/check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createAssignment(
  payload: CreateAssignmentPayload,
): Promise<AssignmentOut> {
  return apiFetch<AssignmentOut>("/assignments", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAssignment(
  id: number,
  payload: UpdateAssignmentPayload,
): Promise<AssignmentOut> {
  return apiFetch<AssignmentOut>(`/assignments/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteAssignment(
  id: number,
  options?: { deleteGroup?: boolean },
): Promise<void> {
  const qs = options?.deleteGroup ? "?delete_group=true" : "";
  await apiFetch<void>(`/assignments/${id}${qs}`, {
    method: "DELETE",
  });
}

export async function bulkCreateAssignments(
  payload: BulkCreateAssignmentPayload,
): Promise<BulkCreateAssignmentResult> {
  return apiFetch<BulkCreateAssignmentResult>("/assignments/bulk", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
