import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { Departement, PaginatedResponse, Site } from "../lib/adminApi";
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

describe("Planning PE — CRUD Sites et Départements (Bloc 2.1)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la liste paginée des sites, ouvre la modal « Nouveau site », soumet le formulaire et recharge la liste", async () => {
    const initialSite: Site = {
      id: 1,
      code: "NOU",
      nom: "Centrale Nouméa",
      fuseau_horaire: "Pacific/Noumea",
      adresse: "1 rue de la Centrale",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdSite: Site = {
      id: 2,
      code: "DUN",
      nom: "Centrale Ducos",
      fuseau_horaire: "Pacific/Noumea",
      adresse: "Zone industrielle Ducos",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let siteListCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/sites") && method === "GET") {
        siteListCalls += 1;
        const items = siteListCalls === 1 ? [initialSite] : [initialSite, createdSite];
        const response: PaginatedResponse<Site> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/sites") && method === "POST") {
        return jsonResponse(createdSite, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/sites");

    expect(await screen.findByRole("heading", { name: "Sites" })).toBeInTheDocument();
    expect(await screen.findByText("Centrale Nouméa")).toBeInTheDocument();
    expect(screen.getByText(/Page 1 \/ 1 \(1 élément\)/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouveau site/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau site/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "DUN");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Centrale Ducos");
    await user.type(within(dialog).getByLabelText(/Adresse/i), "Zone industrielle Ducos");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Centrale Ducos")).toBeInTheDocument();
    expect(screen.getByText(/Page 1 \/ 1 \(2 éléments\)/)).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/sites",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "DUN",
            nom: "Centrale Ducos",
            fuseau_horaire: "Pacific/Noumea",
            adresse: "Zone industrielle Ducos",
          }),
        }),
      );
      expect(siteListCalls).toBe(2);
    });
  });

  it("charge les sites et crée un département en choisissant un site", async () => {
    const sites: Site[] = [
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
        code: "KOU",
        nom: "Centrale Koumac",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const createdDept: Departement = {
      id: 10,
      code: "PROD",
      nom: "Production",
      site_id: 2,
      site_nom: "Centrale Koumac",
      couleur: "#2563EB",
      date_cloture: null,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let deptListCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/sites") && method === "GET") {
        const response: PaginatedResponse<Site> = {
          items: sites,
          total: sites.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        deptListCalls += 1;
        const items = deptListCalls === 1 ? [] : [createdDept];
        const response: PaginatedResponse<Departement> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/departements") && method === "POST") {
        return jsonResponse(createdDept, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/departements");

    expect(await screen.findByRole("heading", { name: "Départements" })).toBeInTheDocument();
    expect(await screen.findByText("Aucun département trouvé.")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Koumac \(KOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau département/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau département/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "PROD");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Production");
    await user.selectOptions(within(dialog).getByLabelText(/^Site/i), "2");
    await user.type(within(dialog).getByLabelText(/^Couleur$/i), "#2563EB");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Production")).toBeInTheDocument();
    expect(screen.getByText("#2563EB")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/departements",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "PROD",
            nom: "Production",
            site_id: 2,
            couleur: "#2563EB",
            date_cloture: null,
          }),
        }),
      );
      expect(deptListCalls).toBe(2);
    });
  });
});
