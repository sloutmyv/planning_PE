import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  AffectationAgentPoste,
  AffectationPlanPoste,
  AffectationsListResponse,
  Agent,
  Departement,
  GeneratePlanningResult,
  PlanningAssignment,
  PlanRoulement,
  RegeneratePlanningResult,
  Service,
  Team,
  TeamComposition,
} from "../lib/adminApi";
import type { AuthUser, TokenResponse } from "../lib/api";

function makeAdminUser(): AuthUser {
  return {
    id: 1,
    matricule: "ADMIN1",
    nom: "Martin",
    prenom: "Claire",
    email: "c.martin@planning-pe.local",
    role: "admin",
    statut: "encadrant",
    type_agent: "enercal",
    acces_planning: "ecriture_tout",
    equipe_id: null,
    departement_id: null,
    service_id: 1,
  };
}

function makeTokenResponse(): TokenResponse {
  return {
    access_token: "access-token-admin",
    token_type: "bearer",
    expires_in: 900,
    user: makeAdminUser(),
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithRouter(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

const SERVICES: Service[] = [
  {
    id: 1,
    code: "NOU",
    nom: "Centrale Nouméa",
    fuseau_horaire: "Pacific/Noumea",
    adresse: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 2,
    code: "YAT",
    nom: "Centrale Yaté",
    fuseau_horaire: "Pacific/Noumea",
    adresse: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const DEPARTEMENTS: Departement[] = [
  {
    id: 10,
    code: "COND",
    nom: "Conduite",
    service_id: 1,
    service_nom: "Centrale Nouméa",
    ordre: 1,
    date_cloture: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 20,
    code: "MAINT",
    nom: "Maintenance",
    service_id: 2,
    service_nom: "Centrale Yaté",
    ordre: 1,
    date_cloture: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const TEAMS: Team[] = [
  {
    id: 100,
    nom: "Équipe A",
    description: null,
    departement_id: 10,
    departement_nom: "Conduite",
    ordre: 1,
    couleur: "#2563eb",
    manager_id: null,
    manager_nom: null,
    effectif_cible: 4,
    postes_count: 2,
    agents_count: 1,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 200,
    nom: "Équipe Yaté",
    description: null,
    departement_id: 20,
    departement_nom: "Maintenance",
    ordre: 1,
    couleur: "#16a34a",
    manager_id: null,
    manager_nom: null,
    effectif_cible: 2,
    postes_count: 1,
    agents_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const AGENTS: Agent[] = [
  {
    id: 11,
    matricule: "E1001",
    nom: "Dupont",
    prenom: "Jean",
    email: "j.dupont@planning-pe.local",
    telephone: null,
    role: "agent",
    statut: "executant",
    type_agent: "enercal",
    acces_planning: "lecture_seul",
    date_depart: null,
    service_id: 1,
    service_nom: "Centrale Nouméa",
    departement_id: 10,
    departement_nom: "Conduite",
    equipe_id: 100,
    equipe_nom: "Équipe A",
    is_local_account: false,
    is_active: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 12,
    matricule: "E1002",
    nom: "Moreau",
    prenom: "Sophie",
    email: "s.moreau@planning-pe.local",
    telephone: null,
    role: "agent",
    statut: "executant",
    type_agent: "enercal",
    acces_planning: "lecture_seul",
    date_depart: null,
    service_id: 1,
    service_nom: "Centrale Nouméa",
    departement_id: 10,
    departement_nom: "Conduite",
    equipe_id: 100,
    equipe_nom: "Équipe A",
    is_local_account: false,
    is_active: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const PLANS: PlanRoulement[] = [
  {
    id: 301,
    nom: "Cycle 3x8 Nouméa",
    description: null,
    duree_semaines: 6,
    est_quart: false,
    sequence: [],
    service_id: 1,
    service_nom: "Centrale Nouméa",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 302,
    nom: "Cycle Yaté",
    description: null,
    duree_semaines: 4,
    est_quart: false,
    sequence: [],
    service_id: 2,
    service_nom: "Centrale Yaté",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const TEAM_100_COMPOSITION: TeamComposition = {
  team: TEAMS[0],
  postes: [
    {
      id: 1,
      poste_id: 50,
      nom: "Chef de quart",
      ordre: 1,
      appliquer_jours_feries: false,
      agents: [
        {
          affectation_id: 501,
          user_id: 11,
          matricule: "E1001",
          nom: "Dupont",
          prenom: "Jean",
          role: "agent",
          date_debut: "2026-01-01",
          date_fin: null,
          active: true,
        },
      ],
      agents_historique: [],
      plans_roulement: [],
      plans_roulement_historique: [],
      jours_feries: [],
    },
    {
      id: 2,
      poste_id: 51,
      nom: "Opérateur",
      ordre: 2,
      appliquer_jours_feries: false,
      agents: [],
      agents_historique: [],
      plans_roulement: [],
      plans_roulement_historique: [],
      jours_feries: [],
    },
  ],
  unassigned_agents: [],
};

const AGENT_AFF: AffectationAgentPoste = {
  id: 501,
  user_id: 11,
  user_matricule: "E1001",
  user_nom: "Dupont",
  user_prenom: "Jean",
  service_id: 1,
  service_nom: "Centrale Nouméa",
  departement_id: 10,
  departement_nom: "Conduite",
  equipe_id: 100,
  equipe_nom: "Équipe A",
  equipe_poste_id: 1,
  poste_id: 50,
  poste_nom: "Chef de quart",
  date_debut: "2026-01-01",
  date_fin: null,
  status: "active",
  active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const PLAN_AFF: AffectationPlanPoste = {
  id: 601,
  plan_roulement_id: 301,
  plan_roulement_nom: "Cycle 3x8 Nouméa",
  plan_duree_semaines: 6,
  service_id: 1,
  service_nom: "Centrale Nouméa",
  departement_id: 10,
  departement_nom: "Conduite",
  equipe_id: 100,
  equipe_nom: "Équipe A",
  equipe_poste_id: 1,
  poste_id: 50,
  poste_nom: "Chef de quart",
  date_debut: "2026-01-01",
  date_fin: "2026-12-31",
  status: "upcoming",
  active: false,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function makeListResponse(
  agentItems: AffectationAgentPoste[] = [AGENT_AFF],
  planItems: AffectationPlanPoste[] = [PLAN_AFF],
): AffectationsListResponse {
  return {
    agent_postes: {
      items: agentItems,
      total: agentItems.length,
      page: 1,
      page_size: 20,
      pages: 1,
    },
    plan_postes: {
      items: planItems,
      total: planItems.length,
      page: 1,
      page_size: 20,
      pages: 1,
    },
  };
}

function setupDefaultFetchMock(overrides?: {
  onListAffectations?: (url: string) => Response | undefined;
  onCreateAgent?: (body: unknown) => Response;
  onUpdateAgent?: (id: number, body: unknown) => Response;
  onDeleteAgent?: (id: number) => Response;
  onCreatePlan?: (body: unknown) => Response;
  onUpdatePlan?: (id: number, body: unknown) => Response;
  onDeletePlan?: (id: number) => Response;
}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = init?.method ?? "GET";

    if (url.endsWith("/api/v1/auth/refresh")) {
      return jsonResponse(makeTokenResponse(), 200);
    }
    if (url.startsWith("/api/v1/admin/services") && method === "GET") {
      return jsonResponse(
        { items: SERVICES, total: SERVICES.length, page: 1, page_size: 200, pages: 1 },
        200,
      );
    }
    if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
      return jsonResponse(
        {
          items: DEPARTEMENTS,
          total: DEPARTEMENTS.length,
          page: 1,
          page_size: 200,
          pages: 1,
        },
        200,
      );
    }
    if (url.startsWith("/api/v1/admin/equipes/100/composition") && method === "GET") {
      return jsonResponse(TEAM_100_COMPOSITION, 200);
    }
    if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
      return jsonResponse(
        { items: TEAMS, total: TEAMS.length, page: 1, page_size: 200, pages: 1 },
        200,
      );
    }
    if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
      return jsonResponse(
        { items: AGENTS, total: AGENTS.length, page: 1, page_size: 200, pages: 1 },
        200,
      );
    }
    if (url.startsWith("/api/v1/admin/plans-roulement") && method === "GET") {
      return jsonResponse(
        { items: PLANS, total: PLANS.length, page: 1, page_size: 200, pages: 1 },
        200,
      );
    }
    if (url.startsWith("/api/v1/admin/affectations/agent-poste") && method === "POST") {
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      return (
        overrides?.onCreateAgent?.(body) ??
        jsonResponse({ ...AGENT_AFF, id: 502, ...body }, 201)
      );
    }
    if (
      url.match(/\/api\/v1\/admin\/affectations\/agent-poste\/\d+$/) &&
      method === "PUT"
    ) {
      const id = Number(url.split("/").pop());
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      return (
        overrides?.onUpdateAgent?.(id, body) ??
        jsonResponse({ ...AGENT_AFF, id, ...body }, 200)
      );
    }
    if (
      url.match(/\/api\/v1\/admin\/affectations\/agent-poste\/\d+$/) &&
      method === "DELETE"
    ) {
      const id = Number(url.split("/").pop());
      return overrides?.onDeleteAgent?.(id) ?? new Response(null, { status: 204 });
    }
    if (url.startsWith("/api/v1/admin/affectations/plan-poste") && method === "POST") {
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      return (
        overrides?.onCreatePlan?.(body) ??
        jsonResponse({ ...PLAN_AFF, id: 602, ...body }, 201)
      );
    }
    if (
      url.match(/\/api\/v1\/admin\/affectations\/plan-poste\/\d+$/) &&
      method === "PUT"
    ) {
      const id = Number(url.split("/").pop());
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      return (
        overrides?.onUpdatePlan?.(id, body) ??
        jsonResponse({ ...PLAN_AFF, id, ...body }, 200)
      );
    }
    if (
      url.match(/\/api\/v1\/admin\/affectations\/plan-poste\/\d+$/) &&
      method === "DELETE"
    ) {
      const id = Number(url.split("/").pop());
      return overrides?.onDeletePlan?.(id) ?? new Response(null, { status: 204 });
    }
    if (url.startsWith("/api/v1/admin/affectations") && method === "GET") {
      const custom = overrides?.onListAffectations?.(url);
      if (custom) {
        return custom;
      }
      return jsonResponse(makeListResponse(), 200);
    }
    if (url === "/api/v1/planning/generate" && method === "POST") {
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      const equipeIds: number[] = Array.isArray(body.equipe_ids)
        ? body.equipe_ids
        : body.equipe_id != null
          ? [body.equipe_id]
          : [100];
      const result: GeneratePlanningResult = {
        equipe_id: equipeIds.length === 1 ? equipeIds[0] : null,
        equipe_ids: equipeIds,
        per_team: equipeIds.map((id) => ({
          equipe_id: id,
          equipe_nom: TEAMS.find((t) => t.id === id)?.nom ?? `Équipe ${id}`,
          generated: id === 100 ? 8 : 4,
          holidays_applied: 1,
          skipped_existing: id === 100 ? 1 : 0,
          conflicts_count: id === 100 ? 1 : 0,
        })),
        date_debut: body.date_debut ?? "2026-03-01",
        date_fin: body.date_fin ?? "2026-03-31",
        dry_run: Boolean(body.dry_run),
        generated: 12,
        holidays_applied: 2,
        skipped_existing: 1,
        conflicts: [
          {
            code: "POSTE_VACANT",
            detail: "Aucun agent affecté sur Opérateur.",
            date: "2026-03-05",
            user_id: null,
            demi_journee: "07-19",
            poste_id: 51,
            equipe_id: 100,
          },
        ],
      };
      return jsonResponse(result, 200);
    }
    if (url === "/api/v1/planning/regenerate" && method === "POST") {
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      const equipeIds: number[] = Array.isArray(body.equipe_ids)
        ? body.equipe_ids
        : body.equipe_id != null
          ? [body.equipe_id]
          : [100];
      const result: RegeneratePlanningResult = {
        equipe_id: equipeIds.length === 1 ? equipeIds[0] : null,
        equipe_ids: equipeIds,
        per_team: equipeIds.map((id) => ({
          equipe_id: id,
          equipe_nom: TEAMS.find((t) => t.id === id)?.nom ?? `Équipe ${id}`,
          date_fin: body.date_fin ?? "2026-04-30",
          to_create: id === 100 ? 3 : 2,
          to_update: id === 100 ? 2 : 1,
          to_delete: id === 100 ? 1 : 1,
          preserved: id === 100 ? 3 : 1,
          holidays_applied: id === 100 ? 1 : 0,
          regenerated: body.dry_run ? 0 : id === 100 ? 5 : 3,
          conflicts_count: id === 100 ? 1 : 0,
        })),
        date_debut: body.date_debut ?? "2026-04-01",
        date_fin: body.date_fin ?? "2026-04-30",
        conserver_modifications: Boolean(body.conserver_modifications ?? true),
        jours_feries_mode: body.jours_feries_mode ?? "poste",
        dry_run: Boolean(body.dry_run),
        to_create: 5,
        to_update: 3,
        to_delete: 2,
        preserved: 4,
        holidays_applied: 1,
        regenerated: body.dry_run ? 0 : 8,
        conflicts: [
          {
            code: "OTHER_TEAM_ASSIGNMENT",
            detail: "Agent déjà affecté sur une autre équipe.",
            date: "2026-04-10",
            user_id: 11,
            demi_journee: "07-19",
            poste_id: 50,
            equipe_id: 100,
          },
        ],
      };
      return jsonResponse(result, 200);
    }
    if (url.startsWith("/api/v1/planning/assignments") && method === "GET") {
      const item: PlanningAssignment = {
        id: 901,
        user_id: 11,
        user_matricule: "E1001",
        user_nom: "Dupont",
        user_prenom: "Jean",
        equipe_id: 100,
        equipe_nom: "Équipe A",
        poste_id: 50,
        poste_nom: "Chef de quart",
        date: "2026-03-01",
        demi_journee: "07-19",
        type_horaire_id: 1,
        type_horaire_code: "M",
        type_horaire_nom: "Matin",
        type_horaire_couleur: "#2563eb",
        plan_journalier_id: 10,
        heure_debut: "07:00",
        heure_fin: "19:00",
        statut: "planifie",
        is_manual: false,
        override_reason: null,
        created_at: "2026-03-01T00:00:00Z",
        updated_at: "2026-03-01T00:00:00Z",
      };
      return jsonResponse(
        { items: [item], total: 1, page: 1, page_size: 20, pages: 1 },
        200,
      );
    }

    return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
  });
}

describe("Planning — Affectations périodiques (Bloc 3.1)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("active le lien Affectations dans la sidebar et affiche les 2 onglets", async () => {
    setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");

    expect(
      await screen.findByRole("heading", { name: "Affectations" }),
    ).toBeInTheDocument();

    const navLink = screen.getByRole("link", { name: "Affectations" });
    expect(navLink).toHaveAttribute("href", "/admin/affectations");
    expect(navLink).toHaveAttribute("aria-current", "page");

    const agentTab = screen.getByRole("tab", { name: "Agents → Postes" });
    const planTab = screen.getByRole("tab", { name: "Plans → Postes" });
    expect(agentTab).toHaveAttribute("aria-selected", "true");
    expect(planTab).toHaveAttribute("aria-selected", "false");
    expect(agentTab.textContent).toBe("Agents → Postes");
    expect(planTab.textContent).toBe("Plans → Postes");

    expect(await screen.findByText("Jean Dupont")).toBeInTheDocument();
    expect(screen.getByText("E1001")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("En cours")).toBeInTheDocument();

    await user.click(planTab);
    expect(planTab).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("Cycle 3x8 Nouméa")).toBeInTheDocument();
    expect(screen.getByText("(6 sem.)")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("À venir")).toBeInTheDocument();
  });

  it("transmet les filtres service_id et status à l'API", async () => {
    const fetchMock = setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    await user.selectOptions(screen.getByLabelText("Service"), "1");
    await user.selectOptions(screen.getByLabelText("Statut"), "upcoming");

    await waitFor(() => {
      const matchingCall = fetchMock.mock.calls.find(([input]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url.startsWith("/api/v1/admin/affectations?") &&
          url.includes("service_id=1") &&
          url.includes("status=upcoming")
        );
      });
      expect(matchingCall).toBeTruthy();
    });
  });

  it("crée, édite et supprime une affectation agent→poste", async () => {
    const fetchMock = setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    // Création
    await user.click(screen.getByRole("button", { name: /Nouvelle affectation agent/i }));
    const dialog = await screen.findByRole("dialog", {
      name: "Nouvelle affectation agent",
    });

    const serviceSelect = within(dialog).getByLabelText("Service");
    const equipeSelect = within(dialog).getByLabelText("Équipe");
    expect(equipeSelect).toBeDisabled();

    await user.selectOptions(serviceSelect, "1");
    expect(equipeSelect).toBeEnabled();
    expect(
      within(equipeSelect).getByRole("option", { name: "Équipe A (Conduite)" }),
    ).toBeInTheDocument();
    expect(
      within(equipeSelect).queryByRole("option", { name: /Équipe Yaté/i }),
    ).not.toBeInTheDocument();

    await user.selectOptions(equipeSelect, "100");

    const posteSelect = within(dialog).getByLabelText("Poste");
    await waitFor(() => {
      expect(
        within(posteSelect).getByRole("option", { name: "Chef de quart (Occupé)" }),
      ).toBeInTheDocument();
      expect(
        within(posteSelect).getByRole("option", { name: "Opérateur (Vacant)" }),
      ).toBeInTheDocument();
    });
    await user.selectOptions(posteSelect, "2");

    await user.selectOptions(within(dialog).getByLabelText("Agent"), "12");

    const debutInput = within(dialog).getByLabelText("Date début");
    await user.clear(debutInput);
    await user.type(debutInput, "2026-02-01");
    await user.type(within(dialog).getByLabelText(/Date fin/i), "2026-06-30");

    await user.click(
      within(dialog).getByRole("button", { name: /Créer l'affectation/i }),
    );

    await waitFor(() => {
      const postCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/agent-poste" && init?.method === "POST"
        );
      });
      expect(postCall).toBeTruthy();
      expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
        user_id: 12,
        equipe_id: 100,
        equipe_poste_id: 2,
        poste_id: 51,
        date_debut: "2026-02-01",
        date_fin: "2026-06-30",
      });
    });

    // Édition
    await user.click(
      screen.getByRole("button", { name: "Modifier l'affectation de Jean Dupont" }),
    );
    const editDialog = await screen.findByRole("dialog", {
      name: "Modifier l'affectation agent",
    });
    const editEndInput = within(editDialog).getByLabelText(/Date fin/i);
    await user.clear(editEndInput);
    await user.type(editEndInput, "2026-12-31");
    await user.click(within(editDialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      const putCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/agent-poste/501" && init?.method === "PUT"
        );
      });
      expect(putCall).toBeTruthy();
      expect(JSON.parse(String(putCall?.[1]?.body))).toEqual({
        date_debut: "2026-01-01",
        date_fin: "2026-12-31",
      });
    });

    // Suppression
    await user.click(
      screen.getByRole("button", { name: "Supprimer l'affectation de Jean Dupont" }),
    );
    const deleteDialog = await screen.findByRole("dialog", {
      name: "Supprimer l'affectation",
    });
    await user.click(within(deleteDialog).getByRole("button", { name: "Supprimer" }));

    await waitFor(() => {
      const deleteCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/agent-poste/501" &&
          init?.method === "DELETE"
        );
      });
      expect(deleteCall).toBeTruthy();
    });
  });

  it("crée, édite et supprime une affectation plan→poste avec filtrage des plans par service", async () => {
    const fetchMock = setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    await user.click(screen.getByRole("tab", { name: /Plans → Postes/i }));
    await screen.findByText("Cycle 3x8 Nouméa");

    // Création
    await user.click(screen.getByRole("button", { name: /Nouvelle affectation plan/i }));
    const dialog = await screen.findByRole("dialog", {
      name: "Nouvelle affectation plan",
    });

    const serviceSelect = within(dialog).getByLabelText("Service");
    const equipeSelect = within(dialog).getByLabelText("Équipe");
    expect(equipeSelect).toBeDisabled();

    await user.selectOptions(serviceSelect, "1");
    expect(equipeSelect).toBeEnabled();
    expect(
      within(equipeSelect).getByRole("option", { name: "Équipe A (Conduite)" }),
    ).toBeInTheDocument();
    expect(
      within(equipeSelect).queryByRole("option", { name: /Équipe Yaté/i }),
    ).not.toBeInTheDocument();

    await user.selectOptions(equipeSelect, "100");

    const posteSelect = within(dialog).getByLabelText("Poste");
    await waitFor(() => {
      expect(
        within(posteSelect).getByRole("option", { name: "Opérateur (Vacant)" }),
      ).toBeInTheDocument();
    });
    await user.selectOptions(posteSelect, "2");

    const planSelect = within(dialog).getByLabelText("Plan de roulement");
    expect(
      within(planSelect).getByRole("option", { name: "Cycle 3x8 Nouméa (6 sem.)" }),
    ).toBeInTheDocument();
    expect(
      within(planSelect).queryByRole("option", { name: "Cycle Yaté (4 sem.)" }),
    ).not.toBeInTheDocument();
    await user.selectOptions(planSelect, "301");

    const debutInput = within(dialog).getByLabelText("Date début");
    await user.clear(debutInput);
    await user.type(debutInput, "2026-03-01");

    await user.click(
      within(dialog).getByRole("button", { name: /Créer l'affectation/i }),
    );

    await waitFor(() => {
      const postCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/plan-poste" && init?.method === "POST"
        );
      });
      expect(postCall).toBeTruthy();
      expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
        plan_roulement_id: 301,
        equipe_id: 100,
        equipe_poste_id: 2,
        poste_id: 51,
        date_debut: "2026-03-01",
        date_fin: null,
      });
    });

    // Édition
    await user.click(
      screen.getByRole("button", {
        name: "Modifier l'affectation du plan Cycle 3x8 Nouméa",
      }),
    );
    const editDialog = await screen.findByRole("dialog", {
      name: "Modifier l'affectation plan",
    });
    const editDebutInput = within(editDialog).getByLabelText("Date début");
    await user.clear(editDebutInput);
    await user.type(editDebutInput, "2026-02-15");
    await user.click(within(editDialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      const putCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/plan-poste/601" && init?.method === "PUT"
        );
      });
      expect(putCall).toBeTruthy();
      expect(JSON.parse(String(putCall?.[1]?.body))).toEqual({
        date_debut: "2026-02-15",
        date_fin: "2026-12-31",
      });
    });

    // Suppression
    await user.click(
      screen.getByRole("button", {
        name: "Supprimer l'affectation du plan Cycle 3x8 Nouméa",
      }),
    );
    const deleteDialog = await screen.findByRole("dialog", {
      name: "Supprimer l'affectation",
    });
    await user.click(within(deleteDialog).getByRole("button", { name: "Supprimer" }));

    await waitFor(() => {
      const deleteCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return (
          url === "/api/v1/admin/affectations/plan-poste/601" &&
          init?.method === "DELETE"
        );
      });
      expect(deleteCall).toBeTruthy();
    });
  });

  it("exécute un aperçu puis une génération multi-équipes et n'affiche plus l'aperçu des créneaux", async () => {
    const fetchMock = setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    const genTab = screen.getByRole("tab", { name: "Génération & Régénération" });
    await user.click(genTab);
    expect(genTab).toHaveAttribute("aria-selected", "true");

    // Le bouton de création d'affectation, la barre de filtres et l'aperçu créneaux sont masqués/retirés
    expect(
      screen.queryByRole("button", { name: /Nouvelle affectation/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByPlaceholderText(/Rechercher agent, plan, poste/i),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Aperçu des créneaux générés"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Voir les créneaux" }),
    ).not.toBeInTheDocument();

    const panel = screen.getByRole("tabpanel", { name: "Génération & Régénération" });
    const fieldsets = within(panel).getAllByRole("group");
    const genFieldset = fieldsets[0];

    await user.click(within(genFieldset).getByLabelText(/Équipe A/i));
    await user.click(within(genFieldset).getByLabelText(/Équipe Yaté/i));
    expect(
      within(genFieldset).getByText("Équipes (2 sélectionnée(s))"),
    ).toBeInTheDocument();

    const debutInput = within(panel).getByLabelText("Date début");
    await user.clear(debutInput);
    await user.type(debutInput, "2026-03-01");

    const finInput = within(panel).getByLabelText("Date fin");
    await user.clear(finInput);
    await user.type(finInput, "2026-03-31");

    const feriesSelects = within(panel).getAllByLabelText("Jours fériés");
    await user.selectOptions(feriesSelects[0], "tous");

    // Aperçu (dry_run: true)
    await user.click(within(panel).getByRole("button", { name: "Aperçu" }));

    const resultCard = await within(panel).findByLabelText(
      "Résultat de la génération",
    );
    expect(
      within(resultCard).getByText("Aperçu (aucune écriture)"),
    ).toBeInTheDocument();
    expect(within(resultCard).getByText("12")).toBeInTheDocument();
    expect(within(resultCard).getByText("POSTE_VACANT")).toBeInTheDocument();
    expect(within(resultCard).getByText("[Équipe A]")).toBeInTheDocument();

    // Détail par équipe affiché car 2 équipes sélectionnées
    const perTeamTable = within(resultCard).getByRole("table");
    expect(within(perTeamTable).getByText("Équipe A")).toBeInTheDocument();
    expect(within(perTeamTable).getByText("Équipe Yaté")).toBeInTheDocument();

    const previewCall = fetchMock.mock.calls.find(([input, init]) => {
      const url = typeof input === "string" ? input : input.toString();
      return url === "/api/v1/planning/generate" && init?.method === "POST";
    });
    expect(previewCall).toBeTruthy();
    expect(JSON.parse(String(previewCall?.[1]?.body))).toEqual({
      equipe_ids: [100, 200],
      date_debut: "2026-03-01",
      date_fin: "2026-03-31",
      jours_feries_mode: "tous",
      dry_run: true,
    });

    // Génération réelle (dry_run: false)
    await user.click(
      within(panel).getByRole("button", { name: "Générer le planning" }),
    );

    expect(
      await within(panel).findByText("Génération effectuée"),
    ).toBeInTheDocument();

    await waitFor(() => {
      const realGenCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url !== "/api/v1/planning/generate" || init?.method !== "POST") {
          return false;
        }
        const parsed = JSON.parse(String(init.body));
        return parsed.dry_run === false;
      });
      expect(realGenCall).toBeTruthy();
    });

    // Aucun appel GET /api/v1/planning/assignments émis
    const assignmentsCall = fetchMock.mock.calls.find(([input]) => {
      const url = typeof input === "string" ? input : input.toString();
      return url.startsWith("/api/v1/planning/assignments");
    });
    expect(assignmentsCall).toBeUndefined();
  });

  it("exécute le flux de régénération multi-équipes en 2 étapes, invalide l'aperçu et efface le résultat au changement", async () => {
    const fetchMock = setupDefaultFetchMock();
    const user = userEvent.setup();

    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    await user.click(screen.getByRole("tab", { name: "Génération & Régénération" }));
    const panel = screen.getByRole("tabpanel", { name: "Génération & Régénération" });

    // Rappel sur le passé inchangé
    expect(
      within(panel).getByText(
        /Les affectations antérieures à la date « À partir du » ne sont jamais modifiées/i,
      ),
    ).toBeInTheDocument();

    const applyButton = within(panel).getByRole("button", {
      name: "Appliquer la régénération",
    });
    expect(applyButton).toBeDisabled();

    const fieldsets = within(panel).getAllByRole("group");
    const regenFieldset = fieldsets[1];
    await user.click(within(regenFieldset).getByLabelText(/Équipe A/i));
    await user.click(within(regenFieldset).getByLabelText(/Équipe Yaté/i));

    const regenDebut = within(panel).getByLabelText("À partir du");
    await user.clear(regenDebut);
    await user.type(regenDebut, "2026-04-01");

    const conserverCheckbox = within(panel).getByLabelText(
      "Conserver les modifications manuelles",
    );
    expect(conserverCheckbox).toBeChecked();

    const feriesSelects = within(panel).getAllByLabelText("Jours fériés");
    await user.selectOptions(feriesSelects[1], "tous");

    // Étape 1 : Aperçu de l'impact (dry_run: true, date_fin vide -> null)
    await user.click(
      within(panel).getByRole("button", { name: "Aperçu de l'impact" }),
    );

    const resultCard = await within(panel).findByLabelText(
      "Résultat de la régénération",
    );
    expect(
      within(resultCard).getByText("Aperçu de l'impact (aucune écriture)"),
    ).toBeInTheDocument();
    expect(within(resultCard).getByText("01/04/2026 → 30/04/2026")).toBeInTheDocument();
    expect(within(resultCard).getByText("OTHER_TEAM_ASSIGNMENT")).toBeInTheDocument();
    expect(within(resultCard).getByText("[Équipe A]")).toBeInTheDocument();

    const perTeamTable = within(resultCard).getByRole("table");
    expect(within(perTeamTable).getByText("Équipe A")).toBeInTheDocument();
    expect(within(perTeamTable).getByText("Équipe Yaté")).toBeInTheDocument();

    expect(applyButton).toBeEnabled();

    const firstPreviewCall = fetchMock.mock.calls.find(([input, init]) => {
      const url = typeof input === "string" ? input : input.toString();
      return url === "/api/v1/planning/regenerate" && init?.method === "POST";
    });
    expect(firstPreviewCall).toBeTruthy();
    expect(JSON.parse(String(firstPreviewCall?.[1]?.body))).toEqual({
      equipe_ids: [100, 200],
      date_debut: "2026-04-01",
      date_fin: null,
      conserver_modifications: true,
      jours_feries_mode: "tous",
      dry_run: true,
    });

    // Étape 2 : Changer une date invalide l'aperçu, efface la carte résultat et désactive "Appliquer"
    await user.clear(regenDebut);
    await user.type(regenDebut, "2026-04-05");
    expect(applyButton).toBeDisabled();
    expect(
      within(panel).queryByLabelText("Résultat de la régénération"),
    ).not.toBeInTheDocument();

    // Relancer un aperçu puis décocher la case doit aussi invalider et effacer le résultat
    await user.click(
      within(panel).getByRole("button", { name: "Aperçu de l'impact" }),
    );
    await waitFor(() => {
      expect(applyButton).toBeEnabled();
    });

    await user.click(conserverCheckbox);
    expect(conserverCheckbox).not.toBeChecked();
    expect(applyButton).toBeDisabled();
    expect(
      within(panel).queryByLabelText("Résultat de la régénération"),
    ).not.toBeInTheDocument();

    // Nouvel aperçu avec conserver_modifications: false puis application réelle
    await user.click(
      within(panel).getByRole("button", { name: "Aperçu de l'impact" }),
    );
    await waitFor(() => {
      expect(applyButton).toBeEnabled();
    });

    await user.click(applyButton);

    const appliedResultCard = await within(panel).findByLabelText(
      "Résultat de la régénération",
    );
    expect(
      within(appliedResultCard).getByText("Régénération appliquée"),
    ).toBeInTheDocument();

    await waitFor(() => {
      const applyCall = fetchMock.mock.calls.find(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url !== "/api/v1/planning/regenerate" || init?.method !== "POST") {
          return false;
        }
        const parsed = JSON.parse(String(init.body));
        return parsed.dry_run === false;
      });
      expect(applyCall).toBeTruthy();
      expect(JSON.parse(String(applyCall?.[1]?.body))).toEqual({
        equipe_ids: [100, 200],
        date_debut: "2026-04-05",
        date_fin: null,
        conserver_modifications: false,
        jours_feries_mode: "tous",
        dry_run: false,
      });
    });

    // Aucun appel GET /api/v1/planning/assignments émis
    const assignmentsCall = fetchMock.mock.calls.find(([input]) => {
      const url = typeof input === "string" ? input : input.toString();
      return url.startsWith("/api/v1/planning/assignments");
    });
    expect(assignmentsCall).toBeUndefined();
  });

  it("recharge les équipes à l'ouverture de Nouvelle affectation plan", async () => {
    const newTeam: Team = {
      id: 105,
      nom: "Équipe Nouméa Nuit",
      description: null,
      departement_id: 10,
      departement_nom: "Conduite",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      ordre: 3,
      couleur: "#6366F1",
      manager_id: null,
      manager_nom: null,
      effectif_cible: 4,
      postes_count: 1,
      agents_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    let equipeFetchCount = 0;
    const baseMock = setupDefaultFetchMock();
    const currentImpl = baseMock.getMockImplementation()!;
    baseMock.mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.startsWith("/api/v1/admin/equipes") && !url.includes("/composition")) {
        equipeFetchCount += 1;
        const items = equipeFetchCount === 1 ? TEAMS : [...TEAMS, newTeam];
        return jsonResponse({
          items,
          total: items.length,
          page: 1,
          page_size: 200,
          pages: 1,
        });
      }
      return currentImpl(input, init);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    await user.click(screen.getByRole("tab", { name: /Plans → Postes/i }));
    await screen.findByText("Cycle 3x8 Nouméa");

    await user.click(screen.getByRole("button", { name: /Nouvelle affectation plan/i }));
    const dialog = await screen.findByRole("dialog", {
      name: "Nouvelle affectation plan",
    });

    await user.selectOptions(within(dialog).getByLabelText("Service"), "1");
    const equipeSelect = within(dialog).getByLabelText("Équipe");
    expect(
      await within(equipeSelect).findByRole("option", {
        name: "Équipe Nouméa Nuit (Conduite)",
      }),
    ).toBeInTheDocument();
  });

  it("permet d'effacer le planning sur une période après aperçu préalable obligatoire", async () => {
    const fetchMock = setupDefaultFetchMock();
    const currentImpl = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/planning/clear" && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        return jsonResponse({
          equipe_id: null,
          equipe_ids: body.equipe_ids,
          date_debut: body.date_debut,
          date_fin: body.date_fin,
          conserver_modifications: body.conserver_modifications,
          dry_run: body.dry_run,
          deleted: 42,
          preserved: body.conserver_modifications ? 3 : 0,
          per_team: [
            {
              equipe_id: 100,
              equipe_nom: "Équipe A",
              deleted: 20,
              preserved: body.conserver_modifications ? 1 : 0,
            },
            {
              equipe_id: 200,
              equipe_nom: "Équipe B",
              deleted: 22,
              preserved: body.conserver_modifications ? 2 : 0,
            },
          ],
        });
      }
      return currentImpl(input, init);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/affectations");
    await screen.findByText("Jean Dupont");

    await user.click(screen.getByRole("tab", { name: "Génération & Régénération" }));
    const panel = screen.getByRole("tabpanel", { name: "Génération & Régénération" });

    expect(within(panel).getByText("Quelle action choisir ?")).toBeInTheDocument();
    expect(within(panel).getByText("Effacer le planning sur une période")).toBeInTheDocument();

    const clearApplyButton = within(panel).getByRole("button", { name: "Effacer le planning" });
    expect(clearApplyButton).toBeDisabled();

    // Sélection des deux équipes dans le sélecteur Effacement (3e fieldset)
    const fieldsets = within(panel).getAllByRole("group");
    const clearFieldset = fieldsets[2];
    await user.click(within(clearFieldset).getByLabelText(/Équipe A/i));
    await user.click(within(clearFieldset).getByLabelText(/Équipe Yaté/i));

    const startInput = within(panel).getByLabelText("Effacer du");
    const endInput = within(panel).getByLabelText("Effacer au");
    fireEvent.change(startInput, { target: { value: "2026-09-01" } });
    fireEvent.change(endInput, { target: { value: "2026-09-30" } });

    // 1. Aperçu obligatoire (dry_run: true)
    await user.click(within(panel).getByRole("button", { name: "Aperçu avant effacement" }));
    const previewCard = await within(panel).findByLabelText("Résultat de l'effacement");
    expect(
      within(previewCard).getByText("Aperçu avant effacement (aucune suppression)"),
    ).toBeInTheDocument();
    expect(within(previewCard).getByText("42")).toBeInTheDocument();
    expect(within(previewCard).getByText("3")).toBeInTheDocument();
    expect(clearApplyButton).toBeEnabled();

    // 2. Effacement effectif (dry_run: false)
    await user.click(clearApplyButton);
    expect(await within(previewCard).findByText("Effacement effectué")).toBeInTheDocument();

    await waitFor(() => {
      const clearCalls = fetchMock.mock.calls.filter(([input, init]) => {
        const url = typeof input === "string" ? input : input.toString();
        return url === "/api/v1/planning/clear" && init?.method === "POST";
      });
      expect(clearCalls).toHaveLength(2);
      expect(JSON.parse(String(clearCalls[0][1]?.body))).toEqual({
        equipe_ids: [100, 200],
        date_debut: "2026-09-01",
        date_fin: "2026-09-30",
        conserver_modifications: true,
        dry_run: true,
      });
      expect(JSON.parse(String(clearCalls[1][1]?.body))).toEqual({
        equipe_ids: [100, 200],
        date_debut: "2026-09-01",
        date_fin: "2026-09-30",
        conserver_modifications: true,
        dry_run: false,
      });
    });
  });
});
