import { apiFetch } from "./api";
import type { ShiftTypeCategorie } from "./adminApi";

export interface SuiviTypeHoraireCompteur {
  type_horaire_id: number;
  type_horaire_code: string;
  type_horaire_nom: string;
  type_horaire_couleur: string;
  categorie?: ShiftTypeCategorie;
  est_heure_repos: boolean;
  heures: number;
  minutes: number;
  jours: number;
  creneaux: number;
}

export interface SuiviAgentHeures {
  user_id: number;
  matricule: string;
  nom: string;
  prenom: string;
  service_id: number | null;
  service_nom: string | null;
  departement_id: number | null;
  departement_nom: string | null;
  equipe_id: number | null;
  equipe_nom: string | null;
  heures_travaillees: number;
  heures_repos: number;
  heures_astreinte?: number;
  total_heures: number;
  jours_travailles: number;
  compteurs: SuiviTypeHoraireCompteur[];
}

export interface SuiviEquipeHeures {
  equipe_id: number | null;
  equipe_nom: string;
  nb_agents: number;
  heures_travaillees: number;
  heures_repos: number;
  heures_astreinte?: number;
  total_heures: number;
}

export interface SuiviTotaux {
  nb_agents: number;
  heures_travaillees: number;
  heures_repos: number;
  heures_astreinte?: number;
  total_heures: number;
}

export interface SuiviHeuresResponse {
  periode: {
    start: string;
    end: string;
  };
  agents: SuiviAgentHeures[];
  par_equipe: SuiviEquipeHeures[];
  par_type_horaire: SuiviTypeHoraireCompteur[];
  totaux: SuiviTotaux;
}

export interface GetSuiviHeuresParams {
  start_date?: string;
  end_date?: string;
  service_id?: number;
  departement_id?: number;
  equipe_id?: number;
  user_id?: number;
  user_ids?: number[];
  type_horaire_id?: number;
  categorie?: ShiftTypeCategorie;
}

export async function getSuiviHeures(
  params: GetSuiviHeuresParams = {},
): Promise<SuiviHeuresResponse> {
  const query = new URLSearchParams();

  if (params.start_date) query.set("start_date", params.start_date);
  if (params.end_date) query.set("end_date", params.end_date);
  if (params.service_id !== undefined) query.set("service_id", String(params.service_id));
  if (params.departement_id !== undefined) {
    query.set("departement_id", String(params.departement_id));
  }
  if (params.equipe_id !== undefined) query.set("equipe_id", String(params.equipe_id));
  if (params.user_id !== undefined) query.set("user_id", String(params.user_id));
  if (params.user_ids && params.user_ids.length > 0) {
    for (const id of params.user_ids) {
      query.append("user_ids", String(id));
    }
  }
  if (params.type_horaire_id !== undefined) {
    query.set("type_horaire_id", String(params.type_horaire_id));
  }
  if (params.categorie) {
    query.set("categorie", params.categorie);
  }

  const qs = query.toString();
  const path = qs ? `/suivi/heures?${qs}` : "/suivi/heures";
  return apiFetch<SuiviHeuresResponse>(path);
}
