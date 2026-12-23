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
  actif: boolean;
  created_at: string;
  updated_at: string;
}

export interface TrajetCreate {
  nom: string;
  direction: DirectionTrajet;
  heure_depart?: string | null;
  arrets_ordonnes: number[];
  service_id: number;
  actif?: boolean;
}

export interface TrajetUpdate {
  nom?: string;
  direction?: DirectionTrajet;
  heure_depart?: string | null;
  arrets_ordonnes?: number[];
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

export interface TransportConfig {
  id: number | null;
  service_id: number;
  service_code: string | null;
  service_nom: string | null;
  email_transporteur: string | null;
  email_interne: string | null;
  actif: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface TransportConfigUpsert {
  email_transporteur: string | null;
  email_interne: string | null;
  actif: boolean;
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
