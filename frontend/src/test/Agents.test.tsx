import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  Agent,
  AgentAffectation,
  AgentTransferResult,
  Departement,
  PaginatedResponse,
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

const ACTIVE_AGENT: Agent = {
  id: 2,
  matricule: "AG001",
  nom: "Dupont",
  prenom: "Jean",
  email: "j.dupont@planning-pe.local",
  telephone: "+687 24 10 00",
  role: "agent",
  statut: "executant",
  type_agent: "enercal",
  acces_planning: "lecture_seul",
  date_depart: null,
  service_id: 1,
  service_nom: "Centrale Nouméa",
  departement_id: 10,
  departement_nom: "Production",
  equipe_id: 20,
  equipe_nom: "Équipe A",
  is_local_account: false,
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const DEPARTED_AGENT: Agent = {
  ...ACTIVE_AGENT,
  id: 3,
  matricule: "AG002",
  nom: "Ancien",
  prenom: "Marc",
  email: "m.ancien@planning-pe.local",
  date_depart: "2025-11-30",
};

function makeEmptyServicesResponse(): PaginatedResponse<Service> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

function makeEmptyDepartementsResponse(): PaginatedResponse<Departement> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

function makeEmptyEquipesResponse(): PaginatedResponse<Team> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

describe("Planning PE — CRUD Agents simplifié", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("charge par défaut avec include_departed=false puis affiche les agents partis quand coché", async () => {
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(makeEmptyServicesResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(makeEmptyDepartementsResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(makeEmptyEquipesResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        requestedUrls.push(url);
        const includeDeparted = url.includes("include_departed=true");
        const items = includeDeparted ? [ACTIVE_AGENT, DEPARTED_AGENT] : [ACTIVE_AGENT];
        const response: PaginatedResponse<Agent> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/agents");

    expect(await screen.findByRole("heading", { name: "Agents" })).toBeInTheDocument();
    expect(await screen.findByText("Dupont Jean")).toBeInTheDocument();
    expect(screen.getByText("Centrale Nouméa")).toBeInTheDocument();
    expect(screen.getByText("Production · Équipe A")).toBeInTheDocument();
    expect(screen.queryByText("Ancien Marc")).not.toBeInTheDocument();

    expect(requestedUrls.some((u) => u.includes("include_departed=false"))).toBe(true);

    await user.click(screen.getByLabelText(/Afficher agents masqués \(partis\)/i));

    expect(await screen.findByText("Ancien Marc")).toBeInTheDocument();
    expect(screen.getByText("2025-11-30")).toBeInTheDocument();

    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes("include_departed=true"))).toBe(true);
    });
  });

  it("affiche la portée service pour le rôle cadre et ne contient plus les champs quotite / TOP 5", async () => {
    const createdAgent: Agent = {
      id: 42,
      matricule: "AG042",
      nom: "Durand",
      prenom: "Sophie",
      email: "s.durand@planning-pe.local",
      telephone: null,
      role: "cadre",
      statut: "encadrant",
      type_agent: "enercal",
      acces_planning: "ecriture_service",
      date_depart: null,
      service_id: null,
      service_nom: null,
      departement_id: null,
      departement_nom: null,
      equipe_id: null,
      equipe_nom: null,
      is_local_account: false,
      is_active: true,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let listCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(makeEmptyServicesResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(makeEmptyDepartementsResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(makeEmptyEquipesResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        listCalls += 1;
        const items = listCalls === 1 ? [] : [createdAgent];
        const response: PaginatedResponse<Agent> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/agents") && method === "POST") {
        return jsonResponse(createdAgent, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/agents");

    expect(await screen.findByRole("heading", { name: "Agents" })).toBeInTheDocument();
    expect(await screen.findByText("Aucun agent trouvé.")).toBeInTheDocument();

    const statutFilterSelect = screen.getByLabelText("Filtrer par statut");
    const statutFilterOptions = within(statutFilterSelect)
      .getAllByRole("option")
      .map((opt) => opt.textContent);
    expect(statutFilterOptions).toEqual(["Tous les statuts", "Agent", "Maîtrise", "Cadre"]);

    await user.click(screen.getByRole("button", { name: /Nouvel agent/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouvel agent/i });

    expect(within(dialog).queryByLabelText(/Quotité/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/TOP 5/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/Éligible dérogation 60h/i)).not.toBeInTheDocument();

    const roleSelect = within(dialog).getByLabelText(/^Rôle$/i);
    expect(
      within(roleSelect)
        .getAllByRole("option")
        .map((opt) => opt.textContent),
    ).toEqual(["Admin", "Cadre", "Manager", "Exécutant"]);

    const statutSelect = within(dialog).getByLabelText(/^Statut$/i);
    expect(
      within(statutSelect)
        .getAllByRole("option")
        .map((opt) => opt.textContent),
    ).toEqual(["Agent", "Maîtrise", "Cadre"]);

    await user.type(within(dialog).getByLabelText(/Matricule/i), "AG042");
    await user.type(within(dialog).getByLabelText(/^Nom/i), "Durand");
    await user.type(within(dialog).getByLabelText(/^Prénom/i), "Sophie");
    await user.type(within(dialog).getByLabelText(/^Email$/i), "s.durand@planning-pe.local");
    await user.selectOptions(roleSelect, "cadre");
    await user.selectOptions(statutSelect, "encadrant");

    expect(
      within(dialog).getByText(/Modification des plannings de tout son service/i),
    ).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Durand Sophie")).toBeInTheDocument();
    expect(screen.getByText("Écriture service")).toBeInTheDocument();
    expect(screen.getAllByText("Cadre").length).toBeGreaterThanOrEqual(2);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/agents",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            matricule: "AG042",
            nom: "Durand",
            prenom: "Sophie",
            email: "s.durand@planning-pe.local",
            telephone: null,
            role: "cadre",
            statut: "encadrant",
            type_agent: "enercal",
            date_depart: null,
            service_id: null,
            departement_id: null,
            equipe_id: null,
            is_active: true,
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });

  it("affiche les libellés Agent / Maîtrise / Cadre et Exécutant dans le tableau", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(makeEmptyServicesResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(makeEmptyDepartementsResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(makeEmptyEquipesResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(
          { items: [ACTIVE_AGENT], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderWithRouter("/admin/agents");

    const row = (await screen.findByText("Dupont Jean")).closest("tr") as HTMLElement;
    expect(within(row).getByText("Agent")).toBeInTheDocument();
    expect(within(row).getByText("Exécutant")).toBeInTheDocument();
  });

  it("ouvre la modale Mutation / Changer de service, charge les affectations et soumet le transfert", async () => {
    const services: Service[] = [
      {
        id: 1,
        code: "CN",
        nom: "Centrale Nouméa",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 2,
        code: "PR",
        nom: "Centrale Prony",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const departements: Departement[] = [
      {
        id: 10,
        code: "PROD",
        nom: "Production",
        service_id: 1,
        service_nom: "Centrale Nouméa",
        ordre: 10,
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 11,
        code: "MAINT",
        nom: "Maintenance",
        service_id: 2,
        service_nom: "Centrale Prony",
        ordre: 10,
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const targetTeam: Team = {
      id: 25,
      nom: "Équipe Prony B",
      description: null,
      departement_id: 11,
      departement_nom: "Maintenance",
      ordre: 10,
      couleur: "#10B981",
      manager_id: null,
      manager_nom: null,
      effectif_cible: 4,
      postes_count: 1,
      agents_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const affectations: AgentAffectation[] = [
      {
        id: 90,
        equipe_id: 20,
        equipe_nom: "Équipe A",
        departement_id: 10,
        departement_nom: "Production",
        service_id: 1,
        service_nom: "Centrale Nouméa",
        equipe_poste_id: 100,
        poste_id: 30,
        poste_nom: "Opérateur",
        date_debut: "2025-06-01",
        date_fin: null,
        active: true,
      },
    ];

    const targetComposition: TeamComposition = {
      team: targetTeam,
      postes: [
        {
          id: 200,
          poste_id: 40,
          nom: "Technicien",
          ordre: 10,
          appliquer_jours_feries: false,
          agents: [],
          agents_historique: [],
          plans_roulement: [],
          plans_roulement_historique: [],
          jours_feries: [],
        },
        {
          id: 201,
          poste_id: 41,
          nom: "Chef d'équipe",
          ordre: 20,
          appliquer_jours_feries: false,
          agents: [
            {
              affectation_id: 300,
              user_id: 99,
              matricule: "AG099",
              nom: "Martin",
              prenom: "Luc",
              role: "manager",
              date_debut: "2025-01-01",
              date_fin: null,
              active: true,
            },
          ],
          agents_historique: [],
          plans_roulement: [],
          plans_roulement_historique: [],
          jours_feries: [],
        },
      ],
      unassigned_agents: [],
    };

    const transferredAgent: Agent = {
      ...ACTIVE_AGENT,
      service_id: 2,
      service_nom: "Centrale Prony",
      departement_id: 11,
      departement_nom: "Maintenance",
      equipe_id: 25,
      equipe_nom: "Équipe Prony B",
    };

    const transferResult: AgentTransferResult = {
      agent: transferredAgent,
      closed_affectations: 1,
      created_affectation_id: 501,
      effective_immediately: true,
    };

    let listCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(
          { items: services, total: services.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(
          { items: departements, total: departements.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/25/composition") && method === "GET") {
        return jsonResponse(targetComposition, 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(
          { items: [targetTeam], total: 1, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/agents/2/affectations") && method === "GET") {
        return jsonResponse(affectations, 200);
      }
      if (url.endsWith("/api/v1/admin/agents/2/transfer") && method === "POST") {
        return jsonResponse(transferResult, 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        listCalls += 1;
        const items = listCalls === 1 ? [ACTIVE_AGENT] : [transferredAgent];
        return jsonResponse({ items, total: 1, page: 1, page_size: 20, pages: 1 }, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/agents");

    expect(await screen.findByText("Dupont Jean")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Mutation / Changer de service" }));

    const dialog = await screen.findByRole("dialog", { name: "Mutation / Changer de service" });
    expect(within(dialog).getByText(/AG001/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/Jean Dupont/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(
        within(dialog).getAllByText(/Centrale Nouméa · Production · Équipe A/i).length,
      ).toBeGreaterThanOrEqual(2);
    });
    expect(within(dialog).getByText(/Opérateur/i)).toBeInTheDocument();

    const dateInput = within(dialog).getByLabelText(/Date d'effet/i);
    await user.clear(dateInput);
    await user.type(dateInput, "2026-12-22");

    await user.selectOptions(within(dialog).getByLabelText(/Nouveau service/i), "2");
    await user.selectOptions(within(dialog).getByLabelText(/^Département$/i), "11");
    await user.selectOptions(within(dialog).getByLabelText(/^Équipe$/i), "25");

    const posteSelect = await within(dialog).findByLabelText(/^Poste$/i);
    expect(
      await within(posteSelect).findByRole("option", { name: "Technicien (Vacant)" }),
    ).toBeInTheDocument();
    expect(
      within(posteSelect).getByRole("option", { name: "Chef d'équipe (Occupé par Luc Martin)" }),
    ).toBeInTheDocument();

    await user.selectOptions(posteSelect, "200");
    await user.click(within(dialog).getByRole("button", { name: "Valider la mutation" }));

    expect(await screen.findByText("Mutation enregistrée.")).toBeInTheDocument();
    expect(await screen.findByText("Centrale Prony")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/agents/2/transfer",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            service_id: 2,
            departement_id: 11,
            equipe_id: 25,
            equipe_poste_id: 200,
            poste_id: 40,
            date_effet: "2026-12-22",
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });

  it("désambiguïse les départements homonymes, filtre les équipes par service seul et recharge les équipes à l'ouverture de la modal", async () => {
    const services: Service[] = [
      {
        id: 1,
        code: "PRNY",
        nom: "Centrale Prony",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 2,
        code: "YAT",
        nom: "Barrage Yaté",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];
    const departements: Departement[] = [
      {
        id: 10,
        code: "EXP",
        nom: "Exploitation",
        service_id: 1,
        service_nom: "Centrale Prony",
        ordre: 10,
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 20,
        code: "EXP",
        nom: "Exploitation",
        service_id: 2,
        service_nom: "Barrage Yaté",
        ordre: 10,
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];
    const initialTeams: Team[] = [
      {
        id: 100,
        nom: "QUART A",
        description: null,
        departement_id: 10,
        departement_nom: "Exploitation",
        service_id: 1,
        service_nom: "Centrale Prony",
        ordre: 10,
        couleur: "#0EA5E9",
        manager_id: null,
        manager_nom: null,
        effectif_cible: 6,
        postes_count: 1,
        agents_count: 1,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 200,
        nom: "QUART Y",
        description: null,
        departement_id: 20,
        departement_nom: "Exploitation",
        service_id: 2,
        service_nom: "Barrage Yaté",
        ordre: 10,
        couleur: "#10B981",
        manager_id: null,
        manager_nom: null,
        effectif_cible: 4,
        postes_count: 1,
        agents_count: 1,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];
    const updatedTeams: Team[] = [
      ...initialTeams,
      {
        id: 101,
        nom: "QUART B",
        description: null,
        departement_id: 10,
        departement_nom: "Exploitation",
        service_id: 1,
        service_nom: "Centrale Prony",
        ordre: 20,
        couleur: "#3B82F6",
        manager_id: null,
        manager_nom: null,
        effectif_cible: 6,
        postes_count: 0,
        agents_count: 0,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    let teamCalls = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(
          { items: services, total: services.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(
          { items: departements, total: departements.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        teamCalls += 1;
        const items = teamCalls === 1 ? initialTeams : updatedTeams;
        return jsonResponse(
          { items, total: items.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(
          { items: [ACTIVE_AGENT], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/agents");
    expect(await screen.findByText("Dupont Jean")).toBeInTheDocument();

    // Ouvrir la modal déclenche un rechargement des référentiels (QUART B devient visible)
    await user.click(screen.getByRole("button", { name: /Nouvel agent/i }));
    const dialog = await screen.findByRole("dialog", { name: "Nouvel agent" });

    const serviceSelect = within(dialog).getByLabelText("Service");
    const deptSelect = within(dialog).getByLabelText("Département");
    const equipeSelect = within(dialog).getByLabelText("Équipe");

    // Sans filtre service : les départements homonymes affichent le nom du service
    expect(
      within(deptSelect).getByRole("option", { name: "Centrale Prony — Exploitation (EXP)" }),
    ).toBeInTheDocument();
    expect(
      within(deptSelect).getByRole("option", { name: "Barrage Yaté — Exploitation (EXP)" }),
    ).toBeInTheDocument();
    expect(
      await within(equipeSelect).findByRole("option", {
        name: "QUART B (Exploitation · Centrale Prony)",
      }),
    ).toBeInTheDocument();

    // Sélectionner uniquement Service = 1 filtre les équipes sans exiger Département
    await user.selectOptions(serviceSelect, "1");
    expect(
      within(equipeSelect).getByRole("option", { name: "QUART A (Exploitation)" }),
    ).toBeInTheDocument();
    expect(
      within(equipeSelect).getByRole("option", { name: "QUART B (Exploitation)" }),
    ).toBeInTheDocument();
    expect(
      within(equipeSelect).queryByRole("option", { name: /QUART Y/i }),
    ).not.toBeInTheDocument();
  });
});
