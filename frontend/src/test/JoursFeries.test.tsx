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

describe("Planning — Jours fériés", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la liste des jours fériés et crée un nouveau jour férié", async () => {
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

    const initialItem: JourFerie = {
      id: 1,
      nom: "Jour de l'An",
      date: "2026-01-01",
      type: "date_annuel",
      service_id: null,
      service_nom: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdItem: JourFerie = {
      id: 2,
      nom: "Fête de la Citoyenneté",
      date: "2026-09-24",
      type: "date_annuel",
      service_id: 1,
      service_nom: "Centrale Nouméa",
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
        listCalls += 1;
        const items = listCalls === 1 ? [initialItem] : [initialItem, createdItem];
        const response: PaginatedResponse<JourFerie> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/jours-feries") && method === "POST") {
        return jsonResponse(createdItem, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/jours-feries");

    expect(await screen.findByRole("heading", { name: "Jours fériés" })).toBeInTheDocument();
    expect(await screen.findByText("Jour de l'An")).toBeInTheDocument();
    expect(screen.getByText("Global")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau jour férié/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau jour férié/i });
    await user.type(within(dialog).getByLabelText(/Nom/i), "Fête de la Citoyenneté");
    await user.type(within(dialog).getByLabelText(/Date/i), "2026-09-24");
    await user.selectOptions(within(dialog).getByLabelText(/Portée \/ Service/i), "1");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Fête de la Citoyenneté")).toBeInTheDocument();
    expect(screen.getByText("Centrale Nouméa")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/jours-feries",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Fête de la Citoyenneté",
            date: "2026-09-24",
            type: "date_annuel",
            service_id: 1,
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });
});
