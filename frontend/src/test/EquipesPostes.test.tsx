import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  Agent,
  Departement,
  ManagerOption,
  PaginatedResponse,
  Poste,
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

describe("Planning PE — Équipes, Composition et Postes", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("charge les départements et managers, crée une équipe avec département, ordre et couleur", async () => {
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
    ];

    const managers: ManagerOption[] = [
      { id: 5, matricule: "MGR01", nom: "Dupont", prenom: "Jean" },
    ];

    const createdTeam: Team = {
      id: 21,
      nom: "Équipe Quart A",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      ordre: 10,
      couleur: "#0EA5E9",
      manager_id: 5,
      manager_nom: "Jean Dupont",
      effectif_cible: 6,
      postes_count: 2,
      agents_count: 4,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let teamListCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        const response: PaginatedResponse<Departement> = {
          items: departements,
          total: departements.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/equipes/managers") && method === "GET") {
        return jsonResponse(managers, 200);
      }

      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        if (url.includes("page_size=200")) {
          return jsonResponse(
            { items: [], total: 0, page: 1, page_size: 200, pages: 1 },
            200,
          );
        }
        teamListCalls += 1;
        const items = teamListCalls === 1 ? [] : [createdTeam];
        const response: PaginatedResponse<Team> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/equipes") && method === "POST") {
        return jsonResponse(createdTeam, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByRole("heading", { name: "Équipes" })).toBeInTheDocument();
    expect(await screen.findByText("Aucune équipe trouvée.")).toBeInTheDocument();

    await waitFor(() => {
      expect(
        screen.getByRole("option", { name: "Centrale Nouméa — Production (PROD)" }),
      ).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouvelle équipe/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouvelle équipe/i });
    const ordreInput = within(dialog).getByLabelText(/Ordre/i);
    expect(ordreInput).toHaveValue(10);
    expect(ordreInput).toHaveAttribute("step", "1");
    expect(within(dialog).queryByLabelText(/^Code/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/Date de clôture/i)).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole("option", { name: "Centrale Nouméa — Production (PROD)" }),
    ).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/Nom/i), "Équipe Quart A");
    await user.selectOptions(within(dialog).getByLabelText(/^Département/i), "10");
    await user.selectOptions(within(dialog).getByLabelText(/^Manager\(s\)$/i), "5");
    await user.type(within(dialog).getByLabelText(/Effectif cible/i), "6");
    await user.type(within(dialog).getByLabelText(/^Couleur$/i), "#0EA5E9");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Équipe Quart A")).toBeInTheDocument();
    expect(screen.getByText("Centrale Nouméa")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Code" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Date clôture" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Postes / Agents" })).not.toBeInTheDocument();
    expect(screen.getByText("Jean Dupont")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Modifier" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Supprimer" })).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Équipe Quart A",
            description: null,
            departement_id: 10,
            ordre: 10,
            couleur: "#0EA5E9",
            manager_id: 5,
            manager_ids: [5],
            effectif_cible: 6,
          }),
        }),
      );
      expect(teamListCalls).toBe(2);
    });
  });

  it("ouvre le dropdown d'équipe, la modale Composition et permet Modifier inline des affectations actives et historiques", async () => {
    const team: Team = {
      id: 21,
      nom: "Équipe Quart A",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      ordre: 10,
      couleur: "#0EA5E9",
      manager_id: null,
      manager_nom: null,
      effectif_cible: 6,
      postes_count: 1,
      agents_count: 1,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const composition: TeamComposition = {
      team,
      postes: [
        {
          id: 100,
          poste_id: 30,
          nom: "Chef de quart",
          ordre: 10,
          appliquer_jours_feries: false,
          agents: [
            {
              affectation_id: 500,
              user_id: 2,
              matricule: "AG001",
              nom: "Dupont",
              prenom: "Jean",
              role: "manager",
              date_debut: "2026-01-01",
              date_fin: null,
              active: true,
            },
          ],
          agents_historique: [
            {
              affectation_id: 499,
              user_id: 4,
              matricule: "AG099",
              nom: "Moreau",
              prenom: "Claire",
              role: "agent",
              date_debut: "2025-01-01",
              date_fin: "2025-12-31",
              active: false,
            },
          ],
          plans_roulement: [
            {
              affectation_id: 700,
              plan_roulement_id: 15,
              nom: "Cycle Quart 3x8",
              duree_semaines: 3,
              date_debut: "2026-01-01",
              date_fin: null,
              active: true,
            },
          ],
          plans_roulement_historique: [],
          jours_feries: [
            {
              id: 80,
              nom: "Jour de l'An",
              jour: 1,
              mois: 1,
              date: null,
              type: "date_annuel",
              service_id: null,
              service_nom: null,
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
          ],
        },
      ],
      unassigned_agents: [
        {
          id: 3,
          matricule: "AG002",
          nom: "Leroy",
          prenom: "Paul",
          role: "agent",
        },
      ],
    };

    const postes: Poste[] = [
      {
        id: 30,
        nom: "Chef de quart",
        description: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 31,
        nom: "Opérateur",
        description: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const agents: Agent[] = [
      {
        id: 2,
        matricule: "AG001",
        nom: "Dupont",
        prenom: "Jean",
        email: null,
        telephone: null,
        role: "manager",
        statut: "maitrise",
        type_agent: "enercal",
        acces_planning: "ecriture_equipe",
        date_depart: null,
        service_id: 1,
        service_nom: "Centrale Nouméa",
        departement_id: 10,
        departement_nom: "Production",
        equipe_id: 21,
        equipe_nom: "Équipe Quart A",
        is_local_account: false,
        is_active: true,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          {
            items: [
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
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) {
        return jsonResponse([], 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/21/composition") && method === "GET") {
        return jsonResponse(composition, 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/21/affectations/500") && method === "PUT") {
        return jsonResponse({}, 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/21/affectations/499") && method === "PUT") {
        return jsonResponse({}, 200);
      }
      if (url.startsWith("/api/v1/admin/postes")) {
        return jsonResponse(
          { items: postes, total: postes.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/agents")) {
        return jsonResponse(
          { items: agents, total: agents.length, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/plans-roulement")) {
        return jsonResponse(
          { items: [], total: 0, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/jours-feries")) {
        return jsonResponse(
          { items: [], total: 0, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(
          { items: [team], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("Équipe Quart A")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Postes / Agents" })).not.toBeInTheDocument();

    // Ouvrir le dropdown chevron
    await user.click(
      screen.getByRole("button", { name: /Afficher le détail de l'équipe Équipe Quart A/i }),
    );
    expect(await screen.findByText("Chef de quart")).toBeInTheDocument();
    expect(screen.getByText("Jean Dupont")).toBeInTheDocument();
    expect(screen.getByText("Cycle Quart 3x8")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Composition/i }));

    const dialog = await screen.findByRole("dialog", {
      name: /Composition de l'équipe — Équipe Quart A/i,
    });
    expect(await within(dialog).findByText("Poste(s) de l'équipe")).toBeInTheDocument();
    expect(within(dialog).getAllByText("Chef de quart").length).toBeGreaterThanOrEqual(2);
    expect(within(dialog).getByText("#10")).toBeInTheDocument();
    // Absence de compteurs (1) et de la section "sans poste affecté"
    expect(within(dialog).queryByText(/sans poste affecté/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByText(/Postes associés \(1\)/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByText(/Historique \(1\)/i)).not.toBeInTheDocument();

    // Accordéon replié par défaut
    expect(within(dialog).queryByText("Agent(s)")).not.toBeInTheDocument();

    // Déplier le poste
    await user.click(
      within(dialog).getByRole("button", { name: /Afficher le détail du poste Chef de quart/i }),
    );
    expect(await within(dialog).findByText("Agent(s)")).toBeInTheDocument();
    expect(within(dialog).getByText("Plan(s) de roulement")).toBeInTheDocument();
    expect(within(dialog).getByText("Jours fériés")).toBeInTheDocument();
    expect(within(dialog).getByText("Historique")).toBeInTheDocument();
    expect(within(dialog).getAllByText("Jean Dupont").length).toBeGreaterThanOrEqual(2);
    expect(within(dialog).getByText(/Claire Moreau/i)).toBeInTheDocument();
    expect(within(dialog).getAllByText("Cycle Quart 3x8").length).toBeGreaterThanOrEqual(2);
    expect(within(dialog).queryByText("Jour de l'An")).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Détacher" })).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Clôturer" })).not.toBeInTheDocument();

    // Bouton Modifier inline sur affectation active — sur 1 ligne sans ({role})
    const activeRow = within(dialog)
      .getAllByText("Jean Dupont")
      .map((el) => el.closest("li"))
      .find((li): li is HTMLLIElement => li !== null) as HTMLElement;
    expect(within(activeRow).queryByText(/\(agent\)/i)).not.toBeInTheDocument();
    expect(within(activeRow).queryByText(/\(manager\)/i)).not.toBeInTheDocument();
    expect(within(activeRow).getByText("2026-01-01 → en cours")).toBeInTheDocument();
    expect(within(activeRow).getByRole("button", { name: "Supprimer" })).toBeInTheDocument();
    await user.click(within(activeRow).getByRole("button", { name: "Modifier" }));
    await user.click(within(activeRow).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes/21/affectations/500",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({
            date_debut: "2026-01-01",
            date_fin: null,
          }),
        }),
      );
    });

    // Bouton Modifier inline sur affectation historique
    const historyRow = within(dialog).getByText(/Claire Moreau/i).closest("li") as HTMLElement;
    await user.click(within(historyRow).getByRole("button", { name: "Modifier" }));
    await user.click(within(historyRow).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes/21/affectations/499",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({
            date_debut: "2025-01-01",
            date_fin: "2025-12-31",
          }),
        }),
      );
    });
  });

  it("affiche la fenêtre d'avertissement 409 CONFLICT_IN_USE avec les liaisons et le bouton Détacher", async () => {
    const team: Team = {
      id: 21,
      nom: "Équipe Quart A",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      ordre: 10,
      couleur: "#0EA5E9",
      manager_id: null,
      manager_nom: null,
      effectif_cible: 6,
      postes_count: 1,
      agents_count: 1,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          {
            items: [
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
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) {
        return jsonResponse([], 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(
          { items: [team], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/21") && method === "DELETE") {
        return jsonResponse(
          {
            detail: "Équipe utilisée par des éléments actifs.",
            code: "CONFLICT_IN_USE",
            context: {
              entity: "equipe",
              entity_id: 21,
              can_close: false,
              links: [
                {
                  type: "agents",
                  label: "Agents rattachés",
                  count: 1,
                  items: [{ id: 2, label: "AG001 — Jean Dupont" }],
                },
              ],
            },
          },
          409,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("Équipe Quart A")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Supprimer/i }));

    const dialog = await screen.findByRole("dialog", { name: /Supprimer l'équipe/i });
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));

    expect(
      await within(dialog).findByText(/Suppression bloquée — éléments liés actifs/i),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/Agents rattachés \(1\)/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/AG001 — Jean Dupont/i)).toBeInTheDocument();
    expect(
      within(dialog).queryByRole("button", { name: /Clôturer aujourd'hui/i }),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: /Détacher tout et supprimer/i }),
    ).toBeInTheDocument();
  });

  it("affiche la mention « indépendant » / « réutilisable » et crée un poste sans code, date clôture ni couleur", async () => {
    const createdPoste: Poste = {
      id: 30,
      nom: "Chef de quart",
      description: "Pilotage de la tranche",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let posteListCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/postes") && method === "GET") {
        posteListCalls += 1;
        const items = posteListCalls === 1 ? [] : [createdPoste];
        const response: PaginatedResponse<Poste> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/postes") && method === "POST") {
        return jsonResponse(createdPoste, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/postes");

    expect(await screen.findByRole("heading", { name: "Postes" })).toBeInTheDocument();
    expect(screen.getByText(/indépendant/i)).toBeInTheDocument();
    expect(screen.getByText(/réutilisable/i)).toBeInTheDocument();
    expect(await screen.findByText("Aucun poste trouvé.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouveau poste/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau poste/i });
    expect(within(dialog).queryByLabelText(/^Couleur$/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/^Code/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/Date de clôture/i)).not.toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/Nom/i), "Chef de quart");
    await user.type(within(dialog).getByLabelText(/Description/i), "Pilotage de la tranche");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Chef de quart")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Code" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Date clôture" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Couleur" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Modifier" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Supprimer" })).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/postes",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Chef de quart",
            description: "Pilotage de la tranche",
          }),
        }),
      );
      expect(posteListCalls).toBe(2);
    });
  });

  it("utilise /affectations-plan/{id} pour modifier et supprimer un plan de roulement dans Composition", async () => {
    const team = {
      id: 1,
      nom: "QUART A",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      ordre: 10,
      couleur: "#0EA5E9",
      manager_id: null,
      manager_nom: null,
      effectif_cible: 6,
      postes_count: 1,
      agents_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const composition = {
      equipe_id: 1,
      equipe_nom: "QUART A",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      departement_id: 10,
      departement_nom: "Production",
      postes: [
        {
          id: 100,
          poste_id: 7,
          nom: "Rondier",
          ordre: 10,
          appliquer_jours_feries: false,
          agents: [],
          agents_historique: [],
          plans_roulement: [
            {
              affectation_id: 42,
              plan_roulement_id: 3,
              nom: "QUART EXP",
              duree_semaines: 4,
              date_debut: "2026-09-01",
              date_fin: null,
              active: true,
            },
          ],
          plans_roulement_historique: [],
          jours_feries: [],
        },
      ],
      agents_sans_poste: [],
    };

    const calledUrls: Array<{ method: string; url: string }> = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      calledUrls.push({ method, url });

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          {
            items: [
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
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) {
        return jsonResponse([], 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && url.includes("/composition")) {
        return jsonResponse(composition, 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(
          { items: [team], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/postes")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/agents")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/plans-roulement")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/jours-feries")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/1/affectations-plan/42") && method === "PUT") {
        return jsonResponse(
          {
            affectation_id: 42,
            plan_roulement_id: 3,
            nom: "QUART EXP",
            duree_semaines: 4,
            date_debut: "2026-10-01",
            date_fin: null,
            active: true,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/1/affectations-plan/42") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("QUART A")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Composition/i }));
    const dialog = await screen.findByRole("dialog", { name: /Composition/i });

    await user.click(
      await within(dialog).findByRole("button", { name: "Afficher le détail du poste Rondier" }),
    );
    const planMatches = await within(dialog).findAllByText("QUART EXP");
    const planItem = planMatches.find((el) => el.closest("li") !== null)!.closest("li")!;
    await user.click(within(planItem).getByRole("button", { name: "Modifier" }));

    const debutInput = within(planItem).getByLabelText(/Début/i);
    await user.clear(debutInput);
    await user.type(debutInput, "2026-10-01");
    await user.click(within(planItem).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(
        calledUrls.some(
          (c) =>
            c.method === "PUT" &&
            c.url === "/api/v1/admin/equipes/1/affectations-plan/42",
        ),
      ).toBe(true);
    });

    await user.click(within(planItem).getByRole("button", { name: "Supprimer" }));
    await waitFor(() => {
      expect(
        calledUrls.some(
          (c) =>
            c.method === "DELETE" &&
            c.url === "/api/v1/admin/equipes/1/affectations-plan/42",
        ),
      ).toBe(true);
    });
    expect(
      calledUrls.some((c) => c.url.includes("/equipes/1/plans-roulement/42")),
    ).toBe(false);
  });

  it("permet d'associer deux fois le même poste et de basculer la case jours fériés par instance", async () => {
    const team: Team = {
      id: 1,
      nom: "Chimistes",
      description: null,
      departement_id: 10,
      departement_nom: "Labo",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      couleur: "#10B981",
      ordre: 10,
      manager_id: null,
      manager_nom: null,
      effectif_cible: null,
      postes_count: 2,
      agents_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const composition = {
      team,
      postes: [
        {
          id: 101,
          poste_id: 7,
          nom: "Chimiste",
          ordre: 10,
          appliquer_jours_feries: false,
          agents: [],
          agents_historique: [],
          plans_roulement: [],
          plans_roulement_historique: [],
          jours_feries: [],
        },
        {
          id: 102,
          poste_id: 7,
          nom: "Chimiste",
          ordre: 20,
          appliquer_jours_feries: true,
          agents: [],
          agents_historique: [],
          plans_roulement: [],
          plans_roulement_historique: [],
          jours_feries: [],
        },
      ],
      unassigned_agents: [],
    };

    const calledUrls: Array<{ method: string; url: string; body?: string }> = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      calledUrls.push({
        method,
        url,
        body: init?.body ? String(init.body) : undefined,
      });

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          {
            items: [
              {
                id: 10,
                code: "LAB",
                nom: "Labo",
                service_id: 1,
                service_nom: "Centrale Nouméa",
                ordre: 10,
                date_cloture: null,
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) {
        return jsonResponse([], 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/1/composition") && method === "GET") {
        return jsonResponse(composition, 200);
      }
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        return jsonResponse(
          { items: [team], total: 1, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/postes")) {
        return jsonResponse(
          {
            items: [
              {
                id: 7,
                nom: "Chimiste",
                description: null,
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/agents")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/plans-roulement")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.endsWith("/api/v1/admin/equipes/1/equipe-postes/101") && method === "PUT") {
        composition.postes[0].appliquer_jours_feries = true;
        return jsonResponse(
          {
            id: 101,
            equipe_id: 1,
            poste_id: 7,
            ordre: 10,
            appliquer_jours_feries: true,
            synced_assignments: 3,
          },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("Chimistes")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Composition/i }));
    const dialog = await screen.findByRole("dialog", { name: /Composition/i });

    // Les deux instances sont désambiguïsées (#1 et #2) et le poste reste sélectionnable
    expect(await within(dialog).findByText("Chimiste #1")).toBeInTheDocument();
    expect(within(dialog).getByText("Chimiste #2")).toBeInTheDocument();
    const attachSelect = within(dialog).getByLabelText("Sélectionner un poste à associer");
    expect(within(attachSelect).getByRole("option", { name: "Chimiste" })).toBeInTheDocument();

    // Déplier Chimiste #1 et cocher la case jours fériés
    await user.click(
      within(dialog).getByRole("button", { name: "Afficher le détail du poste Chimiste #1" }),
    );
    const checkbox = dialog.querySelector("#appliquer-jf-101") as HTMLInputElement;
    expect(checkbox).not.toBeNull();
    expect(checkbox).not.toBeChecked();
    await user.click(checkbox);

    await waitFor(() => {
      const putCall = calledUrls.find(
        (c) =>
          c.method === "PUT" &&
          c.url === "/api/v1/admin/equipes/1/equipe-postes/101",
      );
      expect(putCall).toBeTruthy();
      expect(JSON.parse(putCall?.body ?? "{}")).toEqual({
        appliquer_jours_feries: true,
      });
    });
    expect(
      await within(dialog).findByText(/Planning mis à jour \(3 créneau\(x\)\)/i),
    ).toBeInTheDocument();
  });

  it("affiche « Non affecté » pour un poste sans agent et précise l'équipe actuelle des agents dans le sélecteur", async () => {
    const team = {
      id: 13,
      nom: "MLT",
      description: null,
      departement_id: 5,
      departement_nom: "Maintenance",
      service_id: 1,
      service_nom: "Centrale",
      couleur: "#3B82F6",
      ordre: 10,
      manager_id: null,
      manager_nom: null,
      effectif_cible: null,
      postes_count: 1,
      agents_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const composition = {
      team,
      postes: [
        {
          id: 43,
          poste_id: 15,
          nom: "Préparateur EIA",
          ordre: 20,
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

    const agents = [
      {
        id: 45,
        matricule: "E2823",
        nom: "SIOREMU",
        prenom: "Elie",
        email: null,
        telephone: null,
        role: "agent",
        statut: "agent",
        type_agent: "enercal",
        acces_planning: "lecture",
        date_depart: null,
        service_id: 1,
        service_nom: "Centrale",
        departement_id: 2,
        departement_nom: "Électrique",
        equipe_id: 12,
        equipe_nom: "AGT EIA",
        is_local_account: false,
        is_active: true,
        is_vacant_placeholder: false,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 46,
        matricule: "E2968",
        nom: "SIOREMU",
        prenom: "Joël",
        email: null,
        telephone: null,
        role: "agent",
        statut: "agent",
        type_agent: "enercal",
        acces_planning: "lecture",
        date_depart: null,
        service_id: 1,
        service_nom: "Centrale",
        departement_id: null,
        departement_nom: null,
        equipe_id: null,
        equipe_nom: null,
        is_local_account: false,
        is_active: true,
        is_vacant_placeholder: false,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 63,
        matricule: "POSTE_VACANT",
        nom: "Vacant",
        prenom: "Poste",
        email: null,
        telephone: null,
        role: "agent",
        statut: "agent",
        type_agent: "enercal",
        acces_planning: "lecture",
        date_depart: null,
        service_id: null,
        service_nom: null,
        departement_id: null,
        departement_nom: null,
        equipe_id: null,
        equipe_nom: null,
        is_local_account: false,
        is_active: true,
        is_vacant_placeholder: true,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(makeTokenResponse(), 200);
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          {
            items: [
              {
                id: 5,
                code: "MAINT",
                nom: "Maintenance",
                service_id: 1,
                service_nom: "Centrale",
                ordre: 10,
                date_cloture: null,
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) return jsonResponse([], 200);
      if (url.endsWith("/api/v1/admin/equipes/13/composition")) return jsonResponse(composition, 200);
      if (url.startsWith("/api/v1/admin/equipes")) {
        return jsonResponse({ items: [team], total: 1, page: 1, page_size: 20, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/postes")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/agents")) {
        return jsonResponse({ items: agents, total: 3, page: 1, page_size: 200, pages: 1 }, 200);
      }
      if (url.startsWith("/api/v1/admin/plans-roulement")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("MLT")).toBeInTheDocument();

    // 1. Détail dépliable de l'équipe : « Non affecté » et pas « Vacant »
    await user.click(screen.getByRole("button", { name: "Afficher le détail de l'équipe MLT" }));
    expect(await screen.findByText("Non affecté")).toBeInTheDocument();
    expect(screen.queryByText("Vacant")).not.toBeInTheDocument();

    // 2. Modale Composition : « Non affecté » en entête et équipe actuelle dans le sélecteur
    await user.click(screen.getByRole("button", { name: /Composition/i }));
    const dialog = await screen.findByRole("dialog", { name: /Composition/i });
    expect(await within(dialog).findByText("Non affecté")).toBeInTheDocument();
    expect(within(dialog).queryByText("Vacant")).not.toBeInTheDocument();

    await user.click(
      within(dialog).getByRole("button", { name: "Afficher le détail du poste Préparateur EIA" }),
    );
    const agentSelect = within(dialog).getByLabelText("+ Affecter un agent");
    expect(
      within(agentSelect).getByRole("option", { name: "Poste Vacant (spécial — multi-postes)" }),
    ).toBeInTheDocument();
    expect(
      within(agentSelect).getByRole("option", { name: "E2823 — Elie SIOREMU (AGT EIA)" }),
    ).toBeInTheDocument();
    expect(
      within(agentSelect).getByRole("option", { name: "E2968 — Joël SIOREMU" }),
    ).toBeInTheDocument();
  });

  it("permet d'affecter plusieurs managers, d'en retirer un et d'afficher tous les badges dans Manager(s)", async () => {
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
    ];
    const managers: ManagerOption[] = [
      { id: 5, matricule: "MGR01", nom: "Dupont", prenom: "Jean" },
      { id: 6, matricule: "MGR02", nom: "Martin", prenom: "Claire" },
      { id: 7, matricule: "MGR03", nom: "Bernard", prenom: "Luc" },
    ];
    const createdTeam: Team = {
      id: 22,
      nom: "Équipe Duo",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      ordre: 10,
      couleur: "#0EA5E9",
      manager_id: 5,
      manager_nom: "Jean Dupont, Claire Martin",
      manager_ids: [5, 6],
      managers: [managers[0], managers[1]],
      effectif_cible: 4,
      postes_count: 0,
      agents_count: 0,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let listCalls = 0;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(makeTokenResponse(), 200);
      if (url.startsWith("/api/v1/admin/departements")) {
        return jsonResponse(
          { items: departements, total: 1, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes/managers")) return jsonResponse(managers, 200);
      if (url.startsWith("/api/v1/admin/equipes") && method === "GET") {
        if (url.includes("page_size=200")) {
          return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
        }
        listCalls += 1;
        const items = listCalls === 1 ? [] : [createdTeam];
        return jsonResponse(
          { items, total: items.length, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/equipes") && method === "POST") {
        return jsonResponse(createdTeam, 201);
      }
      if (url.endsWith("/api/v1/admin/equipes/22") && method === "PUT") {
        return jsonResponse(
          {
            ...createdTeam,
            manager_id: 6,
            manager_ids: [6, 7],
            manager_nom: "Claire Martin, Luc Bernard",
            managers: [managers[1], managers[2]],
          },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/equipes");

    expect(await screen.findByText("Aucune équipe trouvée.")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Manager(s)" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouvelle équipe/i }));
    const dialog = await screen.findByRole("dialog", { name: /Nouvelle équipe/i });
    await user.type(within(dialog).getByLabelText(/Nom/i), "Équipe Duo");
    await user.selectOptions(within(dialog).getByLabelText(/^Département/i), "10");
    await user.selectOptions(within(dialog).getByLabelText(/^Manager\(s\)$/i), "5");
    await user.selectOptions(within(dialog).getByLabelText(/^Manager\(s\)$/i), "6");
    expect(within(dialog).getByRole("button", { name: "Retirer Jean Dupont" })).toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: "Retirer Claire Martin" }),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    const teamRow = (await screen.findByText("Équipe Duo")).closest("tr");
    expect(teamRow).not.toBeNull();
    expect(within(teamRow!).getByText("Jean Dupont")).toBeInTheDocument();
    expect(within(teamRow!).getByText("Claire Martin")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            nom: "Équipe Duo",
            description: null,
            departement_id: 10,
            ordre: 10,
            couleur: null,
            manager_id: 5,
            manager_ids: [5, 6],
            effectif_cible: null,
          }),
        }),
      );
    });

    // Édition : retrait de Jean Dupont, ajout de Luc Bernard
    await user.click(screen.getByRole("button", { name: "Modifier" }));
    const editDialog = await screen.findByRole("dialog", { name: /Modifier l'équipe/i });
    await user.click(within(editDialog).getByRole("button", { name: "Retirer Jean Dupont" }));
    await user.selectOptions(within(editDialog).getByLabelText(/^Manager\(s\)$/i), "7");
    await user.click(within(editDialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes/22",
        expect.objectContaining({
          method: "PUT",
          body: JSON.stringify({
            nom: "Équipe Duo",
            description: null,
            departement_id: 10,
            ordre: 10,
            couleur: "#0EA5E9",
            manager_id: 6,
            manager_ids: [6, 7],
            effectif_cible: 4,
          }),
        }),
      );
    });
  });
});
