import { apiFetch } from "./api";

export interface SuiviTypeHoraireCompteur {
  type_horaire_id: number;
  type_horaire_code: string;
  type_horaire_nom: string;
  type_horaire_couleur: string;
  est_heure_repos: boolean;
  heures: number;
  minutes: number;
  jours: number;
  creneaux: number;
}

export interface SuiviAgentHS {
  saisies: number;
  depassement_hebdo: number;
  total: number;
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
  total_heures: number;
  jours_travailles: number;
  hs: SuiviAgentHS;
  compteurs: SuiviTypeHoraireCompteur[];
}

export interface SuiviEquipeHeures {
  equipe_id: number | null;
  equipe_nom: string;
  nb_agents: number;
  heures_travaillees: number;
  heures_repos: number;
  total_heures: number;
  hs_total: number;
}

export interface SuiviTotaux {
  nb_agents: number;
  heures_travaillees: number;
  heures_repos: number;
  total_heures: number;
  hs_saisies: number;
  hs_depassement_hebdo: number;
  hs_total: number;
}

export interface SuiviHeuresResponse {
  periode: {
    start: string;
    end: string;
  };
  seuil_hebdo_heures: number;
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
  type_horaire_id?: number;
  seuil_hebdo_heures?: number;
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
  if (params.type_horaire_id !== undefined) {
    query.set("type_horaire_id", String(params.type_horaire_id));
  }
  if (params.seuil_hebdo_heures !== undefined) {
    query.set("seuil_hebdo_heures", String(params.seuil_hebdo_heures));
  }

  const qs = query.toString();
  const path = qs ? `/suivi/heures?${qs}` : "/suivi/heures";
  return apiFetch<SuiviHeuresResponse>(path);
}
