import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  Agent,
  Departement,
  PaginatedResponse,
  Site,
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
    acces_planning: "ecriture_tout",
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

const ACTIVE_AGENT: Agent = {
  id: 2,
  matricule: "AG001",
  nom: "Dupont",
  prenom: "Jean",
  email: "j.dupont@planning-pe.local",
  telephone: "+687 24 10 00",
  role: "user",
  statut: "executant",
  type_agent: "enercal",
  manager: false,
  cadre: false,
  acces_planning: "lecture_seul",
  eligible_derogation_60h: true,
  quotite: 100,
  contrat_heures: 2100,
  is_cadre_astreinte: false,
  is_chef_centrale: false,
  is_delegataire_chef: false,
  is_top5: false,
  date_depart: null,
  site_id: 1,
  site_nom: "Centrale Nouméa",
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
  eligible_derogation_60h: false,
  date_depart: "2025-11-30",
};

function makeEmptySitesResponse(): PaginatedResponse<Site> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

function makeEmptyDepartementsResponse(): PaginatedResponse<Departement> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

function makeEmptyEquipesResponse(): PaginatedResponse<Team> {
  return { items: [], total: 0, page: 1, page_size: 200, pages: 1 };
}

describe("Planning PE — CRUD Agents (Bloc 2.3)", () => {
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

      if (url.startsWith("/api/v1/admin/sites") && method === "GET") {
        return jsonResponse(makeEmptySitesResponse(), 200);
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
    expect(screen.queryByText("Ancien Marc")).not.toBeInTheDocument();

    expect(requestedUrls.some((u) => u.includes("include_departed=false"))).toBe(true);

    await user.click(screen.getByLabelText(/Afficher agents masqués \(partis\)/i));

    expect(await screen.findByText("Ancien Marc")).toBeInTheDocument();
    expect(screen.getByText("2025-11-30")).toBeInTheDocument();

    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes("include_departed=true"))).toBe(true);
    });
  });

  it("crée un agent avec les flags is_top5 et eligible_derogation_60h", async () => {
    const createdAgent: Agent = {
      id: 42,
      matricule: "AG042",
      nom: "Durand",
      prenom: "Sophie",
      email: "s.durand@planning-pe.local",
      telephone: null,
      role: "user",
      statut: "executant",
      type_agent: "enercal",
      manager: false,
      cadre: false,
      acces_planning: "lecture_seul",
      eligible_derogation_60h: true,
      quotite: 100,
      contrat_heures: 2100,
      is_cadre_astreinte: false,
      is_chef_centrale: false,
      is_delegataire_chef: false,
      is_top5: true,
      date_depart: null,
      site_id: null,
      site_nom: null,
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

      if (url.startsWith("/api/v1/admin/sites") && method === "GET") {
        return jsonResponse(makeEmptySitesResponse(), 200);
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

    await user.click(screen.getByRole("button", { name: /Nouvel agent/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouvel agent/i });
    await user.type(within(dialog).getByLabelText(/Matricule/i), "AG042");
    await user.type(within(dialog).getByLabelText(/^Nom/i), "Durand");
    await user.type(within(dialog).getByLabelText(/^Prénom/i), "Sophie");
    await user.type(within(dialog).getByLabelText(/^Email$/i), "s.durand@planning-pe.local");

    expect(within(dialog).getByText("= 35h00")).toBeInTheDocument();

    await user.click(within(dialog).getByLabelText(/Éligible dérogation 60h/i));
    await user.click(within(dialog).getByLabelText(/TOP 5/i));
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Durand Sophie")).toBeInTheDocument();
    expect(screen.getByText("60h")).toBeInTheDocument();
    expect(screen.getByText("TOP 5")).toBeInTheDocument();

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
            role: "user",
            statut: "executant",
            type_agent: "enercal",
            manager: false,
            cadre: false,
            acces_planning: "lecture_seul",
            eligible_derogation_60h: true,
            quotite: 100,
            contrat_heures: 2100,
            is_cadre_astreinte: false,
            is_chef_centrale: false,
            is_delegataire_chef: false,
            is_top5: true,
            date_depart: null,
            site_id: null,
            departement_id: null,
            equipe_id: null,
            is_active: true,
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });
});
