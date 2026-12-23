import { type PaginatedResponse } from "./adminApi";
import { apiFetch } from "./api";

export type { PaginatedResponse };

export type AffectationAgentChambreStatus = "active" | "upcoming" | "past";

export type MiseABlancStatut = "planifie" | "realise" | "annule";

export interface Chambre {
  id: number;
  nom: string;
  service_id: number;
  service_nom: string | null;
  service_code: string;
  actif: boolean;
  created_at: string;
  updated_at: string;
}

export interface ChambreCreate {
  nom: string;
  service_id: number;
  actif?: boolean;
}

export interface ChambreUpdate {
  nom?: string;
  service_id?: number;
  actif?: boolean;
}

export interface ListChambresParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  actif?: boolean;
}

export interface AffectationAgentChambre {
  id: number;
  user_id: number;
  user_matricule: string | null;
  user_nom: string | null;
  user_prenom: string | null;
  service_id: number | null;
  service_nom: string | null;
  chambre_id: number;
  chambre_nom: string;
  date_debut: string;
  date_fin: string | null;
  status: AffectationAgentChambreStatus;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AffectationAgentChambreCreate {
  user_id: number;
  chambre_id: number;
  date_debut: string;
  date_fin?: string | null;
}

export interface AffectationAgentChambreUpdate {
  chambre_id?: number;
  date_debut?: string;
  date_fin?: string | null;
}

export interface ListAffectationsAgentChambreParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  chambre_id?: number;
  user_id?: number;
  status?: AffectationAgentChambreStatus;
}

export interface MiseABlancItem {
  id: number;
  chambre_id: number;
  chambre_nom: string;
  service_id: number;
  service_nom: string | null;
  user_id: number | null;
  user_matricule: string | null;
  user_nom: string | null;
  user_prenom: string | null;
  date: string;
  statut: MiseABlancStatut;
  is_manual: boolean;
  commentaire: string | null;
  created_at: string;
  updated_at: string;
}

export interface ListMisesABlancParams {
  service_id?: number;
  chambre_id?: number;
  user_id?: number;
  statut?: MiseABlancStatut;
  date_debut?: string;
  date_fin?: string;
}

export interface BaseVieGenerateRequest {
  service_id: number;
  date_debut: string;
  date_fin: string;
  equipe_ids?: number[] | null;
  conserver_modifications?: boolean;
  dry_run?: boolean;
}

export interface BaseVieGenerateResult {
  service_id: number;
  date_debut: string;
  date_fin: string;
  dry_run: boolean;
  to_create: number;
  to_update: number;
  to_delete: number;
  preserved: number;
  skipped_no_chambre: number;
  total_targeted: number;
}

export interface MiseABlancCreate {
  chambre_id: number;
  service_id: number;
  user_id?: number | null;
  date: string;
  statut?: MiseABlancStatut;
  commentaire?: string | null;
}

export interface MiseABlancUpdate {
  chambre_id?: number;
  user_id?: number | null;
  date?: string;
  statut?: MiseABlancStatut;
  commentaire?: string | null;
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
// Chambres (Admin)
// ---------------------------------------------------------------------------

export async function listChambres(
  params: ListChambresParams = {},
): Promise<PaginatedResponse<Chambre>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    actif: params.actif,
  });
  return apiFetch<PaginatedResponse<Chambre>>(`/admin/chambres${qs}`);
}

export async function createChambre(payload: ChambreCreate): Promise<Chambre> {
  return apiFetch<Chambre>("/admin/chambres", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateChambre(
  id: number,
  payload: ChambreUpdate,
): Promise<Chambre> {
  return apiFetch<Chambre>(`/admin/chambres/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteChambre(id: number): Promise<void> {
  return apiFetch<void>(`/admin/chambres/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Affectations Agents -> Chambres (Admin)
// ---------------------------------------------------------------------------

export async function listAffectationsAgentChambre(
  params: ListAffectationsAgentChambreParams = {},
): Promise<PaginatedResponse<AffectationAgentChambre>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    chambre_id: params.chambre_id,
    user_id: params.user_id,
    status: params.status,
  });
  return apiFetch<PaginatedResponse<AffectationAgentChambre>>(
    `/admin/affectations/agent-chambre${qs}`,
  );
}

export async function createAffectationAgentChambre(
  payload: AffectationAgentChambreCreate,
): Promise<AffectationAgentChambre> {
  return apiFetch<AffectationAgentChambre>("/admin/affectations/agent-chambre", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAffectationAgentChambre(
  id: number,
  payload: AffectationAgentChambreUpdate,
): Promise<AffectationAgentChambre> {
  return apiFetch<AffectationAgentChambre>(`/admin/affectations/agent-chambre/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteAffectationAgentChambre(id: number): Promise<void> {
  return apiFetch<void>(`/admin/affectations/agent-chambre/${id}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Mises à blanc (génération & opérations)
// ---------------------------------------------------------------------------

export async function listMisesABlanc(
  params: ListMisesABlancParams = {},
): Promise<MiseABlancItem[]> {
  const qs = buildQueryString({
    service_id: params.service_id,
    chambre_id: params.chambre_id,
    user_id: params.user_id,
    statut: params.statut,
    date_debut: params.date_debut,
    date_fin: params.date_fin,
  });
  return apiFetch<MiseABlancItem[]>(`/base-vie/mises-a-blanc${qs}`);
}

export async function generateMisesABlanc(
  payload: BaseVieGenerateRequest,
): Promise<BaseVieGenerateResult> {
  return apiFetch<BaseVieGenerateResult>("/base-vie/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createMiseABlanc(
  payload: MiseABlancCreate,
): Promise<MiseABlancItem> {
  return apiFetch<MiseABlancItem>("/base-vie/mises-a-blanc", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateMiseABlanc(
  id: number,
  payload: MiseABlancUpdate,
): Promise<MiseABlancItem> {
  return apiFetch<MiseABlancItem>(`/base-vie/mises-a-blanc/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteMiseABlanc(id: number): Promise<void> {
  return apiFetch<void>(`/base-vie/mises-a-blanc/${id}`, {
    method: "DELETE",
  });
}
