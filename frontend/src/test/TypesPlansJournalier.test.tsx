import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  PaginatedResponse,
  PlanJournalier,
  Service,
  ShiftType,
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

describe("Planning PE — CRUD Types horaire et Plans journalier", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la liste des types horaire et crée un nouveau type horaire", async () => {
    const initialType: ShiftType = {
      id: 1,
      code: "QJ",
      nom: "Quart de jour",
      couleur: "#3B82F6",
      utilisable_dans_roulement: true,
      categorie: "travail",
      est_heure_repos: false,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdType: ShiftType = {
      id: 2,
      code: "AS",
      nom: "Astreinte sur site",
      couleur: "#F59E0B",
      utilisable_dans_roulement: true,
      categorie: "astreinte",
      est_heure_repos: false,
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

      if (url.startsWith("/api/v1/admin/types-horaire") && method === "GET") {
        listCalls += 1;
        const items = listCalls === 1 ? [initialType] : [initialType, createdType];
        const response: PaginatedResponse<ShiftType> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/types-horaire") && method === "POST") {
        return jsonResponse(createdType, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/types-horaire");

    expect(await screen.findByRole("heading", { name: "Types horaire" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Catégorie" })).toBeInTheDocument();
    expect(screen.getByLabelText("Filtrer par catégorie")).toBeInTheDocument();
    expect(await screen.findByText("Quart de jour")).toBeInTheDocument();
    expect(screen.getByText("#3B82F6")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouveau type horaire/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau type horaire/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "AS");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Astreinte sur site");
    const colorInput = within(dialog).getByLabelText(/^Couleur/i);
    fireEvent.change(colorInput, { target: { value: "#F59E0B" } });
    await user.selectOptions(within(dialog).getByLabelText("Catégorie"), "astreinte");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Astreinte sur site")).toBeInTheDocument();
    expect(screen.getByText("#F59E0B")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/types-horaire",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "AS",
            nom: "Astreinte sur site",
            couleur: "#F59E0B",
            utilisable_dans_roulement: true,
            categorie: "astreinte",
            est_heure_repos: false,
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });

  it("ouvre la modal « Nouveau roulement journalier » avec défauts 07:00/19:00, filtre les types roulement et accepte un quart de nuit 19:00 → 07:00", async () => {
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

    const shiftTypes: ShiftType[] = [
      {
        id: 10,
        code: "QN",
        nom: "Quart de nuit",
        couleur: "#1E293B",
        utilisable_dans_roulement: true,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 11,
        code: "CP",
        nom: "Congé payé",
        couleur: "#F59E0B",
        utilisable_dans_roulement: false,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const createdPlan: PlanJournalier = {
      id: 100,
      nom: "Quart Nuit 12h",
      description: "Service de nuit",
      type_horaire_id: 10,
      type_horaire_code: "QN",
      type_horaire_nom: "Quart de nuit",
      type_horaire_couleur: "#1E293B",
      type_horaire_utilisable_dans_roulement: true,
      heure_debut: "19:00:00",
      heure_fin: "07:00:00",
      pause_debut: "01:00:00",
      pause_fin: "01:30:00",
      duree_pause_minutes: 30,
      duree_travail_minutes: 690,
      service_id: 1,
      service_code: "DON",
      service_nom: "Centrale Nouméa",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let planListCalls = 0;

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

      if (url.startsWith("/api/v1/admin/types-horaire") && method === "GET") {
        const response: PaginatedResponse<ShiftType> = {
          items: shiftTypes,
          total: shiftTypes.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/plans-journalier") && method === "GET") {
        planListCalls += 1;
        const items = planListCalls === 1 ? [] : [createdPlan];
        const response: PaginatedResponse<PlanJournalier> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/plans-journalier") && method === "POST") {
        return jsonResponse(createdPlan, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/plans-journalier");

    expect(
      await screen.findByRole("heading", { name: "Roulements journaliers" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Travail / Pause" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Description" })).not.toBeInTheDocument();
    expect(await screen.findByText("Aucun roulement journalier trouvé.")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau roulement journalier/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau roulement journalier/i });

    const debutInput = within(dialog).getByLabelText(/Heure début/i) as HTMLInputElement;
    const finInput = within(dialog).getByLabelText(/Heure fin/i) as HTMLInputElement;
    expect(debutInput.value).toBe("07:00");
    expect(finInput.value).toBe("19:00");

    expect(
      within(dialog).queryByLabelText(/Uniquement utilisables en roulement/i),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole("option", { name: /CP — Congé payé/i }),
    ).not.toBeInTheDocument();
    expect(within(dialog).getByRole("option", { name: /QN — Quart de nuit/i })).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText(/^Nom/i), "Quart Nuit 12h");
    await user.selectOptions(within(dialog).getByLabelText(/^Service/i), "1");
    await user.selectOptions(within(dialog).getByLabelText(/^Type horaire/i), "10");
    fireEvent.change(debutInput, { target: { value: "19:00" } });
    fireEvent.change(finInput, { target: { value: "07:00" } });
    const pauseDebutInput = within(dialog).getByLabelText(/Début pause/i) as HTMLInputElement;
    const pauseFinInput = within(dialog).getByLabelText(/Fin pause/i) as HTMLInputElement;
    fireEvent.change(pauseDebutInput, { target: { value: "01:00" } });
    fireEvent.change(pauseFinInput, { target: { value: "01:30" } });
    expect(
      within(dialog).getByText("Durée totale de travail : 11h30 (pause : 0h30)"),
    ).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/Description/i), "Service de nuit");

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Quart Nuit 12h")).toBeInTheDocument();
    expect(screen.getByText("DON")).toBeInTheDocument();
    expect(screen.getByText("19:00 – 07:00")).toBeInTheDocument();
    expect(screen.getByText("Nuit")).toBeInTheDocument();
    expect(screen.getByText("11h30 / 0h30")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Modifier" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Supprimer" })).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/plans-journalier",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Quart Nuit 12h",
            description: "Service de nuit",
            type_horaire_id: 10,
            heure_debut: "19:00",
            heure_fin: "07:00",
            pause_debut: "01:00",
            pause_fin: "01:30",
            service_id: 1,
          }),
        }),
      );
      expect(planListCalls).toBe(2);
    });
  });
});
