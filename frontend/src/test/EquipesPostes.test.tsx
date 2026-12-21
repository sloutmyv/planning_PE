import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  Departement,
  ManagerOption,
  PaginatedResponse,
  Poste,
  Team,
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
    manager: true,
    cadre: true,
    acces_planning: "ecriture_globale",
    equipe_id: null,
    departement_id: null,
    site_id: 1,
    eligible_derogation_60h: false,
    quotite: 100,
    contrat_heures: 2100,
    is_cadre_astreinte: false,
    is_chef_centrale: false,
    is_delegataire_chef: false,
    is_top5: false,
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

describe("Planning PE — CRUD Équipes et Postes (Bloc 2.2)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("charge les départements et managers, crée une équipe avec département et couleur", async () => {
    const departements: Departement[] = [
      {
        id: 10,
        code: "PROD",
        nom: "Production",
        site_id: 1,
        site_nom: "Centrale Nouméa",
        couleur: "#2563EB",
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 11,
        code: "MAINT",
        nom: "Maintenance",
        site_id: 1,
        site_nom: "Centrale Nouméa",
        couleur: "#16A34A",
        date_cloture: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const managers: ManagerOption[] = [
      {
        id: 5,
        matricule: "MGR01",
        nom: "Dupont",
        prenom: "Jean",
      },
    ];

    const createdTeam: Team = {
      id: 21,
      code: "EQ-A",
      nom: "Équipe Quart A",
      description: null,
      departement_id: 10,
      departement_nom: "Production",
      couleur: "#0EA5E9",
      date_cloture: null,
      manager_id: 5,
      manager_nom: "Jean Dupont",
      effectif_cible: 6,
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
      expect(screen.getByRole("option", { name: /Production \(PROD\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouvelle équipe/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouvelle équipe/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "EQ-A");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Équipe Quart A");
    await user.selectOptions(within(dialog).getByLabelText(/^Département/i), "10");
    await user.selectOptions(within(dialog).getByLabelText(/^Manager$/i), "5");
    await user.type(within(dialog).getByLabelText(/Effectif cible/i), "6");
    await user.type(within(dialog).getByLabelText(/^Couleur$/i), "#0EA5E9");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Équipe Quart A")).toBeInTheDocument();
    expect(screen.getByText("#0EA5E9")).toBeInTheDocument();
    expect(screen.getByText("Jean Dupont")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/equipes",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "EQ-A",
            nom: "Équipe Quart A",
            description: null,
            departement_id: 10,
            couleur: "#0EA5E9",
            date_cloture: null,
            manager_id: 5,
            effectif_cible: 6,
          }),
        }),
      );
      expect(teamListCalls).toBe(2);
    });
  });

  it("affiche la mention « indépendant » / « réutilisable » et crée un poste", async () => {
    const createdPoste: Poste = {
      id: 30,
      code: "CDE",
      nom: "Chef de quart",
      description: "Pilotage de la tranche",
      couleur: "#F97316",
      date_cloture: null,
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
    await user.type(within(dialog).getByLabelText(/Code/i), "CDE");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Chef de quart");
    await user.type(within(dialog).getByLabelText(/Description/i), "Pilotage de la tranche");
    await user.type(within(dialog).getByLabelText(/^Couleur$/i), "#F97316");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Chef de quart")).toBeInTheDocument();
    expect(screen.getByText("#F97316")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/postes",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "CDE",
            nom: "Chef de quart",
            description: "Pilotage de la tranche",
            couleur: "#F97316",
            date_cloture: null,
          }),
        }),
      );
      expect(posteListCalls).toBe(2);
    });
  });
});
