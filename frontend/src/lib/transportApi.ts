import { type PaginatedResponse } from "./adminApi";
import { apiFetch } from "./api";

export type { PaginatedResponse };

export type DirectionTrajet = "vers_centrale" | "vers_domicile";

export type AffectationAgentArretStatus = "active" | "upcoming" | "past";

export interface ArretNavette {
  id: number;
  nom: string;
  adresse: string | null;
  service_id: number;
  service_nom: string | null;
  service_code: string;
  actif: boolean;
  created_at: string;
  updated_at: string;
}

export interface ArretNavetteCreate {
  nom: string;
  adresse?: string | null;
  service_id: number;
  actif?: boolean;
}

export interface ArretNavetteUpdate {
  nom?: string;
  adresse?: string | null;
  service_id?: number;
  actif?: boolean;
}

export interface ListArretsNavetteParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  actif?: boolean;
}

export interface TrajetArretDetail {
  id: number;
  nom: string;
  actif: boolean;
  ordre: number;
  temps_precedent_minutes: number;
}

export interface TrajetArretInput {
  arret_navette_id: number;
  ordre?: number;
  temps_precedent_minutes: number;
}

export interface TrajetHoraireInput {
  heure_sur_site: string;
  heure_depart_theorique?: string | null;
}

export interface TrajetArretPassage {
  arret_navette_id: number;
  arret_nom: string;
  ordre: number;
  heure_passage: string;
}

export interface TrajetHoraire {
  id: number | null;
  heure_sur_site: string;
  heure_depart_theorique: string | null;
  heure_depart_calculee: string;
  heure_depart_effective: string;
  is_manual_override: boolean;
  inherited_from_parent: boolean;
  heure_correspondance: string | null;
  passages_arrets: TrajetArretPassage[];
}

export interface TrajetParentSummary {
  id: number;
  nom: string;
  actif: boolean;
}

export interface TrajetEnfantSummary {
  id: number;
  nom: string;
  actif: boolean;
}

export interface Trajet {
  id: number;
  nom: string;
  direction: DirectionTrajet;
  heure_depart: string | null;
  arrets_ordonnes: number[];
  arrets_details: TrajetArretDetail[];
  service_id: number;
  service_nom: string | null;
  parent_trajet_id: number | null;
  parent_trajet_nom: string | null;
  parent_trajet_ids: number[];
  parents: TrajetParentSummary[];
  enfants: TrajetEnfantSummary[];
  temps_vers_service_minutes: number;
  duree_totale_minutes: number;
  horaires: TrajetHoraire[];
  horaires_effectifs: TrajetHoraire[];
  actif: boolean;
  created_at: string;
  updated_at: string;
}

export interface TrajetCreate {
  nom: string;
  direction: DirectionTrajet;
  heure_depart?: string | null;
  arrets_ordonnes?: number[];
  arrets?: TrajetArretInput[];
  horaires?: TrajetHoraireInput[];
  parent_trajet_id?: number | null;
  parent_trajet_ids?: number[] | null;
  temps_vers_service_minutes?: number;
  service_id: number;
  actif?: boolean;
}

export interface TrajetUpdate {
  nom?: string;
  direction?: DirectionTrajet;
  heure_depart?: string | null;
  arrets_ordonnes?: number[];
  arrets?: TrajetArretInput[];
  horaires?: TrajetHoraireInput[];
  parent_trajet_id?: number | null;
  parent_trajet_ids?: number[] | null;
  temps_vers_service_minutes?: number;
  service_id?: number;
  actif?: boolean;
}

export interface ListTrajetsParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  direction?: DirectionTrajet;
  actif?: boolean;
}

export interface AffectationAgentArret {
  id: number;
  user_id: number;
  user_matricule: string | null;
  user_nom: string | null;
  user_prenom: string | null;
  arret_navette_id: number;
  arret_navette_nom: string;
  service_id: number | null;
  service_nom: string | null;
  date_debut: string;
  date_fin: string | null;
  status: AffectationAgentArretStatus;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AffectationAgentArretCreate {
  user_id: number;
  arret_navette_id: number;
  date_debut: string;
  date_fin?: string | null;
  close_previous?: boolean;
}

export interface AffectationAgentArretUpdate {
  arret_navette_id?: number;
  date_debut?: string;
  date_fin?: string | null;
}

export interface ListAffectationsAgentArretParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  arret_navette_id?: number;
  user_id?: number;
  status?: AffectationAgentArretStatus;
}

export type TypeTransport = "aller" | "retour";

export type TransportStatut = "planifie" | "confirme" | "annule";

export interface TransportItem {
  id: number;
  user_id: number;
  user_matricule: string | null;
  user_nom: string | null;
  user_prenom: string | null;
  equipe_id: number | null;
  equipe_nom: string | null;
  service_id: number;
  service_nom: string | null;
  date: string;
  type: TypeTransport;
  arret_navette_id: number;
  arret_navette_nom: string;
  trajet_id: number | null;
  trajet_nom: string | null;
  statut: TransportStatut;
  heure_estimee: string | null;
  heure_sur_site?: string | null;
  display_date?: string | null;
  display_demi_journee?: "07-19" | "19-07" | null;
  is_manual: boolean;
  commentaire: string | null;
  created_at: string;
  updated_at: string;
}

export interface ListTransportsParams {
  service_id?: number;
  equipe_id?: number;
  user_id?: number;
  arret_navette_id?: number;
  type?: TypeTransport;
  statut?: TransportStatut;
  date_debut?: string;
  date_fin?: string;
}

export interface TransportGenerateRequest {
  service_id: number;
  date_debut: string;
  date_fin: string;
  equipe_ids?: number[] | null;
  conserver_modifications?: boolean;
  dry_run?: boolean;
}

export interface TransportGenerateResult {
  service_id: number;
  date_debut: string;
  date_fin: string;
  dry_run: boolean;
  to_create: number;
  to_update: number;
  to_delete: number;
  preserved: number;
  skipped_no_arret: number;
  skipped_no_trajet?: number;
  unmatched_samples?: string[];
  total_targeted: number;
}

export interface TransportCreate {
  user_id: number;
  service_id: number;
  date: string;
  type: TypeTransport;
  arret_navette_id: number;
  trajet_id?: number | null;
  statut?: TransportStatut;
  heure_estimee?: string | null;
  heure_sur_site?: string | null;
  display_date?: string | null;
  display_demi_journee?: "07-19" | "19-07" | null;
  commentaire?: string | null;
}

export interface TransportUpdate {
  arret_navette_id?: number;
  trajet_id?: number | null;
  statut?: TransportStatut;
  heure_estimee?: string | null;
  heure_sur_site?: string | null;
  display_date?: string | null;
  display_demi_journee?: "07-19" | "19-07" | null;
  commentaire?: string | null;
}

export type AutoGenerateFrequency = "daily" | "every_12h" | "every_6h" | "weekly";

export interface TransportConfig {
  id: number | null;
  service_id: number;
  service_code: string | null;
  service_nom: string | null;
  service_fuseau_horaire?: string;
  email_transporteur: string | null;
  email_interne: string | null;
  actif: boolean;
  auto_generate_enabled?: boolean;
  auto_generate_frequency?: AutoGenerateFrequency;
  auto_generate_time?: string;
  auto_generate_weekday?: number | null;
  horizon_mois?: number;
  purge_previous_months?: boolean;
  last_auto_generated_at?: string | null;
  last_auto_generate_summary?: string | null;
  next_auto_generate_at?: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TransportConfigUpsert {
  email_transporteur?: string | null;
  email_interne?: string | null;
  actif?: boolean;
  auto_generate_enabled?: boolean;
  auto_generate_frequency?: AutoGenerateFrequency;
  auto_generate_time?: string;
  auto_generate_weekday?: number | null;
  horizon_mois?: number;
  purge_previous_months?: boolean;
}

export interface TransportAutoGenerateRunRequest {
  service_id?: number | null;
  conserver_modifications?: boolean;
}

export interface TransportAutoGenerateServiceResult {
  service_id: number;
  service_nom: string;
  date_debut: string;
  date_fin: string;
  purged_old: number;
  to_create: number;
  to_update: number;
  to_delete: number;
  preserved: number;
  skipped_no_arret: number;
  skipped_no_trajet: number;
  unmatched_samples: string[];
  total_targeted: number;
  last_auto_generated_at: string;
  summary: string;
}

export interface TransportAutoGenerateRunResult {
  results: TransportAutoGenerateServiceResult[];
}

function buildQueryString(
  params: Record<string, string | number | boolean | null | undefined>,
): string {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    searchParams.set(key, String(value));
  }
  const query = searchParams.toString();
  return query ? `?${query}` : "";
}

// ---------------------------------------------------------------------------
// Arrêts navette
// ---------------------------------------------------------------------------

export async function listArretsNavette(
  params: ListArretsNavetteParams = {},
): Promise<PaginatedResponse<ArretNavette>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    actif: params.actif,
  });
  return apiFetch<PaginatedResponse<ArretNavette>>(`/admin/arrets-navette${qs}`);
}

export async function createArretNavette(payload: ArretNavetteCreate): Promise<ArretNavette> {
  return apiFetch<ArretNavette>("/admin/arrets-navette", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateArretNavette(
  id: number,
  payload: ArretNavetteUpdate,
): Promise<ArretNavette> {
  return apiFetch<ArretNavette>(`/admin/arrets-navette/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteArretNavette(id: number): Promise<void> {
  return apiFetch<void>(`/admin/arrets-navette/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Trajets
// ---------------------------------------------------------------------------

export async function listTrajets(
  params: ListTrajetsParams = {},
): Promise<PaginatedResponse<Trajet>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    direction: params.direction,
    actif: params.actif,
  });
  return apiFetch<PaginatedResponse<Trajet>>(`/admin/trajets${qs}`);
}

export async function createTrajet(payload: TrajetCreate): Promise<Trajet> {
  return apiFetch<Trajet>("/admin/trajets", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateTrajet(id: number, payload: TrajetUpdate): Promise<Trajet> {
  return apiFetch<Trajet>(`/admin/trajets/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteTrajet(id: number): Promise<void> {
  return apiFetch<void>(`/admin/trajets/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Affectations Agents -> Arrêts
// ---------------------------------------------------------------------------

export async function listAffectationsAgentArret(
  params: ListAffectationsAgentArretParams = {},
): Promise<PaginatedResponse<AffectationAgentArret>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    arret_navette_id: params.arret_navette_id,
    user_id: params.user_id,
    status: params.status,
  });
  return apiFetch<PaginatedResponse<AffectationAgentArret>>(
    `/admin/affectations/agent-arret${qs}`,
  );
}

export async function createAffectationAgentArret(
  payload: AffectationAgentArretCreate,
): Promise<AffectationAgentArret> {
  return apiFetch<AffectationAgentArret>("/admin/affectations/agent-arret", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAffectationAgentArret(
  id: number,
  payload: AffectationAgentArretUpdate,
): Promise<AffectationAgentArret> {
  return apiFetch<AffectationAgentArret>(`/admin/affectations/agent-arret/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteAffectationAgentArret(id: number): Promise<void> {
  return apiFetch<void>(`/admin/affectations/agent-arret/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Configuration emails transport par service
// ---------------------------------------------------------------------------

export async function listTransportConfigs(): Promise<TransportConfig[]> {
  return apiFetch<TransportConfig[]>("/admin/transport/config");
}

export async function upsertTransportConfig(
  serviceId: number,
  payload: TransportConfigUpsert,
): Promise<TransportConfig> {
  return apiFetch<TransportConfig>(`/admin/transport/config/${serviceId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function runAutoGenerateTransports(
  payload: TransportAutoGenerateRunRequest = {},
): Promise<TransportAutoGenerateRunResult> {
  return apiFetch<TransportAutoGenerateRunResult>("/admin/transport/auto-generate/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// Planning Transport (génération & opérations)
// ---------------------------------------------------------------------------

export async function listTransports(
  params: ListTransportsParams = {},
): Promise<TransportItem[]> {
  const qs = buildQueryString({
    service_id: params.service_id,
    equipe_id: params.equipe_id,
    user_id: params.user_id,
    arret_navette_id: params.arret_navette_id,
    type: params.type,
    statut: params.statut,
    date_debut: params.date_debut,
    date_fin: params.date_fin,
  });
  return apiFetch<TransportItem[]>(`/transport${qs}`);
}

export async function generateTransports(
  payload: TransportGenerateRequest,
): Promise<TransportGenerateResult> {
  return apiFetch<TransportGenerateResult>("/transport/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createTransport(payload: TransportCreate): Promise<TransportItem> {
  return apiFetch<TransportItem>("/transport", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateTransport(
  id: number,
  payload: TransportUpdate,
): Promise<TransportItem> {
  return apiFetch<TransportItem>(`/transport/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteTransport(id: number): Promise<void> {
  return apiFetch<void>(`/transport/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Listes journalières de transport regroupées
// ---------------------------------------------------------------------------

export interface DailyTransportPassenger {
  transport_id: number;
  user_id: number;
  matricule: string;
  nom: string;
  prenom: string;
  equipe_nom: string | null;
  statut: TransportStatut;
  heure_estimee: string | null;
  is_manual: boolean;
  commentaire: string | null;
}

export interface DailyTransportArret {
  arret_navette_id: number;
  arret_nom: string;
  ordre: number;
  heure_passage: string | null;
  passagers: DailyTransportPassenger[];
}

export interface DailyTransportTrajet {
  trajet_id: number | null;
  trajet_nom: string;
  direction: DirectionTrajet;
  heure_depart: string | null;
  is_child: boolean;
  parent_trajet_ids: number[];
  correspondance_count: number;
  correspondance_sources: string[];
  total_passagers: number;
  arrets: DailyTransportArret[];
}

export interface DailyTransportSlot {
  type: TypeTransport;
  direction: DirectionTrajet;
  heure_sur_site: string | null;
  is_past?: boolean;
  total_passagers: number;
  trajets: DailyTransportTrajet[];
}

export interface DailyTransportDay {
  date: string;
  temporal_status?: "past" | "today" | "future";
  total_passagers: number;
  creneaux: DailyTransportSlot[];
}

export interface GetDailyTransportListsParams {
  service_id?: number;
  departement_id?: number;
  equipe_id?: number;
  poste_id?: number;
  user_id?: number;
  date_debut?: string;
  date_fin?: string;
}

export async function getDailyTransportLists(
  params: GetDailyTransportListsParams = {},
): Promise<DailyTransportDay[]> {
  const qs = buildQueryString({
    service_id: params.service_id,
    departement_id: params.departement_id,
    equipe_id: params.equipe_id,
    poste_id: params.poste_id,
    user_id: params.user_id,
    date_debut: params.date_debut,
    date_fin: params.date_fin,
  });
  return apiFetch<DailyTransportDay[]>(`/transport/daily-lists${qs}`);
}
