import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import Modal from "../components/admin/Modal";
import { AuthProvider } from "../context/AuthContext";
import type {
  Departement,
  PaginatedResponse,
  Service,
  SetupStatus,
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

describe("Planning PE — Services, Départements et Parcours de démarrage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la liste paginée des services, ouvre la modal « Nouveau service », soumet le formulaire et recharge la liste", async () => {
    const initialService: Service = {
      id: 1,
      code: "NOU",
      nom: "Centrale Nouméa",
      fuseau_horaire: "Pacific/Noumea",
      adresse: "1 rue de la Centrale",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdService: Service = {
      id: 2,
      code: "DUN",
      nom: "Centrale Ducos",
      fuseau_horaire: "Pacific/Noumea",
      adresse: "Zone industrielle Ducos",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let servicePageCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        if (url.includes("page_size=200")) {
          const response: PaginatedResponse<Service> = {
            items: [initialService],
            total: 1,
            page: 1,
            page_size: 200,
            pages: 1,
          };
          return jsonResponse(response, 200);
        }
        servicePageCalls += 1;
        const items =
          servicePageCalls === 1 ? [initialService] : [initialService, createdService];
        const response: PaginatedResponse<Service> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/services") && method === "POST") {
        return jsonResponse(createdService, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/services");

    expect(await screen.findByRole("heading", { name: "Services" })).toBeInTheDocument();
    expect(await screen.findByText("Centrale Nouméa")).toBeInTheDocument();
    expect(screen.getByText(/Page 1 \/ 1 \(1 élément\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Modifier" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Supprimer" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouveau service/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau service/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "DUN");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Centrale Ducos");
    await user.type(within(dialog).getByLabelText(/Adresse/i), "Zone industrielle Ducos");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Centrale Ducos")).toBeInTheDocument();
    expect(screen.getByText(/Page 1 \/ 1 \(2 éléments\)/)).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/services",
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
      expect(servicePageCalls).toBe(2);
    });
  });

  it("affiche le parcours de démarrage (/admin/parcours) avec les statuts Fait / À faire / Prérequis manquant", async () => {
    const status: SetupStatus = {
      services: 1,
      departements: 0,
      equipes: 0,
      postes: 0,
      equipe_postes: 0,
      agents: 0,
      affectations_agent_poste: 0,
      types_horaire: 28,
      types_horaire_roulement: 10,
      plans_journalier: 0,
      plans_journalier_roulement: 0,
      plans_roulement: 0,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.endsWith("/api/v1/admin/setup-status")) {
        return jsonResponse(status, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderWithRouter("/admin/parcours");

    expect(
      await screen.findByRole("heading", { name: /Parcours de démarrage/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Fait (1)")).toBeInTheDocument();
    expect(screen.getByText("Fait (28)")).toBeInTheDocument();
    expect(screen.getAllByText("À faire").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("Prérequis manquant").length).toBeGreaterThanOrEqual(2);
  });

  it("désactive « Nouveau département » et affiche un bandeau si 0 service", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(
          { items: [], total: 0, page: 1, page_size: 200, pages: 1 },
          200,
        );
      }
      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        return jsonResponse(
          { items: [], total: 0, page: 1, page_size: 20, pages: 1 },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderWithRouter("/admin/departements");

    expect(await screen.findByRole("heading", { name: "Départements" })).toBeInTheDocument();
    expect(
      await screen.findByText(/Aucun service n'est encore configuré/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Nouveau département/i })).toBeDisabled();
    expect(screen.getByRole("link", { name: /Créer un service/i })).toHaveAttribute(
      "href",
      "/admin/services",
    );
  });

  it("charge les services et crée un département en choisissant un service", async () => {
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
      service_id: 2,
      service_nom: "Centrale Koumac",
      ordre: 10,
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

      if (url.startsWith("/api/v1/admin/departements") && method === "GET") {
        if (url.includes("page_size=200")) {
          return jsonResponse(
            { items: [], total: 0, page: 1, page_size: 200, pages: 1 },
            200,
          );
        }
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
    expect(
      screen.getByText("Gestion des départements rattachés aux services."),
    ).toBeInTheDocument();
    expect(await screen.findByText("Aucun département trouvé.")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Koumac \(KOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau département/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau département/i });
    expect(within(dialog).queryByLabelText(/^Couleur$/i)).not.toBeInTheDocument();
    const ordreInput = within(dialog).getByLabelText(/Ordre/i);
    expect(ordreInput).toHaveValue(10);
    expect(ordreInput).toHaveAttribute("step", "1");
    await user.type(within(dialog).getByLabelText(/Code/i), "PROD");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Production");
    await user.selectOptions(within(dialog).getByLabelText(/^Service/i), "2");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Production")).toBeInTheDocument();
    expect(screen.getByText("10")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Couleur" })).not.toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/departements",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "PROD",
            nom: "Production",
            service_id: 2,
            ordre: 10,
            date_cloture: null,
          }),
        }),
      );
      expect(deptListCalls).toBe(2);
    });
  });

  it("ne ferme pas la modale lors d'un click-drag depuis l'intérieur vers le backdrop, mais ferme sur un clic direct sur le backdrop", () => {
    const onClose = vi.fn();
    render(
      <Modal isOpen={true} onClose={onClose} title="Modale de test">
        <p>Contenu interne</p>
      </Modal>,
    );

    const dialog = screen.getByRole("dialog", { name: "Modale de test" });
    const backdrop = dialog.parentElement as HTMLElement;
    const innerText = screen.getByText("Contenu interne");

    // mousedown interne + click backdrop => ne doit PAS fermer
    fireEvent.mouseDown(innerText);
    fireEvent.click(backdrop);
    expect(onClose).not.toHaveBeenCalled();

    // mousedown backdrop + click backdrop => doit fermer
    fireEvent.mouseDown(backdrop);
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
