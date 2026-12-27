import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { JourFerie, PaginatedResponse, Service } from "../lib/adminApi";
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

describe("Planning — Jours fériés (2 catégories distinctes)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche les 2 sections, formate 14 juillet et 06/04/2026 et crée un jour fixe annuel sans année", async () => {
    const services: Service[] = [
      {
        id: 1,
        code: "NOU",
        nom: "Centrale Nouméa",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const initialAnnuel: JourFerie = {
      id: 1,
      nom: "Fête nationale",
      jour: 14,
      mois: 7,
      date: null,
      type: "date_annuel",
      service_id: null,
      service_nom: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const initialSpecifique: JourFerie = {
      id: 2,
      nom: "Lundi de Pâques 2026",
      jour: null,
      mois: null,
      date: "2026-04-06",
      type: "chome_specifique",
      service_id: null,
      service_nom: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdAnnuel: JourFerie = {
      id: 3,
      nom: "Fête de la Citoyenneté",
      jour: 24,
      mois: 9,
      date: null,
      type: "date_annuel",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      synced_assignments: 5,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let annuelsCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        const response: PaginatedResponse<Service> = {
          items: services,
          total: services.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/jours-feries") && method === "GET") {
        if (url.includes("type=date_annuel")) {
          annuelsCalls += 1;
          const items = annuelsCalls === 1 ? [initialAnnuel] : [initialAnnuel, createdAnnuel];
          return jsonResponse(
            { items, total: items.length, page: 1, page_size: 20, pages: 1 },
            200,
          );
        }
        if (url.includes("type=chome_specifique")) {
          return jsonResponse(
            { items: [initialSpecifique], total: 1, page: 1, page_size: 20, pages: 1 },
            200,
          );
        }
      }

      if (url.endsWith("/api/v1/admin/jours-feries") && method === "POST") {
        return jsonResponse(createdAnnuel, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/jours-feries");

    expect(await screen.findByRole("heading", { name: "Jours fériés" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Jours fériés fixes annuels \(récurrents\)/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Jours fériés spécifiques \(datés\)/i }),
    ).toBeInTheDocument();

    expect(await screen.findByText("Fête nationale")).toBeInTheDocument();
    expect(screen.getByText("14 juillet")).toBeInTheDocument();
    expect(screen.getByText("Lundi de Pâques 2026")).toBeInTheDocument();
    expect(screen.getByText("06/04/2026")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau jour fixe/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau jour férié/i });
    await user.type(within(dialog).getByLabelText(/Nom/i), "Fête de la Citoyenneté");
    await user.selectOptions(within(dialog).getByLabelText(/^Mois/i), "9");
    await user.selectOptions(within(dialog).getByLabelText(/^Jour/i), "24");
    await user.selectOptions(within(dialog).getByLabelText(/Portée \/ Service/i), "1");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Fête de la Citoyenneté")).toBeInTheDocument();
    expect(screen.getByText("24 septembre")).toBeInTheDocument();
    expect(screen.getByText("Centrale Nouméa")).toBeInTheDocument();
    expect(
      screen.getByText(/5 créneau\(x\) de planning mis à jour automatiquement/i),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/jours-feries",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Fête de la Citoyenneté",
            type: "date_annuel",
            jour: 24,
            mois: 9,
            date: null,
            service_id: 1,
          }),
        }),
      );
    });
  });

  it("crée un jour férié spécifique avec date complète", async () => {
    const createdSpecifique: JourFerie = {
      id: 10,
      nom: "Pont de l'Ascension",
      jour: null,
      mois: null,
      date: "2026-05-15",
      type: "chome_specifique",
      service_id: null,
      service_nom: null,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let specCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }, 200);
      }

      if (url.startsWith("/api/v1/admin/jours-feries") && method === "GET") {
        if (url.includes("type=date_annuel")) {
          return jsonResponse({ items: [], total: 0, page: 1, page_size: 20, pages: 1 }, 200);
        }
        if (url.includes("type=chome_specifique")) {
          specCalls += 1;
          const items = specCalls === 1 ? [] : [createdSpecifique];
          return jsonResponse(
            { items, total: items.length, page: 1, page_size: 20, pages: 1 },
            200,
          );
        }
      }

      if (url.endsWith("/api/v1/admin/jours-feries") && method === "POST") {
        return jsonResponse(createdSpecifique, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/jours-feries");

    await user.click(await screen.findByRole("button", { name: /Nouveau jour spécifique/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau jour férié/i });
    await user.type(within(dialog).getByLabelText(/Nom/i), "Pont de l'Ascension");
    await user.type(within(dialog).getByLabelText(/^Date/i), "2026-05-15");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Pont de l'Ascension")).toBeInTheDocument();
    expect(screen.getByText("15/05/2026")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/jours-feries",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Pont de l'Ascension",
            type: "chome_specifique",
            date: "2026-05-15",
            jour: null,
            mois: null,
            service_id: null,
          }),
        }),
      );
    });
  });
});
