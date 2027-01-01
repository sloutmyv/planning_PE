import { apiFetch, ApiError, type AccesPlanning, type UserRole } from "./api";

export type { AccesPlanning };

export type UserStatut = "encadrant" | "maitrise" | "executant";
export type TypeAgent = "enercal" | "externe";

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export async function fetchAllPages<T>(
  fetcher: (page: number, pageSize: number) => Promise<PaginatedResponse<T>>,
  pageSize = 200,
  maxPages = 25,
): Promise<T[]> {
  const safePageSize = Math.min(Math.max(pageSize, 1), 200);
  const first = await fetcher(1, safePageSize);
  const items: T[] = [...first.items];
  const lastPage = Math.min(first.pages || 1, maxPages);
  for (let page = 2; page <= lastPage; page += 1) {
    const next = await fetcher(page, safePageSize);
    items.push(...next.items);
  }
  return items;
}

export interface SetupStatus {
  services: number;
  departements: number;
  equipes: number;
  postes: number;
  equipe_postes: number;
  agents: number;
  affectations_agent_poste: number;
  types_horaire: number;
  types_horaire_roulement: number;
  plans_journalier: number;
  plans_journalier_roulement: number;
  plans_roulement: number;
}

export interface DeletionLinkItem {
  id: number;
  label: string;
}

export interface DeletionLinkGroup {
  type: string;
  label: string;
  count: number;
  items: DeletionLinkItem[];
}

export interface DeletionBlockContext {
  entity: string;
  entity_id: number;
  can_close: boolean;
  links: DeletionLinkGroup[];
}

export function extractDeletionBlockContext(err: unknown): DeletionBlockContext | null {
  if (!(err instanceof ApiError) || err.status !== 409 || err.code !== "CONFLICT_IN_USE") {
    return null;
  }
  const ctx = err.context;
  if (!ctx || !Array.isArray(ctx.links)) {
    return null;
  }
  return ctx as unknown as DeletionBlockContext;
}

export interface Service {
  id: number;
  code: string;
  nom: string;
  fuseau_horaire: string;
  adresse: string | null;
  created_at: string;
  updated_at: string;
}

export interface ServicePayload {
  code: string;
  nom: string;
  fuseau_horaire: string;
  adresse: string | null;
}

export interface Departement {
  id: number;
  code: string;
  nom: string;
  service_id: number;
  service_nom: string | null;
  ordre: number;
  date_cloture: string | null;
  created_at: string;
  updated_at: string;
}

export interface DepartementPayload {
  code: string;
  nom: string;
  service_id: number;
  ordre: number;
  date_cloture: string | null;
}

export interface ManagerOption {
  id: number;
  matricule: string;
  nom: string;
  prenom: string;
}

export interface Team {
  id: number;
  nom: string;
  description: string | null;
  departement_id: number;
  departement_nom: string | null;
  service_id?: number | null;
  service_nom?: string | null;
  ordre: number;
  couleur: string | null;
  manager_id: number | null;
  manager_nom: string | null;
  manager_ids?: number[];
  managers?: ManagerOption[];
  effectif_cible: number | null;
  postes_count: number;
  agents_count: number;
  created_at: string;
  updated_at: string;
}

export interface TeamPayload {
  nom: string;
  description: string | null;
  departement_id: number;
  ordre: number;
  couleur: string | null;
  manager_id: number | null;
  manager_ids?: number[];
  effectif_cible: number | null;
}

export interface TeamCompositionAgent {
  affectation_id: number;
  user_id: number;
  matricule: string;
  nom: string;
  prenom: string;
  role: UserRole;
  date_debut: string;
  date_fin: string | null;
  active: boolean;
  is_vacant_placeholder?: boolean;
}

export interface TeamCompositionPlan {
  affectation_id: number;
  plan_roulement_id: number;
  nom: string;
  duree_semaines: number;
  date_debut: string;
  date_fin: string | null;
  active: boolean;
}

export type TypeJourFerie = "date_annuel" | "chome_specifique";

export interface JourFerie {
  id: number;
  nom: string;
  jour: number | null;
  mois: number | null;
  date: string | null;
  type: TypeJourFerie;
  service_id: number | null;
  service_nom: string | null;
  synced_assignments?: number;
  created_at: string;
  updated_at: string;
}

export interface JourFeriePayload {
  nom: string;
  jour: number | null;
  mois: number | null;
  date: string | null;
  type: TypeJourFerie;
  service_id: number | null;
}

export interface ListJoursFeriesParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  type?: TypeJourFerie;
  include_global?: boolean;
}

export interface TeamCompositionPoste {
  id: number;
  poste_id: number;
  nom: string;
  ordre: number;
  appliquer_jours_feries: boolean;
  agents: TeamCompositionAgent[];
  agents_historique: TeamCompositionAgent[];
  plans_roulement: TeamCompositionPlan[];
  plans_roulement_historique: TeamCompositionPlan[];
  jours_feries?: JourFerie[];
}

export interface TeamCompositionUnassignedAgent {
  id: number;
  matricule: string;
  nom: string;
  prenom: string;
  role: UserRole;
}

export interface TeamComposition {
  team: Team;
  postes: TeamCompositionPoste[];
  unassigned_agents: TeamCompositionUnassignedAgent[];
}

export interface AssignAgentPayload {
  user_id: number;
  date_debut: string;
  date_fin: string | null;
}

export interface UpdateAssignmentPayload {
  date_debut?: string;
  date_fin?: string | null;
}

export interface AssignPlanPayload {
  plan_roulement_id: number;
  date_debut: string;
  date_fin: string | null;
}

export interface Poste {
  id: number;
  nom: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface PostePayload {
  nom: string;
  description: string | null;
}

export interface Agent {
  id: number;
  matricule: string;
  nom: string;
  prenom: string;
  email: string | null;
  telephone: string | null;
  role: UserRole;
  statut: UserStatut;
  type_agent: TypeAgent;
  acces_planning: AccesPlanning;
  date_depart: string | null;
  service_id: number | null;
  service_nom: string | null;
  departement_id: number | null;
  departement_nom: string | null;
  equipe_id: number | null;
  equipe_nom: string | null;
  is_local_account: boolean;
  is_active: boolean;
  is_vacant_placeholder?: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentAffectation {
  id: number;
  equipe_id: number;
  equipe_nom: string;
  departement_id: number;
  departement_nom: string;
  service_id: number;
  service_nom: string;
  equipe_poste_id: number;
  poste_id: number;
  poste_nom: string;
  date_debut: string;
  date_fin: string | null;
  active: boolean;
}

export interface AgentTransferPayload {
  service_id: number;
  departement_id: number | null;
  equipe_id: number | null;
  equipe_poste_id?: number | null;
  poste_id: number | null;
  date_effet: string;
}

export interface AgentTransferResult {
  agent: Agent;
  closed_affectations: number;
  created_affectation_id: number | null;
  effective_immediately: boolean;
}

export interface AgentPayload {
  matricule: string;
  nom: string;
  prenom: string;
  email: string | null;
  telephone: string | null;
  role: UserRole;
  statut: UserStatut;
  type_agent: TypeAgent;
  date_depart: string | null;
  service_id: number | null;
  departement_id: number | null;
  equipe_id: number | null;
  is_active: boolean;
}

export interface ListServicesParams {
  page?: number;
  page_size?: number;
  search?: string;
}

export interface ListDepartementsParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  include_closed?: boolean;
}

export interface ListEquipesParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  departement_id?: number;
}

export interface ListPostesParams {
  page?: number;
  page_size?: number;
  search?: string;
}

export interface ListAgentsParams {
  page?: number;
  page_size?: number;
  search?: string;
  include_departed?: boolean;
  statut?: UserStatut;
  type_agent?: TypeAgent;
  role?: UserRole;
  service_id?: number;
  departement_id?: number;
  equipe_id?: number;
}

export type ShiftTypeCategorie = "travail" | "repos" | "astreinte";

export interface ShiftType {
  id: number;
  code: string;
  nom: string;
  couleur: string;
  utilisable_dans_roulement: boolean;
  categorie?: ShiftTypeCategorie;
  est_heure_repos?: boolean;
  created_at: string;
  updated_at: string;
}

export interface ShiftTypePayload {
  code: string;
  nom: string;
  couleur: string;
  utilisable_dans_roulement: boolean;
  categorie?: ShiftTypeCategorie;
  est_heure_repos?: boolean;
}

export interface ListTypesHoraireParams {
  page?: number;
  page_size?: number;
  search?: string;
  utilisable_dans_roulement?: boolean;
  categorie?: ShiftTypeCategorie;
}

export interface PlanJournalier {
  id: number;
  nom: string;
  description: string | null;
  type_horaire_id: number;
  type_horaire_code: string | null;
  type_horaire_nom: string | null;
  type_horaire_couleur: string | null;
  type_horaire_utilisable_dans_roulement: boolean;
  heure_debut: string;
  heure_fin: string;
  pause_debut?: string | null;
  pause_fin?: string | null;
  duree_pause_minutes?: number;
  duree_travail_minutes?: number;
  service_id: number;
  service_code: string | null;
  service_nom: string | null;
  created_at: string;
  updated_at: string;
}

export interface PlanJournalierPayload {
  nom: string;
  description: string | null;
  type_horaire_id: number;
  heure_debut: string;
  heure_fin: string;
  pause_debut: string | null;
  pause_fin: string | null;
  service_id: number;
}

export interface ListPlansJournalierParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
  type_horaire_id?: number;
  utilisable_dans_roulement?: boolean;
}

export interface SequenceJour {
  jour: number;
  plan_journalier_ids: number[];
}

export interface SequenceSemaine {
  semaine: number;
  jours: SequenceJour[];
}

export interface PlanRoulement {
  id: number;
  nom: string;
  description: string | null;
  duree_semaines: number;
  est_quart: boolean;
  sequence: SequenceSemaine[];
  service_id: number;
  service_nom: string | null;
  created_at: string;
  updated_at: string;
}

export interface PlanRoulementPayload {
  nom: string;
  description: string | null;
  duree_semaines: number;
  est_quart?: boolean;
  sequence: SequenceSemaine[];
  service_id: number;
}

export interface ListPlansRoulementParams {
  page?: number;
  page_size?: number;
  search?: string;
  service_id?: number;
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

export async function getSetupStatus(): Promise<SetupStatus> {
  return apiFetch<SetupStatus>("/admin/setup-status");
}

export async function listServices(
  params: ListServicesParams = {},
): Promise<PaginatedResponse<Service>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
  });
  return apiFetch<PaginatedResponse<Service>>(`/admin/services${qs}`);
}

export async function createService(payload: ServicePayload): Promise<Service> {
  return apiFetch<Service>("/admin/services", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateService(id: number, payload: ServicePayload): Promise<Service> {
  return apiFetch<Service>(`/admin/services/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteService(id: number): Promise<void> {
  return apiFetch<void>(`/admin/services/${id}`, {
    method: "DELETE",
  });
}

export async function detachServiceLinks(
  id: number,
  targetServiceId: number,
): Promise<void> {
  return apiFetch<void>(`/admin/services/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({ target_service_id: targetServiceId }),
  });
}

export async function listDepartements(
  params: ListDepartementsParams = {},
): Promise<PaginatedResponse<Departement>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    include_closed: params.include_closed,
  });
  return apiFetch<PaginatedResponse<Departement>>(`/admin/departements${qs}`);
}

export async function createDepartement(payload: DepartementPayload): Promise<Departement> {
  return apiFetch<Departement>("/admin/departements", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateDepartement(
  id: number,
  payload: DepartementPayload,
): Promise<Departement> {
  return apiFetch<Departement>(`/admin/departements/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteDepartement(id: number): Promise<void> {
  return apiFetch<void>(`/admin/departements/${id}`, {
    method: "DELETE",
  });
}

export async function detachDepartementLinks(
  id: number,
  targetDepartementId: number,
): Promise<void> {
  return apiFetch<void>(`/admin/departements/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({ target_departement_id: targetDepartementId }),
  });
}

export async function listTeamManagers(): Promise<ManagerOption[]> {
  return apiFetch<ManagerOption[]>("/admin/equipes/managers");
}

export async function listEquipes(
  params: ListEquipesParams = {},
): Promise<PaginatedResponse<Team>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    departement_id: params.departement_id,
  });
  return apiFetch<PaginatedResponse<Team>>(`/admin/equipes${qs}`);
}

export async function createEquipe(payload: TeamPayload): Promise<Team> {
  return apiFetch<Team>("/admin/equipes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateEquipe(id: number, payload: TeamPayload): Promise<Team> {
  return apiFetch<Team>(`/admin/equipes/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteEquipe(id: number): Promise<void> {
  return apiFetch<void>(`/admin/equipes/${id}`, {
    method: "DELETE",
  });
}

export async function detachEquipeLinks(
  id: number,
  targetEquipeId: number | null,
): Promise<void> {
  return apiFetch<void>(`/admin/equipes/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({ target_equipe_id: targetEquipeId }),
  });
}

export async function getTeamComposition(teamId: number): Promise<TeamComposition> {
  return apiFetch<TeamComposition>(`/admin/equipes/${teamId}/composition`);
}

export async function attachPosteToTeam(
  teamId: number,
  payload: { poste_id: number; ordre: number; appliquer_jours_feries?: boolean },
): Promise<unknown> {
  return apiFetch<unknown>(`/admin/equipes/${teamId}/postes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface UpdateTeamPosteResult {
  id: number;
  equipe_id: number;
  poste_id: number;
  ordre: number;
  appliquer_jours_feries: boolean;
  synced_assignments: number;
}

export async function updateTeamPoste(
  teamId: number,
  equipePosteId: number,
  payload: { ordre?: number; appliquer_jours_feries?: boolean },
): Promise<UpdateTeamPosteResult> {
  return apiFetch<UpdateTeamPosteResult>(
    `/admin/equipes/${teamId}/equipe-postes/${equipePosteId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    },
  );
}

export async function updateTeamPosteOrder(
  teamId: number,
  equipePosteId: number,
  ordre: number,
): Promise<UpdateTeamPosteResult> {
  return updateTeamPoste(teamId, equipePosteId, { ordre });
}

export async function detachPosteFromTeam(
  teamId: number,
  equipePosteId: number,
): Promise<void> {
  return apiFetch<void>(`/admin/equipes/${teamId}/equipe-postes/${equipePosteId}`, {
    method: "DELETE",
  });
}

export async function assignAgentToTeamPoste(
  teamId: number,
  equipePosteId: number,
  payload: AssignAgentPayload,
): Promise<unknown> {
  return apiFetch<unknown>(
    `/admin/equipes/${teamId}/equipe-postes/${equipePosteId}/agents`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function updateAgentAssignment(
  teamId: number,
  affectationId: number,
  payload: UpdateAssignmentPayload,
): Promise<unknown> {
  return apiFetch<unknown>(`/admin/equipes/${teamId}/affectations/${affectationId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function removeAgentAssignment(
  teamId: number,
  affectationId: number,
): Promise<void> {
  return apiFetch<void>(`/admin/equipes/${teamId}/affectations/${affectationId}`, {
    method: "DELETE",
  });
}

export async function assignPlanToTeamPoste(
  teamId: number,
  equipePosteId: number,
  payload: AssignPlanPayload,
): Promise<unknown> {
  return apiFetch<unknown>(
    `/admin/equipes/${teamId}/equipe-postes/${equipePosteId}/plans-roulement`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function updatePlanAssignment(
  teamId: number,
  affectationId: number,
  payload: UpdateAssignmentPayload,
): Promise<unknown> {
  return apiFetch<unknown>(`/admin/equipes/${teamId}/affectations-plan/${affectationId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function removePlanAssignment(
  teamId: number,
  affectationId: number,
): Promise<void> {
  return apiFetch<void>(`/admin/equipes/${teamId}/affectations-plan/${affectationId}`, {
    method: "DELETE",
  });
}

export async function listPostes(
  params: ListPostesParams = {},
): Promise<PaginatedResponse<Poste>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
  });
  return apiFetch<PaginatedResponse<Poste>>(`/admin/postes${qs}`);
}

export async function createPoste(payload: PostePayload): Promise<Poste> {
  return apiFetch<Poste>("/admin/postes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePoste(id: number, payload: PostePayload): Promise<Poste> {
  return apiFetch<Poste>(`/admin/postes/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deletePoste(id: number): Promise<void> {
  return apiFetch<void>(`/admin/postes/${id}`, {
    method: "DELETE",
  });
}

export async function detachPosteLinks(id: number): Promise<void> {
  return apiFetch<void>(`/admin/postes/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function listAgents(
  params: ListAgentsParams = {},
): Promise<PaginatedResponse<Agent>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    include_departed: params.include_departed,
    statut: params.statut,
    type_agent: params.type_agent,
    role: params.role,
    service_id: params.service_id,
    departement_id: params.departement_id,
    equipe_id: params.equipe_id,
  });
  return apiFetch<PaginatedResponse<Agent>>(`/admin/agents${qs}`);
}

export async function createAgent(payload: AgentPayload): Promise<Agent> {
  return apiFetch<Agent>("/admin/agents", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAgent(id: number, payload: AgentPayload): Promise<Agent> {
  return apiFetch<Agent>(`/admin/agents/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteAgent(id: number): Promise<void> {
  return apiFetch<void>(`/admin/agents/${id}`, {
    method: "DELETE",
  });
}

export async function detachAgentLinks(id: number): Promise<void> {
  return apiFetch<void>(`/admin/agents/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function listAgentAffectations(agentId: number): Promise<AgentAffectation[]> {
  return apiFetch<AgentAffectation[]>(`/admin/agents/${agentId}/affectations`);
}

export async function transferAgent(
  agentId: number,
  payload: AgentTransferPayload,
): Promise<AgentTransferResult> {
  return apiFetch<AgentTransferResult>(`/admin/agents/${agentId}/transfer`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listTypesHoraire(
  params: ListTypesHoraireParams = {},
): Promise<PaginatedResponse<ShiftType>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    utilisable_dans_roulement: params.utilisable_dans_roulement,
    categorie: params.categorie,
  });
  return apiFetch<PaginatedResponse<ShiftType>>(`/admin/types-horaire${qs}`);
}

export async function createTypeHoraire(payload: ShiftTypePayload): Promise<ShiftType> {
  return apiFetch<ShiftType>("/admin/types-horaire", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateTypeHoraire(
  id: number,
  payload: ShiftTypePayload,
): Promise<ShiftType> {
  return apiFetch<ShiftType>(`/admin/types-horaire/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteTypeHoraire(id: number): Promise<void> {
  return apiFetch<void>(`/admin/types-horaire/${id}`, {
    method: "DELETE",
  });
}

export async function listPlansJournalier(
  params: ListPlansJournalierParams = {},
): Promise<PaginatedResponse<PlanJournalier>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    type_horaire_id: params.type_horaire_id,
    utilisable_dans_roulement: params.utilisable_dans_roulement,
  });
  return apiFetch<PaginatedResponse<PlanJournalier>>(`/admin/plans-journalier${qs}`);
}

export async function createPlanJournalier(
  payload: PlanJournalierPayload,
): Promise<PlanJournalier> {
  return apiFetch<PlanJournalier>("/admin/plans-journalier", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePlanJournalier(
  id: number,
  payload: PlanJournalierPayload,
): Promise<PlanJournalier> {
  return apiFetch<PlanJournalier>(`/admin/plans-journalier/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deletePlanJournalier(id: number): Promise<void> {
  return apiFetch<void>(`/admin/plans-journalier/${id}`, {
    method: "DELETE",
  });
}

export async function listPlansRoulement(
  params: ListPlansRoulementParams = {},
): Promise<PaginatedResponse<PlanRoulement>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
  });
  return apiFetch<PaginatedResponse<PlanRoulement>>(`/admin/plans-roulement${qs}`);
}

export async function createPlanRoulement(
  payload: PlanRoulementPayload,
): Promise<PlanRoulement> {
  return apiFetch<PlanRoulement>("/admin/plans-roulement", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePlanRoulement(
  id: number,
  payload: PlanRoulementPayload,
): Promise<PlanRoulement> {
  return apiFetch<PlanRoulement>(`/admin/plans-roulement/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deletePlanRoulement(id: number): Promise<void> {
  return apiFetch<void>(`/admin/plans-roulement/${id}`, {
    method: "DELETE",
  });
}

export async function detachPlanRoulementLinks(planId: number): Promise<void> {
  return apiFetch<void>(`/admin/plans-roulement/${planId}/detach-links`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function listJoursFeries(
  params: ListJoursFeriesParams = {},
): Promise<PaginatedResponse<JourFerie>> {
  const qs = buildQueryString({
    page: params.page,
    page_size: params.page_size,
    search: params.search,
    service_id: params.service_id,
    type: params.type,
    include_global: params.include_global,
  });
  return apiFetch<PaginatedResponse<JourFerie>>(`/admin/jours-feries${qs}`);
}

export async function createJourFerie(payload: JourFeriePayload): Promise<JourFerie> {
  return apiFetch<JourFerie>("/admin/jours-feries", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateJourFerie(
  id: number,
  payload: JourFeriePayload,
): Promise<JourFerie> {
  return apiFetch<JourFerie>(`/admin/jours-feries/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteJourFerie(id: number): Promise<void> {
  return apiFetch<void>(`/admin/jours-feries/${id}`, {
    method: "DELETE",
  });
}

export async function detachJourFerieLinks(id: number): Promise<void> {
  return apiFetch<void>(`/admin/jours-feries/${id}/detach-links`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export type AffectationStatus = "active" | "upcoming" | "past";
export type AffectationKind = "all" | "agent_poste" | "plan_poste";

export interface AffectationAgentPoste {
  id: number;
  user_id: number;
  user_matricule: string;
  user_nom: string;
  user_prenom: string;
  service_id: number;
  service_nom: string;
  departement_id: number;
  departement_nom: string;
  equipe_id: number;
  equipe_nom: string;
  equipe_poste_id: number;
  poste_id: number;
  poste_nom: string;
  poste_ordre?: number | null;
  date_debut: string;
  date_fin: string | null;
  status: AffectationStatus;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AffectationPlanPoste {
  id: number;
  plan_roulement_id: number;
  plan_roulement_nom: string;
  plan_duree_semaines: number;
  service_id: number;
  service_nom: string;
  departement_id: number;
  departement_nom: string;
  equipe_id: number;
  equipe_nom: string;
  equipe_poste_id: number;
  poste_id: number;
  poste_nom: string;
  poste_ordre?: number | null;
  date_debut: string;
  date_fin: string | null;
  status: AffectationStatus;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AffectationsListResponse {
  agent_postes: PaginatedResponse<AffectationAgentPoste>;
  plan_postes: PaginatedResponse<AffectationPlanPoste>;
}

export interface ListAffectationsParams {
  kind?: AffectationKind;
  service_id?: number;
  departement_id?: number;
  equipe_id?: number;
  poste_id?: number;
  user_id?: number;
  plan_roulement_id?: number;
  status?: AffectationStatus;
  search?: string;
  page?: number;
  page_size?: number;
}

export interface CreateAgentPosteAffectationPayload {
  user_id: number;
  equipe_id: number;
  equipe_poste_id?: number | null;
  poste_id: number;
  date_debut: string;
  date_fin: string | null;
}

export interface CreatePlanPosteAffectationPayload {
  plan_roulement_id: number;
  equipe_id: number;
  equipe_poste_id?: number | null;
  poste_id: number;
  date_debut: string;
  date_fin: string | null;
}

export async function listAffectations(
  params: ListAffectationsParams = {},
): Promise<AffectationsListResponse> {
  const qs = buildQueryString({
    kind: params.kind,
    service_id: params.service_id,
    departement_id: params.departement_id,
    equipe_id: params.equipe_id,
    poste_id: params.poste_id,
    user_id: params.user_id,
    plan_roulement_id: params.plan_roulement_id,
    status: params.status,
    search: params.search,
    page: params.page,
    page_size: params.page_size,
  });
  return apiFetch<AffectationsListResponse>(`/admin/affectations${qs}`);
}

export async function createAgentPosteAffectation(
  payload: CreateAgentPosteAffectationPayload,
): Promise<AffectationAgentPoste> {
  return apiFetch<AffectationAgentPoste>("/admin/affectations/agent-poste", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAgentPosteAffectation(
  id: number,
  payload: UpdateAssignmentPayload,
): Promise<AffectationAgentPoste> {
  return apiFetch<AffectationAgentPoste>(`/admin/affectations/agent-poste/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteAgentPosteAffectation(id: number): Promise<void> {
  return apiFetch<void>(`/admin/affectations/agent-poste/${id}`, {
    method: "DELETE",
  });
}

export async function createPlanPosteAffectation(
  payload: CreatePlanPosteAffectationPayload,
): Promise<AffectationPlanPoste> {
  return apiFetch<AffectationPlanPoste>("/admin/affectations/plan-poste", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePlanPosteAffectation(
  id: number,
  payload: UpdateAssignmentPayload,
): Promise<AffectationPlanPoste> {
  return apiFetch<AffectationPlanPoste>(`/admin/affectations/plan-poste/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deletePlanPosteAffectation(id: number): Promise<void> {
  return apiFetch<void>(`/admin/affectations/plan-poste/${id}`, {
    method: "DELETE",
  });
}

export type JoursFeriesMode = "poste" | "tous" | "aucun";
export type DemiJournee = "07-19" | "19-07";
export type AssignmentStatut = "planifie" | "confirme" | "realise" | "annule" | "absent";

export interface TeamGenerateSummary {
  equipe_id: number;
  equipe_nom: string;
  generated: number;
  holidays_applied: number;
  skipped_existing: number;
  conflicts_count: number;
}

export interface TeamRegenerateSummary {
  equipe_id: number;
  equipe_nom: string;
  date_fin: string;
  to_create: number;
  to_update: number;
  to_delete: number;
  preserved: number;
  holidays_applied: number;
  regenerated: number;
  conflicts_count: number;
}

export interface PlanningConflict {
  code: string;
  detail: string;
  date: string | null;
  user_id: number | null;
  demi_journee: string | null;
  poste_id: number | null;
  equipe_id?: number | null;
}

export interface GeneratePlanningPayload {
  equipe_id?: number;
  equipe_ids?: number[];
  date_debut: string;
  date_fin: string;
  jours_feries_mode: JoursFeriesMode;
  dry_run: boolean;
}

export interface GeneratePlanningResult {
  equipe_id: number | null;
  equipe_ids: number[];
  per_team: TeamGenerateSummary[];
  date_debut: string;
  date_fin: string;
  dry_run: boolean;
  generated: number;
  holidays_applied: number;
  skipped_existing: number;
  conflicts: PlanningConflict[];
}

export interface RegeneratePlanningPayload {
  equipe_id?: number;
  equipe_ids?: number[];
  date_debut: string;
  date_fin?: string | null;
  conserver_modifications: boolean;
  jours_feries_mode: JoursFeriesMode;
  dry_run: boolean;
}

export interface RegeneratePlanningResult {
  equipe_id: number | null;
  equipe_ids: number[];
  per_team: TeamRegenerateSummary[];
  date_debut: string;
  date_fin: string;
  conserver_modifications: boolean;
  jours_feries_mode: JoursFeriesMode;
  dry_run: boolean;
  to_create: number;
  to_update: number;
  to_delete: number;
  preserved: number;
  holidays_applied: number;
  regenerated: number;
  conflicts: PlanningConflict[];
}

export interface PlanningAssignment {
  id: number;
  user_id: number;
  user_matricule: string;
  user_nom: string;
  user_prenom: string;
  equipe_id: number;
  equipe_nom: string;
  poste_id: number;
  poste_nom: string;
  date: string;
  demi_journee: DemiJournee;
  type_horaire_id: number | null;
  type_horaire_code: string | null;
  type_horaire_nom: string | null;
  type_horaire_couleur: string | null;
  plan_journalier_id: number | null;
  heure_debut: string | null;
  heure_fin: string | null;
  statut: AssignmentStatut;
  is_manual: boolean;
  override_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface ListPlanningAssignmentsParams {
  equipe_id?: number;
  user_id?: number;
  date_debut?: string;
  date_fin?: string;
  page?: number;
  page_size?: number;
}

export async function generatePlanning(
  payload: GeneratePlanningPayload,
): Promise<GeneratePlanningResult> {
  return apiFetch<GeneratePlanningResult>("/planning/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function regeneratePlanning(
  payload: RegeneratePlanningPayload,
): Promise<RegeneratePlanningResult> {
  return apiFetch<RegeneratePlanningResult>("/planning/regenerate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface TeamClearSummary {
  equipe_id: number;
  equipe_nom: string;
  deleted: number;
  preserved: number;
}

export interface ClearPlanningPayload {
  equipe_id?: number;
  equipe_ids?: number[];
  date_debut: string;
  date_fin: string;
  conserver_modifications: boolean;
  dry_run: boolean;
}

export interface ClearPlanningResult {
  equipe_id: number | null;
  equipe_ids: number[];
  date_debut: string;
  date_fin: string;
  conserver_modifications: boolean;
  dry_run: boolean;
  deleted: number;
  preserved: number;
  per_team: TeamClearSummary[];
}

export async function clearPlanning(
  payload: ClearPlanningPayload,
): Promise<ClearPlanningResult> {
  return apiFetch<ClearPlanningResult>("/planning/clear", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listPlanningAssignments(
  params: ListPlanningAssignmentsParams = {},
): Promise<PaginatedResponse<PlanningAssignment>> {
  const qs = buildQueryString({
    equipe_id: params.equipe_id,
    user_id: params.user_id,
    date_debut: params.date_debut,
    date_fin: params.date_fin,
    page: params.page,
    page_size: params.page_size,
  });
  return apiFetch<PaginatedResponse<PlanningAssignment>>(`/planning/assignments${qs}`);
}
